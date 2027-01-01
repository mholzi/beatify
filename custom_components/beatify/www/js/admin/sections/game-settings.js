/**
 * Beatify Admin — Game-Settings setup-section (#1279 Schritt 4b/6).
 *
 * Extracted from admin.js: the game-settings chip/toggle wiring (language,
 * timer, reveal-auto-advance, difficulty, bonus/mode flags, AND the
 * music-service provider chips) + the localStorage persistence round-trip
 * (load/save) + the settings-summary badge + the Title&Artist-mode UI sync.
 *
 * The live provider/music-service UI lives HERE (the `.chip[data-provider]`
 * handler) — there is no separate music-service module because that surface is
 * just these chips plus the capability gate in media-players.js (see PR body).
 *
 * State: reads/writes the shared `adminState` object (admin/state.js) directly.
 *
 * Cross-section: the provider-chip handler calls `renderPlaylists` (playlists.js)
 * to re-render coverage for the newly selected provider. Circular-import-safe:
 * it's an event-driven click handler, never runs at module init.
 *
 * `loadSavedSettings` is called from wizard.js via `window.loadSavedSettings`
 * (re-sync after the wizard persists settings), so admin.js shims it onto
 * `window`. `saveGameSettings` / `syncTitleArtistModeUI` have no cross-file
 * callers (verified: only comments/tests reference them) → no shim.
 */

import { adminState } from '../state.js';
import { STORAGE_GAME_SETTINGS } from '../constants.js';
import { normalizeRoundDuration, roundTimerLabel, tr } from '../util.js';
// #2625/#2626: the auto-advance chips and the difficulty hint are BUILT from
// the shared mirror of const.py instead of being typed out in admin.html.
import {
    REVEAL_AUTO_ADVANCE_OPTIONS,
    autoAdvanceChipLabel,
    difficultyHint,
    effectiveRoundTimer,
    isPreviewSpeaker,
    isSongTimer,
    normalizeRevealAutoAdvance,
    timerUnavailable,
} from '../../game-constants.js';
import { renderPlaylists } from './playlists.js';
import { postLobbyUpdate } from './media-players.js';  // #3223
// #2637: the TTS + party-lights config getters used to be page globals set by
// two classic scripts at the bottom of admin.html. Both are ES modules in the
// admin bundle now, so this section imports them like anything else.
import { ttsConfig } from '../../tts-settings.js';
import { partyLightsConfig, refreshPartyLightsLabels } from '../../party-lights.js';
import {
    refreshLibraryMatchCount,
    setupLibrarySettings,
    syncLibraryControls,
    updateLibraryPanelVisibility,
} from './library.js';

/**
 * #1583: Single-select chip a11y. The chips are native `<button>`s, so role,
 * focusability and Enter/Space activation are already provided by the browser —
 * the missing piece was `aria-pressed`, without which a screen reader can't tell
 * which chip in a group is selected. This helper syncs `aria-pressed` in lockstep
 * with the visual `chip--active` class so the two never drift, and is reused by
 * both the click handlers and the load-from-storage path.
 *
 * @param {string} groupSelector  selector matching every chip in the group
 * @param {(chip: Element) => boolean} isActive  true for the chip to mark selected
 */
/**
 * The Timer chips follow the speaker (#4294) and the pick (#4299).
 *
 * "TV screen" / "This phone" play 30-second previews, so 45, 60 and "♪ Song"
 * are disabled with the reason underneath, and a longer pick falls back to 30
 * (the server caps the round the same way). "♪ Song" gets its own hint line.
 * Safe to call any time; it only touches the Timer setting group.
 */
export function syncTimerChips() {
    const preview = isPreviewSpeaker((adminState.selectedMediaPlayer || {}).entityId);
    const effective = effectiveRoundTimer(adminState.selectedDuration, preview);
    if (effective !== adminState.selectedDuration) adminState.selectedDuration = effective;
    document.querySelectorAll('.chip[data-duration]').forEach((chip) => {
        chip.disabled = timerUnavailable(parseInt(chip.dataset.duration, 10), preview);
    });
    selectChip('.chip[data-duration]', (c) => parseInt(c.dataset.duration, 10) === adminState.selectedDuration);
    const song = !preview && isSongTimer(adminState.selectedDuration);
    document.getElementById('timer-hint')?.classList.toggle('hidden', song || preview);
    document.getElementById('timer-song-hint')?.classList.toggle('hidden', !song);
    document.getElementById('timer-preview-hint')?.classList.toggle('hidden', !preview);
}

export function selectChip(groupSelector, isActive) {
    document.querySelectorAll(groupSelector).forEach((chip) => {
        const active = isActive(chip);
        chip.classList.toggle('chip--active', active);
        chip.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
}

/**
 * #3881: the Sabotage chips are one choice over two flags. "Off" and "1 per
 * game" are the old toggle; "Refill every 7 songs" is sabotage on plus the
 * refill flag. Pure, exported for vitest.
 *
 * @param {string} mode  'off' | 'once' | 'refill'
 * @returns {{enabled: boolean, refill: boolean}}
 */
export function sabotageFlagsFromMode(mode) {
    return { enabled: mode === 'once' || mode === 'refill', refill: mode === 'refill' };
}

/**
 * The chip that reads the two flags back. The refill flag is ignored while
 * sabotage is off (the server does the same), so a host who switches sabotage
 * off keeps no stray "refill" selection on screen.
 *
 * @param {boolean} enabled
 * @param {boolean} refill
 * @returns {'off'|'once'|'refill'}
 */
export function sabotageModeFromFlags(enabled, refill) {
    if (!enabled) return 'off';
    return refill ? 'refill' : 'once';
}

/** #4284: the penalty sub-switch follows the Artist Challenge toggle. */
export function syncArtistPenaltyUI() {
    const toggle = document.getElementById('artist-penalty-toggle');
    if (toggle) toggle.checked = !!adminState.artistPenaltyEnabled;
    const group = document.getElementById('artist-penalty-group');
    if (group) group.classList.toggle('hidden', !adminState.artistChallengeEnabled);
}

/** Mark the Sabotage chip that matches adminState. */
export function syncSabotageChips() {
    const mode = sabotageModeFromFlags(adminState.sabotageEnabled, adminState.sabotageRefillEnabled);
    selectChip('.chip[data-sabotage-mode]', (c) => c.dataset.sabotageMode === mode);
}

/**
 * Build the reveal auto-advance chip group from the shared option list (#2626).
 *
 * admin.html used to carry the four chips as static markup — a third copy of a
 * list that also lives in `const.py` and in the wizard. Adding a chip there was
 * enough to ship a setting the server silently turns off, with no error and no
 * sign of it until the first reveal. Rendering the group means the markup can
 * no longer offer a value the server does not accept.
 *
 * Idempotent: safe to call again after a language switch, which is what
 * re-translates the "Off" label.
 */
export function renderAutoAdvanceChips() {
    const group = document.getElementById('reveal-advance-chips');
    if (!group) return;
    group.innerHTML = autoAdvanceChipsHtml(adminState.revealAutoAdvance, tr);
}

/**
 * The chip-group markup for a given selection. Pure, so a test can read back
 * which delays the UI offers and check the server would accept every one of
 * them (#2626).
 *
 * @param {number} selected - the host's current choice, normalized here
 * @param {(key: string, fallback: string) => string} t
 * @returns {string} one `<button>` per entry of REVEAL_AUTO_ADVANCE_OPTIONS
 */
export function autoAdvanceChipsHtml(selected, t) {
    const active = normalizeRevealAutoAdvance(selected);
    return REVEAL_AUTO_ADVANCE_OPTIONS.map((seconds) => {
        const label = autoAdvanceChipLabel(seconds);
        // Keep the i18n key on the element so BeatifyI18n.initPageTranslations()
        // keeps owning the label, exactly as it did for the static markup.
        const i18n = label.key ? ` data-i18n="${label.key}"` : '';
        const on = seconds === active;
        return `<button type="button" class="chip${on ? ' chip--active' : ''}"`
            + ` aria-pressed="${on ? 'true' : 'false'}"`
            + ` data-reveal-advance="${seconds}"${i18n}>`
            + `${label.key ? t(label.key, label.fallback) : label.fallback}</button>`;
    }).join('');
}

/**
 * Write the difficulty hint under the chips, derived from the scoring table
 * (#2625).
 *
 * The string in admin.html/en.json was a hand-written summary and had drifted:
 * it promised "Hard: only close guesses score" where the code pays 3 points
 * within ±2 years. There is nothing left to drift now — the numbers come from
 * `DIFFICULTY_SCORING`, and the locale files only carry the sentence around
 * them.
 */
export function renderDifficultyHint() {
    const el = document.getElementById('admin-difficulty-hint');
    if (!el) return;
    el.textContent = difficultyHint(adminState.selectedDifficulty, tr);
}

/**
 * Setup game settings controls (chips for language, timer, difficulty, toggle for artist challenge)
 *
 * @param {{reloadPlaylists?: () => void}} opts  #2679: passed straight through
 *   to the Crate Digger panel, which saves playlists and has to refresh the
 *   list afterwards. Injected rather than reached for on `window` — see
 *   `initMixTab` / `initMediaPlayers` for the same seam.
 */
export function setupGameSettings(opts = {}) {
    // #2626: the chip group is markup-free in admin.html — render it before any
    // handler below queries `.chip[data-reveal-advance]`.
    renderAutoAdvanceChips();
    renderDifficultyHint();

    // Language chips
    document.querySelectorAll('.chip[data-lang]').forEach(chip => {
        chip.addEventListener('click', async function() {
            const lang = this.dataset.lang;
            selectChip('.chip[data-lang]', (c) => c === this);
            adminState.selectedLanguage = lang;
            if (window.BeatifyI18n) {
                await BeatifyI18n.setLanguage(lang);
                BeatifyI18n.initPageTranslations();
            }
            // #2620/#2625: both of these are composed in JS, so a language
            // switch has to rebuild them — initPageTranslations only reaches
            // elements carrying a data-i18n attribute.
            renderAutoAdvanceChips();
            renderDifficultyHint();
            refreshPartyLightsLabels();
            updateGameSettingsSummary();
            // #3056: the server-side lobby (TV, TTS) has to follow the chip too.
            saveGameSettings({ language: lang });
        });
    });

    // #4294: a speaker switch can put 45, 60 and "♪ Song" out of reach.
    document.addEventListener?.('beatify:speaker-changed', syncTimerChips);

    // Timer chips
    document.querySelectorAll('.chip[data-duration]').forEach(chip => {
        chip.addEventListener('click', function() {
            const duration = parseInt(this.dataset.duration, 10);
            selectChip('.chip[data-duration]', (c) => c === this);
            adminState.selectedDuration = duration;
            syncTimerChips();  // #4299
            updateGameSettingsSummary();
            saveGameSettings();
        });
    });

    // Reveal auto-advance chips (#1012). Delegated: renderAutoAdvanceChips()
    // replaces the buttons on every language switch, so a per-button listener
    // would be thrown away with them (#2626).
    document.getElementById('reveal-advance-chips')?.addEventListener('click', (event) => {
        const chip = event.target.closest('.chip[data-reveal-advance]');
        if (!chip) return;
        adminState.revealAutoAdvance = normalizeRevealAutoAdvance(chip.dataset.revealAdvance);
        selectChip('.chip[data-reveal-advance]', (c) => c === chip);
        saveGameSettings();
    });

    // Difficulty chips
    document.querySelectorAll('.chip[data-difficulty]').forEach(chip => {
        chip.addEventListener('click', function() {
            const difficulty = this.dataset.difficulty;
            selectChip('.chip[data-difficulty]', (c) => c === this);
            adminState.selectedDifficulty = difficulty;
            renderDifficultyHint();
            updateGameSettingsSummary();
            saveGameSettings();
        });
    });

    // Artist Challenge toggle
    document.getElementById('artist-challenge-toggle')?.addEventListener('change', function() {
        adminState.artistChallengeEnabled = this.checked;
        syncArtistPenaltyUI();
        updateGameSettingsSummary();
        saveGameSettings();
    });

    // #4284: minus points for wrong artist guesses
    document.getElementById('artist-penalty-toggle')?.addEventListener('change', function() {
        adminState.artistPenaltyEnabled = this.checked;
        saveGameSettings();
    });

    // Movie Quiz Bonus toggle (#947)
    document.getElementById('movie-quiz-toggle')?.addEventListener('change', function() {
        adminState.movieQuizEnabled = this.checked;
        updateGameSettingsSummary();
        saveGameSettings();
    });

    // Intro Mode toggle (Issue #23)
    document.getElementById('intro-mode-toggle')?.addEventListener('change', function() {
        adminState.introModeEnabled = this.checked;
        updateGameSettingsSummary();
        saveGameSettings();
    });

    // Closest Wins toggle (Issue #442)
    document.getElementById('closest-wins-toggle')?.addEventListener('change', function() {
        adminState.closestWinsModeEnabled = this.checked;
        updateGameSettingsSummary();
        saveGameSettings();
    });

    // Ramp-up Ordering toggle (Issue #1726)
    document.getElementById('rampup-order-toggle')?.addEventListener('change', function() {
        adminState.rampupOrderEnabled = this.checked;
        updateGameSettingsSummary();
        saveGameSettings();
    });

    // Finale ×2 toggle (Issue #1725)
    document.getElementById('finale-double-toggle')?.addEventListener('change', function() {
        adminState.finaleDoubleEnabled = this.checked;
        updateGameSettingsSummary();
        saveGameSettings();
    });

    // Finale Tiebreaker toggle (Issue #1725)
    document.getElementById('finale-tiebreaker-toggle')?.addEventListener('change', function() {
        adminState.finaleTiebreakerEnabled = this.checked;
        updateGameSettingsSummary();
        saveGameSettings();
    });

    // Comeback Token toggle (Issue #1724)
    document.getElementById('comeback-token-toggle')?.addEventListener('change', function() {
        adminState.comebackTokenEnabled = this.checked;
        updateGameSettingsSummary();
        saveGameSettings();
    });

    // Difficulty Bet Scaling toggle (Issue #1727)
    document.getElementById('difficulty-bet-scaling-toggle')?.addEventListener('change', function() {
        adminState.difficultyBetScalingEnabled = this.checked;
        updateGameSettingsSummary();
        saveGameSettings();
    });

    // Sabotage: Off / 1 per game / Refill every 7 songs (Issue #1665, #3881)
    document.querySelectorAll('.chip[data-sabotage-mode]').forEach(chip => {
        chip.addEventListener('click', function() {
            const next = sabotageFlagsFromMode(this.dataset.sabotageMode);
            adminState.sabotageEnabled = next.enabled;
            adminState.sabotageRefillEnabled = next.refill;
            syncSabotageChips();
            updateGameSettingsSummary();
            saveGameSettings();
        });
    });

    // Title & Artist Mode toggle (#1180)
    document.getElementById('title-artist-mode-toggle')?.addEventListener('change', function() {
        adminState.titleArtistModeEnabled = this.checked;
        syncTitleArtistModeUI();
        updateGameSettingsSummary();
        saveGameSettings();
    });

    // #3557: Race variant of Title & Artist. #3591: switching Title & Artist
    // off clears it (syncTitleArtistModeUI), so the pair never disagrees.
    document.getElementById('title-artist-race-toggle')?.addEventListener('change', function() {
        adminState.titleArtistRaceModeEnabled = this.checked;
        syncTitleArtistModeUI();
        updateGameSettingsSummary();
        saveGameSettings();
    });

    // #4293 / #4325: "What do players enter?"
    document.querySelectorAll('.chip[data-ta-only]').forEach(chip => {
        chip.addEventListener('click', function() {
            adminState.titleOnlyModeEnabled = this.dataset.taOnly === 'title';
            _dropTitleOnlyAuto();
            syncTitleArtistModeUI();
            saveGameSettings();
        });
    });
    document.querySelectorAll('.chip[data-ta-input]').forEach(chip => {
        chip.addEventListener('click', function() {
            adminState.titleArtistChoiceModeEnabled = this.dataset.taInput === 'choose';
            syncTitleArtistModeUI();
            saveGameSettings();
        });
    });

    // Provider chips (Music Service)
    document.querySelectorAll('.chip[data-provider]').forEach(chip => {
        chip.addEventListener('click', function() {
            // Don't allow clicking disabled chips
            if (this.disabled || this.classList.contains('chip--disabled')) {
                return;
            }
            const provider = this.dataset.provider;
            selectChip('.chip[data-provider]', (c) => c === this);
            adminState.selectedProvider = provider;
            // Crate Digger: show/hide its settings panel with the chip.
            updateLibraryPanelVisibility();
            updateGameSettingsSummary();
            saveGameSettings();
            // Re-render playlists to show coverage for selected provider (preserve valid selections)
            if (adminState.playlistData.length > 0) {
                renderPlaylists(adminState.playlistData, '', true);
            }
        });
    });

    // Crate Digger (ma_library) panel: settings, scan controls, backup and
    // the live match count. Mounted here so it shares the game-settings
    // persistence round-trip.
    setupLibrarySettings(saveGameSettings, opts.reloadPlaylists);
}

/**
 * Load saved settings from localStorage
 */
export async function loadSavedSettings() {
    try {
        const saved = localStorage.getItem(STORAGE_GAME_SETTINGS);
        if (saved) {
            const settings = JSON.parse(saved);
            // Crate Digger settings ride along in the same blob.
            try {
                if (typeof settings.libraryYearGate === 'string') adminState.libraryYearGate = settings.libraryYearGate;
                if (Number.isFinite(settings.libraryScanSize)) adminState.libraryScanSize = settings.libraryScanSize;
                if (Number.isFinite(settings.libraryPopPercent)) adminState.libraryPopPercent = settings.libraryPopPercent;
                if (Array.isArray(settings.libraryGenres)) adminState.libraryGenres = settings.libraryGenres;
                syncLibraryControls();
            } catch (e) { /* malformed — defaults stand */ }

            // Apply language
            if (settings.language) {
                adminState.selectedLanguage = settings.language;
                selectChip('.chip[data-lang]', (c) => c.dataset.lang === settings.language);
                if (window.BeatifyI18n) {
                    await BeatifyI18n.setLanguage(settings.language);
                    BeatifyI18n.initPageTranslations();
                    // The two JS-composed surfaces don't carry a data-i18n
                    // attribute, so initPageTranslations cannot reach them.
                    renderAutoAdvanceChips();
                    renderDifficultyHint();
                    refreshPartyLightsLabels();
                }
            }

            // Apply timer (#1867: coerce + range-check, and select the chip
            // from the normalized value so the highlight can't drift from the
            // value the game will actually use)
            const storedDuration = normalizeRoundDuration(settings.duration);
            if (storedDuration !== null) {
                adminState.selectedDuration = storedDuration;
                selectChip('.chip[data-duration]', (c) => parseInt(c.dataset.duration, 10) === storedDuration);
            }
            syncTimerChips();  // #4299, #4294

            // Apply reveal auto-advance (#1012). #2626: normalize first — a blob
            // written by an older build (or another device) can hold a value
            // the server no longer accepts, and selecting a chip for it would
            // show a setting the game is not running.
            if (typeof settings.revealAutoAdvance === 'number') {
                adminState.revealAutoAdvance = normalizeRevealAutoAdvance(settings.revealAutoAdvance);
                selectChip('.chip[data-reveal-advance]', (c) => parseInt(c.dataset.revealAdvance, 10) === adminState.revealAutoAdvance);
            }

            // Apply difficulty
            if (settings.difficulty) {
                adminState.selectedDifficulty = settings.difficulty;
                selectChip('.chip[data-difficulty]', (c) => c.dataset.difficulty === settings.difficulty);
                renderDifficultyHint();
            }

            // Apply artist challenge
            if (typeof settings.artistChallenge === 'boolean') {
                adminState.artistChallengeEnabled = settings.artistChallenge;
                const toggle = document.getElementById('artist-challenge-toggle');
                if (toggle) toggle.checked = settings.artistChallenge;
            }

            // #4284: minus points for wrong artist guesses
            if (typeof settings.artistPenalty === 'boolean') {
                adminState.artistPenaltyEnabled = settings.artistPenalty;
            }
            syncArtistPenaltyUI();

            // Apply movie quiz bonus (#947)
            if (typeof settings.movieQuiz === 'boolean') {
                adminState.movieQuizEnabled = settings.movieQuiz;
                const toggle = document.getElementById('movie-quiz-toggle');
                if (toggle) toggle.checked = settings.movieQuiz;
            }

            // Apply intro mode (Issue #23)
            if (typeof settings.introMode === 'boolean') {
                adminState.introModeEnabled = settings.introMode;
                const introToggle = document.getElementById('intro-mode-toggle');
                if (introToggle) introToggle.checked = settings.introMode;
            }

            // Apply closest wins mode (Issue #442)
            if (typeof settings.closestWinsMode === 'boolean') {
                adminState.closestWinsModeEnabled = settings.closestWinsMode;
                const closestToggle = document.getElementById('closest-wins-toggle');
                if (closestToggle) closestToggle.checked = settings.closestWinsMode;
            }

            // Apply ramp-up ordering (Issue #1726)
            if (typeof settings.rampupOrder === 'boolean') {
                adminState.rampupOrderEnabled = settings.rampupOrder;
                const rampupToggle = document.getElementById('rampup-order-toggle');
                if (rampupToggle) rampupToggle.checked = settings.rampupOrder;
            }

            // Apply Finale ×2 (Issue #1725)
            if (typeof settings.finaleDouble === 'boolean') {
                adminState.finaleDoubleEnabled = settings.finaleDouble;
                const finaleDoubleToggle = document.getElementById('finale-double-toggle');
                if (finaleDoubleToggle) finaleDoubleToggle.checked = settings.finaleDouble;
            }

            // Apply Finale Tiebreaker (Issue #1725)
            if (typeof settings.finaleTiebreaker === 'boolean') {
                adminState.finaleTiebreakerEnabled = settings.finaleTiebreaker;
                const finaleTbToggle = document.getElementById('finale-tiebreaker-toggle');
                if (finaleTbToggle) finaleTbToggle.checked = settings.finaleTiebreaker;
            }

            // Apply Comeback Token (Issue #1724)
            if (typeof settings.comebackToken === 'boolean') {
                adminState.comebackTokenEnabled = settings.comebackToken;
                const comebackToggle = document.getElementById('comeback-token-toggle');
                if (comebackToggle) comebackToggle.checked = settings.comebackToken;
            }

            // Apply Difficulty Bet Scaling (Issue #1727)
            if (typeof settings.difficultyBetScaling === 'boolean') {
                adminState.difficultyBetScalingEnabled = settings.difficultyBetScaling;
                const betScalingToggle = document.getElementById('difficulty-bet-scaling-toggle');
                if (betScalingToggle) betScalingToggle.checked = settings.difficultyBetScaling;
            }

            // Apply Sabotage (Issue #1665)
            if (typeof settings.sabotage === 'boolean') {
                adminState.sabotageEnabled = settings.sabotage;
            }
            if (typeof settings.sabotageRefill === 'boolean') {
                adminState.sabotageRefillEnabled = settings.sabotageRefill;  // #3881
            }
            syncSabotageChips();

            // Apply Title & Artist mode (#1180)
            if (typeof settings.titleArtistMode === 'boolean') {
                adminState.titleArtistModeEnabled = settings.titleArtistMode;
                const taToggle = document.getElementById('title-artist-mode-toggle');
                if (taToggle) taToggle.checked = settings.titleArtistMode;
            }
            // #3557: Race variant of Title & Artist
            if (typeof settings.titleArtistRaceMode === 'boolean') {
                adminState.titleArtistRaceModeEnabled = settings.titleArtistRaceMode;
                const raceToggle = document.getElementById('title-artist-race-toggle');
                if (raceToggle) raceToggle.checked = settings.titleArtistRaceMode;
            }
            syncTitleArtistModeUI();

            // #4293 / #4325: what players enter
            if (typeof settings.titleOnlyMode === 'boolean') {
                adminState.titleOnlyModeEnabled = settings.titleOnlyMode;
            }
            if (typeof settings.titleArtistChoiceMode === 'boolean') {
                adminState.titleArtistChoiceModeEnabled = settings.titleArtistChoiceMode;
            }
            syncTitleArtistModeUI();

            // Apply provider
            if (settings.provider) {
                adminState.selectedProvider = settings.provider;
                selectChip('.chip[data-provider]', (c) => c.dataset.provider === settings.provider);
            }
        }
    } catch (e) {
        console.warn('Failed to load saved settings:', e);
    }
    // Always update summary (uses current state values)
    updateGameSettingsSummary();
}

/**
 * Save game settings to localStorage
 */
export function saveGameSettings(lobbyPatch = {}) {
    // Apply lobby-mutable settings to an EXISTING game too (server no-ops
    // when none is active): device, TTS, party lights — otherwise changes
    // made after room creation only took effect one game later.
    // #3223: through postLobbyUpdate, so a refused speaker is put back. The
    // server applies TTS, lights and language even when it refuses the speaker.
    postLobbyUpdate({
        media_player: (adminState.selectedMediaPlayer || {}).entityId || null,
        tts: ttsConfig(),
        party_lights: partyLightsConfig(),
        ...lobbyPatch,  // #3056: e.g. { language } from the chip
    });

    try {
        const settings = {
            language: adminState.selectedLanguage,
            duration: adminState.selectedDuration,
            revealAutoAdvance: adminState.revealAutoAdvance,  // #1012
            difficulty: adminState.selectedDifficulty,
            artistChallenge: adminState.artistChallengeEnabled,
            artistPenalty: adminState.artistPenaltyEnabled,  // #4284
            movieQuiz: adminState.movieQuizEnabled,  // #947
            introMode: adminState.introModeEnabled,  // Issue #23
            closestWinsMode: adminState.closestWinsModeEnabled,  // Issue #442
            titleArtistMode: adminState.titleArtistModeEnabled,  // #1180
            titleArtistRaceMode: adminState.titleArtistRaceModeEnabled,  // #3557
            titleOnlyMode: adminState.titleOnlyModeEnabled,  // #4293
            titleArtistChoiceMode: adminState.titleArtistChoiceModeEnabled,  // #4325
            rampupOrder: adminState.rampupOrderEnabled,  // Issue #1726
            finaleDouble: adminState.finaleDoubleEnabled,  // Issue #1725
            finaleTiebreaker: adminState.finaleTiebreakerEnabled,  // Issue #1725
            comebackToken: adminState.comebackTokenEnabled,  // Issue #1724
            difficultyBetScaling: adminState.difficultyBetScalingEnabled,  // Issue #1727
            sabotage: adminState.sabotageEnabled,  // Issue #1665
            sabotageRefill: adminState.sabotageRefillEnabled,  // #3881
            provider: adminState.selectedProvider
        };
        // #2573: in den bestehenden Blob MERGEN statt ihn zu ersetzen.
        //
        // Das Objekt oben wird aus adminState gebaut, und zwei Einstellungen
        // haben dort kein Feld: `suddenDeathMode` und `maxRounds`. Beide
        // stammen aus dem Wizard und werden in admin.js beim Start direkt aus
        // dem localStorage gelesen — die Kommentare dort sagen das ausdruecklich.
        // Ein Ueberschreiben loeschte sie also: der Gastgeber waehlte im Wizard
        // Sudden Death und 20 Runden, tippte danach irgendeinen Chip im Admin
        // an, und das Spiel lief ohne beides.
        //
        // Der Merge behebt den Verlust unabhaengig davon, welche Schluessel
        // adminState kennt — auch fuer jeden kuenftigen, der denselben Weg geht.
        let bestehend = {};
        try {
            bestehend = JSON.parse(localStorage.getItem(STORAGE_GAME_SETTINGS) || '{}') || {};
        } catch (e) { bestehend = {}; }
        localStorage.setItem(
            STORAGE_GAME_SETTINGS,
            JSON.stringify(Object.assign({}, bestehend, settings)),
        );
    } catch (e) {
        console.warn('Failed to save settings:', e);
    }
}

/**
 * Update the game settings summary badge
 */
export function updateGameSettingsSummary() {
    const summary = document.getElementById('game-settings-summary');
    if (!summary) return;

    const difficultyLabels = { easy: 'Easy', normal: 'Normal', hard: 'Hard' };
    // #1180: year-round bonuses are suppressed while TA mode is on, so the badge
    // hides their icons too — but the underlying flags stay the host's untouched
    // source of truth (so toggling TA off restores them).
    const yearRoundActive = !adminState.titleArtistModeEnabled;
    const artistIcon = (yearRoundActive && adminState.artistChallengeEnabled) ? ' • 🎤' : '';
    const movieIcon = (yearRoundActive && adminState.movieQuizEnabled) ? ' • 🎬' : '';  // #947
    const introIcon = (yearRoundActive && adminState.introModeEnabled) ? ' • ⚡' : '';  // Issue #23
    const closestIcon = (yearRoundActive && adminState.closestWinsModeEnabled) ? ' • 🎯' : '';  // Issue #442
    const taIcon = adminState.titleArtistModeEnabled
        ? (adminState.titleArtistRaceModeEnabled ? ' • 🎵⚡' : ' • 🎵')  // #1180, #3557
        : '';
    // Issue #1726: ramp-up ordering is independent of the year-round bonuses
    // (it just reorders songs), so its icon shows regardless of TA mode.
    const rampupIcon = adminState.rampupOrderEnabled ? ' • 📈' : '';
    // Issue #1725: finale mechanics are mode-agnostic (end-game tension), so
    // their icons show regardless of TA mode.
    const finaleDoubleIcon = adminState.finaleDoubleEnabled ? ' • ✨' : '';
    const finaleTbIcon = adminState.finaleTiebreakerEnabled ? ' • ⚔️' : '';
    // Issue #1724: comeback token is mode-agnostic (rubber-banding), so its icon
    // shows regardless of TA mode.
    const comebackIcon = adminState.comebackTokenEnabled ? ' • 🎁' : '';
    // Issue #1727: difficulty bet scaling only affects the year-round bet, so
    // its icon shows only when year rounds are active (not in TA mode).
    const betScalingIcon = (yearRoundActive && adminState.difficultyBetScalingEnabled) ? ' • 🎲' : '';
    // Issue #1665: sabotage is mode-agnostic (hands out a token at game start
    // regardless of TA/year rounds), so its icon shows unconditionally.
    const sabotageIcon = adminState.sabotageEnabled ? ' • 💣' : '';

    summary.textContent = `${difficultyLabels[adminState.selectedDifficulty] || 'Normal'} • ${roundTimerLabel(adminState.selectedDuration)} • ${String(adminState.selectedLanguage || 'en').toUpperCase()}${taIcon}${artistIcon}${movieIcon}${introIcon}${closestIcon}${rampupIcon}${finaleDoubleIcon}${finaleTbIcon}${comebackIcon}${betScalingIcon}${sabotageIcon}`;
}

/** #4293: a pick made here is the host's own, not the playlist's. */
function _dropTitleOnlyAuto() {
    try {
        const s = JSON.parse(localStorage.getItem(STORAGE_GAME_SETTINGS) || '{}') || {};
        s.titleOnlyAuto = false;
        localStorage.setItem(STORAGE_GAME_SETTINGS, JSON.stringify(s));
    } catch (e) { /* private mode */ }
}

/** #4293 / #4325: chips of "What do players enter?", race and tiles exclusive. */
function _syncPlayersEnterUI() {
    const race = !!adminState.titleArtistRaceModeEnabled;
    if (race) adminState.titleArtistChoiceModeEnabled = false;
    const only = !!adminState.titleOnlyModeEnabled;
    const choice = !!adminState.titleArtistChoiceModeEnabled;
    const mark = (chip, on) => {
        chip.classList.toggle('chip--active', on);
        chip.setAttribute('aria-pressed', String(on));
    };
    document.querySelectorAll('.chip[data-ta-only]').forEach(
        (c) => mark(c, (c.dataset.taOnly === 'title') === only));
    document.querySelectorAll('.chip[data-ta-input]').forEach((c) => {
        mark(c, (c.dataset.taInput === 'choose') === choice);
        c.disabled = race && c.dataset.taInput === 'choose';
    });
    const raceToggle = document.getElementById('title-artist-race-toggle');
    if (raceToggle) raceToggle.disabled = choice;
    document.getElementById('ta-choose-blocked')?.classList.toggle('hidden', !race);
    document.getElementById('ta-race-blocked')?.classList.toggle('hidden', !choice);
}

/**
 * #1180: Title & Artist mode replaces the year round, so the year-only
 * bonuses (artist challenge, movie quiz, intro, closest wins) have nothing to
 * attach to. Hide and disable their setting-groups while TA mode is on.
 *
 * This is purely a visibility/disabled-state sync — it does NOT mutate the
 * year-round flags or the checkboxes. The host's real bonus preferences stay
 * the single source of truth (in the in-memory flags, the checkboxes, and
 * localStorage), so the save → reload → toggle-off cycle is lossless. The
 * actual suppression (forcing year-round bonuses off when TA mode is on) is
 * applied only when building the start-game payload, in startGame(), via
 * applyTitleArtistBonusPrecedence(). Forcing the flags off here instead would
 * persist false to localStorage and silently destroy the host's choices on
 * the next reload.
 */
export function syncTitleArtistModeUI() {
    // #3591: race is a variant of Title & Artist, so it is off whenever Title &
    // Artist is off. Clears a stale saved pair and a switched-off toggle alike.
    if (!adminState.titleArtistModeEnabled && adminState.titleArtistRaceModeEnabled) {
        adminState.titleArtistRaceModeEnabled = false;
    }
    var raceToggleEl = document.getElementById('title-artist-race-toggle');
    if (raceToggleEl) raceToggleEl.checked = !!adminState.titleArtistRaceModeEnabled;
    _syncPlayersEnterUI();
    // #1180: only the truly-incompatible modes are hidden in TA mode. Movie
    // quiz and intro mode are compatible bonuses, so they stay available.
    var ids = ['artist-challenge-toggle', 'closest-wins-toggle'];
    ids.forEach(function(id) {
        var input = document.getElementById(id);
        if (!input) return;
        var group = input.closest('.setting-group');
        if (group) group.classList.toggle('hidden', adminState.titleArtistModeEnabled);
        input.disabled = adminState.titleArtistModeEnabled;
    });
    // #1180 polish: year-distance difficulty doesn't apply in TA mode. Hide the
    // chips + year hint and show the fixed T&I scoring summary in their place.
    var diffRow = document.getElementById('admin-difficulty-row');
    if (diffRow) diffRow.classList.toggle('hidden', adminState.titleArtistModeEnabled);
    var diffHint = document.getElementById('admin-difficulty-hint');
    if (diffHint) diffHint.classList.toggle('hidden', adminState.titleArtistModeEnabled);
    var taSummary = document.getElementById('admin-difficulty-ta-summary');
    if (taSummary) {
        taSummary.classList.toggle('hidden', !adminState.titleArtistModeEnabled);
        // #3557: a race pays 10 + 10 to the first correct guess, no partials.
        var race = adminState.titleArtistRaceModeEnabled;
        var choice = adminState.titleArtistChoiceModeEnabled;
        var scoring = race ? ['wizard.step4.taRaceScoring', 'Title 10 · Artist 10 · first correct guess wins']
            : choice ? ['wizard.step4.taChoiceScoring', 'Title 10 · Artist 5']
            : ['wizard.step4.taScoring', 'Title 10 · Artist 5 · Partial 5/3'];
        if (adminState.titleOnlyModeEnabled) {
            scoring = (race || choice) ? ['wizard.step4.titleOnlyTileScoring', 'Title 10']
                : ['wizard.step4.titleOnlyScoring', 'Title 10 · Partial 5'];
        }
        taSummary.setAttribute('data-i18n', scoring[0]);
        taSummary.textContent = tr(scoring[0], scoring[1]);
    }
    // #3557: the race switch only exists under Title & Artist.
    var raceGroup = document.getElementById('title-artist-race-group');
    if (raceGroup) raceGroup.classList.toggle('hidden', !adminState.titleArtistModeEnabled);
    // #3106: the My Music song count depends on the mode.
    refreshLibraryMatchCount();
}
