/**
 * Beatify first-run wizard.
 *
 * Documented in DESIGN.md (## Patterns → First-run wizard).
 * State is driven by localStorage — we do NOT rely on /api/status fields that
 * don't exist (media_players[].selected, credentials.any). The wizard tracks
 * its own progress explicitly.
 *
 * ES module. Loaded via <script type="module"> in admin.html.
 * Pure helpers are also imported by custom_components/beatify/www/js/__tests__/wizard.test.js.
 */

import { getLibrarySourceStatus, mountLibraryPanel } from './admin/sections/library.js';
import {
    mount as plhMount,
    setSelection as plhSetSelection,
    refresh as plhRefresh,
    getPlaylistByPath as plhGetPlaylistByPath,
} from './playlist-hub.js';
import { PROVIDERS } from './providers.generated.js';
import { tr as _t } from './translate.js';  // #3582
import { titleOnlyAfterSelection } from './title-only-auto.js';  // #4293
import { createTvConnectionWatch } from './admin/browser-playback.js';
import { createModalFocusTrap } from './modal-focus-trap.js';
import {
    splitSpeakers,
    defaultVisible,
    buildOverrides,
    moreRowHtml,
    manageEntryHtml,
    manageViewHtml,
} from './admin/speaker-shortlist.js';
import {
    MIN_ROUNDS,
    roundCountOptions,
    clampRoundCount,
    availableSongs,
    estimateGameMinutes,
} from './round-count.js';
// #2625/#2626: the difficulty hints and the auto-advance delays come from the
// shared mirror of const.py. Both used to be written out again right here — the
// hints under a "keep in sync" comment that was the only safeguard.
import {
    DIFFICULTY_SCORING,
    REVEAL_AUTO_ADVANCE_OPTIONS,
    SAMPLE_DURATION_OPTIONS,
    SUDDEN_DEATH_MIN_PLAYERS,
    autoAdvanceChipLabel,
    difficultyHint,
    normalizeRevealAutoAdvance,
    normalizeSampleDuration,
    ROUND_DURATION_SONG,
    effectiveRoundTimer,
    isSongTimer,
    timerUnavailable,
} from './game-constants.js';

const LS_WIZARD_STATE = 'beatify_wizard_state';   // 'step1'|'step2'|'step3'|'step4'|'done'|'dismissed'
const LS_SELECTED_PLAYER = 'beatify_last_player'; // set by admin.js when a speaker is picked
const LS_GAME_SETTINGS = 'beatify_game_settings'; // set by admin.js, contains {provider, ...}

let _hubMounted = false;

// HTML-escape helpers. HA friendly_name / entity_id values come from devices
// and integrations on the LAN and are NOT trusted — a Sonos/Cast/DLNA device
// can advertise an arbitrary name (e.g. `<img src=x onerror=...>`) that HA
// stores as friendly_name. They must be escaped before entering innerHTML.
// escapeAttr also escapes quotes for use inside attribute values; escapeText
// is for text content between tags (#1370).
const escapeAttr = (s) => String(s).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const escapeText = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

// ------------------------------------------------------------------
// Pure helpers — exported for vitest
// ------------------------------------------------------------------

function _safeGet(ls, key) {
    try { return ls ? ls.getItem(key) : null; } catch (e) { return null; }
}

/**
 * Figure out the first incomplete required step (1-3) from localStorage signals.
 * Returns null once all three required steps are complete. Pure function.
 */
export function resumeAtStep(localStorage) {
    const state = _safeGet(localStorage, LS_WIZARD_STATE);
    if (state === 'done') return null;

    // Fast path: explicit step stored
    if (state === 'step2') return 2;
    if (state === 'step3') return 3;
    if (state === 'step4') return 4;
    if (state === 'step5') return 5;

    // Otherwise infer from the admin's own signals
    if (!_safeGet(localStorage, LS_SELECTED_PLAYER)) return 1;

    const settingsRaw = _safeGet(localStorage, LS_GAME_SETTINGS);
    let hasProvider = false;
    try {
        if (settingsRaw) hasProvider = !!JSON.parse(settingsRaw).provider;
    } catch (e) { /* malformed — treat as no provider */ }
    if (!hasProvider) return 2;

    return 3;
}

/**
 * Decide whether the wizard should appear on admin load.
 * True when the user has neither completed nor explicitly dismissed it.
 */
export function shouldTrigger(localStorage) {
    const state = _safeGet(localStorage, LS_WIZARD_STATE);
    if (state === 'done' || state === 'dismissed') return false;

    // Fresh user OR partial progress → show
    if (!state) {
        // No wizard state at all — show only if nothing was configured yet via the regular admin
        const hasPlayer = !!_safeGet(localStorage, LS_SELECTED_PLAYER);
        return !hasPlayer;
    }
    return true;
}

/**
 * A party is under way: a game past the lobby and not yet over, or a lobby
 * that guests have already joined. The auto-opening wizard must not cover it
 * (#4036). The empty lobby the home view creates on its own does not count.
 */
export function isPartyUnderWay(activeGame) {
    if (!activeGame || !activeGame.phase || activeGame.phase === 'END') return false;
    if (activeGame.phase !== 'LOBBY') return true;
    return Array.isArray(activeGame.players) && activeGame.players.length > 0;
}

/**
 * "Finish setup" pill is visible when the user dismissed the wizard AND
 * required steps (inferred from localStorage) are still incomplete.
 */
export function shouldShowPill(localStorage) {
    const state = _safeGet(localStorage, LS_WIZARD_STATE);
    if (state !== 'dismissed') return false;
    return resumeAtStep(localStorage) !== null;
}

/**
 * #1180: Step 4 game-mode toggle precedence.
 *
 * Title & Artist mode replaces the year round, so it's mutually exclusive with
 * the four year-round bonuses (artist challenge, movie quiz, intro, closest
 * wins). The exclusivity is ASYMMETRIC, mirroring admin.js's contract:
 *
 *   - Turning a year-round bonus ON turns TA mode OFF. TA is the replaceable
 *     round, so re-enabling a year bonus cleanly exits TA mode.
 *   - Turning TA mode ON does NOT touch the year-round flags. They stay the
 *     host's untouched source of truth so the wizard never persists `false`
 *     over a previously-true bonus into beatify_game_settings (admin.js reads
 *     that same key). Suppression while TA is on is applied later, only at
 *     start-game-payload build time, by admin.js's
 *     applyTitleArtistBonusPrecedence(). Forcing the flags off here instead
 *     would silently destroy the host's saved choices on the next admin reload.
 *
 * Pure function: returns a NEW flags object, never mutates the input. Exported
 * for vitest (the wizard module-internal state isn't otherwise testable).
 *
 * @param {Object} flags - { artistChallenge, movieQuiz, introMode,
 *   closestWinsMode, titleArtistMode } booleans (the wizard's chosen* state).
 * @param {string} key - which toggle the user flipped: 'artist' | 'movie' |
 *   'intro' | 'closest' | 'titleArtist'.
 * @param {boolean} value - the new value for that toggle.
 * @returns {Object} a new flags object with precedence applied.
 */
// Issue #1799 — the hint line of a mode card. When the mode is gated by an
// unmet requirement, the line carries the requirement itself instead of the
// mode description: on touch there is no hover, so the `title` tooltip that
// used to be the only explanation never shows.
export function modeHintHtml(disabled, gateText, hintHtml) {
    if (!disabled) return `<div class="wiz-mode-hint">${hintHtml}</div>`;
    return `<div class="wiz-mode-hint gated">🔒 ${escapeText(gateText)}</div>`;
}

// #3603: the race flag only counts while Title & Artist is on (same rule as the
// admin state, #3591). Otherwise it is off, so a stale saved `true` can't come
// back switched on when Title & Artist is chosen later.
export function raceModeFor(titleArtistMode, raceMode) {
    return titleArtistMode === true && raceMode === true;
}

export function applyGameModeTogglePrecedence(flags, key, value) {
    const next = { ...flags };
    switch (key) {
        case 'artist':
            next.artistChallenge = value;
            if (value) next.titleArtistMode = false;
            break;
        case 'movie':
            // #1180: movie quiz is a per-song bonus, compatible with TA mode.
            next.movieQuiz = value;
            break;
        case 'intro':
            // #1180: intro mode (shorter clip) is compatible with TA mode.
            next.introMode = value;
            break;
        case 'closest':
            next.closestWinsMode = value;
            if (value) next.titleArtistMode = false;
            break;
        case 'titleArtist':
            // #1180: Turning TA mode ON must NOT touch the year-round flags.
            // They stay the host's source of truth so the wizard never persists
            // `false` over a previously-true bonus into beatify_game_settings
            // (admin.js reads that same key). Suppression while TA is on is
            // applied later, only at start-game-payload build time, by
            // admin.js's applyTitleArtistBonusPrecedence(). Zeroing here would
            // silently destroy the host's saved choices on the next reload.
            next.titleArtistMode = value;
            break;
    }
    return next;
}

/**
 * Decide how the Step-4 difficulty area renders for the chosen core mode.
 * In Title & Artist mode the year-distance scoring bands don't apply, so the
 * Leicht/Normal/Schwer chips are hidden and a fixed T&I scoring summary is
 * shown in their place. Pure — no DOM, exported for vitest.
 *
 * @param {boolean} titleArtistMode
 * @returns {{ showChips: boolean, summaryKey: string|null }}
 */
export function difficultyDisplayFor(titleArtistMode, raceMode = false, titleOnly = false, choice = false) {
    if (!titleArtistMode) return { showChips: true, summaryKey: null };
    // #4293 / #4325: no artist points in Title only, no partials with tiles.
    if (titleOnly) {
        return { showChips: false, summaryKey: raceMode || choice
            ? 'wizard.step4.titleOnlyTileScoring' : 'wizard.step4.titleOnlyScoring' };
    }
    if (choice && !raceMode) return { showChips: false, summaryKey: 'wizard.step4.taChoiceScoring' };
    // #3557: a race pays 10 + 10 to the first correct guess, no partials.
    return raceMode
        ? { showChips: false, summaryKey: 'wizard.step4.taRaceScoring' }
        : { showChips: false, summaryKey: 'wizard.step4.taScoring' };
}

/**
 * Resolve the game-language default the wizard sends when starting a game.
 *
 * #1354: the browser language must win on EVERY wizard open, including a
 * first-time user with no saved settings — otherwise the wizard UI renders in
 * the browser locale (via BeatifyI18n auto-detect) while the started game goes
 * out as 'en', leaving the player/game screens stuck in English.
 *
 * Order: browser detection (navigator.language) → saved settings.language →
 * the caller's current default. Returns the resolved code (or `current` when
 * nothing else is available). Pure: `detectFn` and `saved` are injected so this
 * is unit-testable without a DOM.
 *
 * @param {function():string} [detectFn] - browser-language detector
 * @param {{language?: string}|null} [saved] - parsed saved game settings
 * @param {string} [current='en'] - fallback when neither source resolves
 * @returns {string}
 */
export function resolveGameLanguageDefault(detectFn, saved, current = 'en') {
    let resolved = null;
    try {
        if (typeof detectFn === 'function') resolved = detectFn();
    } catch (e) { /* ignore */ }
    if (!resolved && saved && saved.language) resolved = saved.language;
    return resolved || current;
}

/**
 * #1402-B8: decide whether the lights level-up should hydrate as ON from the
 * stored `beatify_party_lights` shape. An EXPLICIT `enabled:false` must stay
 * off — the old logic re-enabled lights whenever entities were still
 * configured, silently turning party lights back on after the user disabled
 * them. Mirrors the TTS rule: only "entities present with no explicit flag"
 * counts as implied-on.
 * @param {{enabled?: boolean, lights?: any}|null} s - parsed party-lights store
 * @returns {boolean}
 */
export function lightsLevelUpEnabledFromStored(s) {
    if (!s) return false;
    if (s.enabled === true) return true;
    return s.enabled === undefined && Array.isArray(s.lights) && s.lights.length > 0;
}

// ------------------------------------------------------------------
// DOM-driven controller (browser-only below this line)
// ------------------------------------------------------------------

let currentStep = 1;
let cachedStatus = null;
let cachedCapabilities = null;
let chosenSpeaker = null;
let chosenProvider = null;
const chosenPlaylists = new Set(); // paths — multi-select
// Step 4 (game mode) — default to what admin.js uses when beatify_game_settings is empty
let chosenDifficulty = 'normal';
let chosenDuration = 45;
// #3152: seconds the song plays in a round. 0 = the whole round, which is what
// every game did before the setting existed.
let chosenSampleDuration = 0;
let chosenRevealAutoAdvance = 0; // #1028: REVEAL auto-advance seconds (0 = off, default)
// #1475: rounds per game. 0 = every song, which is what every game did before
// this setting existed.
let chosenMaxRounds = 0;
let chosenLanguage = 'en';
// Game-mode toggles (defaults match admin.js: artistChallenge on, movieQuiz on, intro off, closestWins off)
let chosenArtistChallenge = true;
let chosenArtistPenalty = false;    // #4284: minus points for a wrong artist guess
let chosenMovieQuiz = true;
let chosenIntroMode = false;
let chosenClosestWins = false;
let chosenSuddenDeath = true; // Issue #827 — default ON (unlike the other bonuses); gated to >=3 players
let chosenTitleArtistMode = false; // #1180
// #3557: the live Race variant of Title & Artist. Kept as its own flag so a
// trip to Year mode and back keeps the host's choice; it only takes effect
// (and is only sent) while chosenTitleArtistMode is on.
let chosenTitleArtistRaceMode = false;
// #4293 / #4325: Title only and tiles, both only sent under Title & Artist.
// `chosenTitleOnlyAuto` marks a Title only the playlist selection switched on.
let chosenTitleOnly = false;
let chosenTitleOnlyAuto = false;
let chosenTitleChoice = false;
// #2692: the six modes that shipped complete and unreachable — their only
// switches lived in the flat admin panel that CSS hides (admin.html:581-656,
// styles.css:10181). All six default OFF, which is what every game has been
// running since the wizard rewrite; the play style below is what turns them on.
let chosenRampupOrder = false;        // #1726
let chosenFinaleDouble = false;       // #1725
let chosenFinaleTiebreaker = false;   // #1725
let chosenComebackToken = false;      // #1724
let chosenBetScaling = false;         // #1727
let chosenSabotage = false;           // #1665
let chosenSabotageRefill = false;     // #3887: new token every 7 songs (only counts while sabotage is on)
// #2692: which play style is selected, or null for a hand-picked combination.
let chosenPlayStyle = 'classic';
// KISS (sheet option B): the switches whose long description is open.
const expandedModeHints = new Set();
const chosenLevelUps = { lights: false, tts: false };
// Details the user sets when a level-up is toggled on
let cachedLights = null; // HA lights from /api/lights
const chosenLightEntityIds = new Set();
let chosenLightIntensity = 'medium'; // subtle | medium | party
let chosenLightMode = 'dynamic'; // static | dynamic | wled
const chosenWledPresets = {}; // { LOBBY: 1, PLAYING: 2, ... }
const WLED_PHASES = ['LOBBY', 'PLAYING', 'REVEAL', 'STREAK', 'COUNTDOWN', 'END'];
let chosenTtsEntityId = '';
let chosenTtsPreset = 'standard'; // minimal | standard | full | custom
let cachedTtsEntities = null; // #1073: [{entity_id, friendly_name}], lazy-fetched

const TOTAL_STEPS = 5; // 1:speakers 2:music 3:playlist 4:game-mode 5:level-up (+ done frame)

// #3390: a failed load is not an empty list. Each loader reports whether it
// got an answer, so "No speakers found, install Music Assistant" is only shown
// after Home Assistant really said "none" — never after it did not answer.
let statusLoadFailed = false;
let lightsLoadFailed = false;
let ttsLoadFailed = false;

/**
 * GET a JSON endpoint and say whether it worked (#3390).
 * @returns {Promise<{ok: boolean, data: any}>}
 */
export async function fetchJsonResult(url, fetchFn) {
    try {
        const r = await fetchFn(url);
        if (!r.ok) return { ok: false, data: null };
        return { ok: true, data: await r.json() };
    } catch (e) {
        return { ok: false, data: null };
    }
}

async function _fetchStatus() {
    const res = await fetchJsonResult('/beatify/api/status', (u) => BeatifyAuth.fetch(u));
    statusLoadFailed = !res.ok;
    return res.ok ? res.data : null;
}

async function _fetchCapabilities() {
    try {
        const r = await BeatifyAuth.fetch('/beatify/api/capabilities');
        if (!r.ok) return { has_lights: true, has_tts: true };
        return await r.json();
    } catch (e) {
        return { has_lights: true, has_tts: true };
    }
}

// #3390: null (not []) on failure, so the next visit to step 5 asks again.
async function _fetchLights() {
    const res = await fetchJsonResult('/beatify/api/lights', (u) => BeatifyAuth.fetch(u));
    lightsLoadFailed = !res.ok;
    if (!res.ok) return null;
    return (res.data && res.data.lights) || [];
}

// #1073: list registered tts.* entities for the Step 5 dropdown picker.
async function _fetchTtsEntities() {
    const res = await fetchJsonResult('/beatify/api/tts-entities', (u) => BeatifyAuth.fetch(u));
    ttsLoadFailed = !res.ok;
    if (!res.ok) return null;
    return (res.data && res.data.entities) || [];
}

/**
 * The error block for a list that did not load (#3390): what happened, what
 * to do, and a button that asks again. `kind` names the list for the button.
 * Pure, exported for the tests.
 */
export function loadErrorHtml(kind, translate) {
    const t = translate || _t;
    const texts = {
        speakers: [
            t('wizard.loadError.speakersTitle', "Couldn't load your speakers"),
            t('wizard.loadError.speakersHint', "Home Assistant didn't answer. Your speakers are probably fine. Try again."),
        ],
        lights: [
            t('wizard.loadError.lightsTitle', "Couldn't load your lights"),
            t('wizard.loadError.hint', "Home Assistant didn't answer. Try again."),
        ],
        tts: [
            t('wizard.loadError.ttsTitle', "Couldn't load your voice services"),
            t('wizard.loadError.hint', "Home Assistant didn't answer. Try again."),
        ],
    };
    const [title, hint] = texts[kind] || texts.lights;
    const retry = t('common.retry', 'Try Again');
    if (kind === 'speakers') {
        return `<div class="wiz-row" style="cursor:default" role="alert"><div class="wiz-row-text"><div class="wiz-row-name">${escapeText(title)}</div><div class="wiz-row-sub">${escapeText(hint)}</div></div><button type="button" class="btn btn-ghost" data-wiz-retry="speakers">${escapeText(retry)}</button></div>`;
    }
    return `<div class="wiz-detail-empty" role="alert"><div>${escapeText(title)}</div><div>${escapeText(hint)}</div><button type="button" class="btn btn-ghost wiz-detail-test" data-wiz-retry="${escapeAttr(kind)}">${escapeText(retry)}</button></div>`;
}

// Hydrate level-up details from the existing admin localStorage shapes
function _hydrateLevelUpDetails() {
    try {
        const rawL = localStorage.getItem('beatify_party_lights');
        if (rawL) {
            const s = JSON.parse(rawL);
            if (Array.isArray(s.lights)) s.lights.forEach((id) => chosenLightEntityIds.add(id));
            if (s.intensity) chosenLightIntensity = s.intensity;
            if (s.light_mode) chosenLightMode = s.light_mode;
            if (s.wled_presets && typeof s.wled_presets === 'object') {
                Object.assign(chosenWledPresets, s.wled_presets);
            }
            // #1011 follow-up: hydrate the lights-on toggle when the user
            // previously configured lights. Without this, re-entering the
            // wizard with existing lights leaves chosenLevelUps.lights=false,
            // so _persistLevelUpDetails skips the lights branch and the
            // `enabled: true` fix from PR #1031 never gets written to
            // localStorage. Mirror of the TTS hydration on line below.
            // #1402-B8: respect an EXPLICIT disable. The old condition re-enabled
            // lights whenever entities were still configured (s.lights non-empty),
            // even after the user set s.enabled=false — so re-entering the wizard
            // silently turned party lights back on. Mirror the TTS hydrate below:
            // only treat "entities present, no explicit flag" as implied-on.
            if (lightsLevelUpEnabledFromStored(s)) {
                chosenLevelUps.lights = true;
            }
        }
        const rawT = localStorage.getItem('beatify_tts');
        if (rawT) {
            const s = JSON.parse(rawT);
            if (s.entity_id) chosenTtsEntityId = s.entity_id;
            // `preset` is written by both the admin TTS panel and this wizard.
            // Pre-preset configs simply fall back to the 'standard' default.
            if (s.preset) chosenTtsPreset = s.preset;
            // #1011 follow-up: legacy payloads have entity_id but no
            // explicit `enabled` key. Treat "entity selected with no
            // explicit flag" as implied on, mirroring the lights hydrate.
            if (s.enabled === true || (s.enabled === undefined && !!s.entity_id)) {
                chosenLevelUps.tts = true;
            }
        }
    } catch (e) { /* ignore */ }
}

function _setProgress(step, animate) {
    // #3367: the bar only moves on a step change. Opening or resuming the wizard
    // writes the same classes without this one and shows the final bar at once.
    document.getElementById('wiz-progress')?.classList?.toggle('wiz-progress--live', !!animate);
    const segs = document.querySelectorAll('#wiz-progress .wiz-seg');
    segs.forEach((seg, i) => {
        const stepNum = i + 1;
        seg.classList.remove('filled', 'active');
        if (stepNum < step) seg.classList.add('filled');
        else if (stepNum === step) seg.classList.add('active');
    });
}

let _wizLibraryInst = null;

/**
 * #3983: the playlists that describe the game. My Music (ma_library) plays
 * from the library pool and has no playlist picker, so a pick left over from
 * another service (or the hub's hidden preselection) must not feed the round
 * count, the "How long?" options or the summary. `chosenPlaylists` itself is
 * left alone, so switching back to another service shows the earlier pick.
 *
 * @param {string|null} provider
 * @param {Iterable<string>} chosen
 * @returns {string[]}
 */
export function playlistPathsForProvider(provider, chosen) {
    return provider === 'ma_library' ? [] : Array.from(chosen || []);
}

/**
 * #3983: the Playlist line of the finished summary. My Music shows its own
 * name, never the playlist picked before.
 *
 * @param {string|null} provider
 * @param {string[]} paths  already provider-filtered paths
 * @param {(path: string) => string} nameOf
 * @param {Function} t
 * @returns {string}
 */
export function playlistSummaryLabel(provider, paths, nameOf, t) {
    if (provider === 'ma_library') return t('admin.providerMyLibrary', 'My Music');
    if (paths.length === 1) return nameOf(paths[0]);
    if (paths.length > 1) {
        return t('wizard.summary.playlistsPicked', '{n} picked · {first} + more', {
            n: String(paths.length),
            first: nameOf(paths[0]),
        });
    }
    return '—';
}

function _chosenPlaylistPaths() {
    return playlistPathsForProvider(chosenProvider, chosenPlaylists);
}

function _isLibraryProvider() {
    return chosenProvider === 'ma_library';
}

/**
 * Step 3 has two faces: the Playlist Hub for streaming providers, or the
 * Crate Digger panel (settings + background scan) for ma_library — which
 * GENERATES its playlist, so picking curated ones makes no sense there.
 */
function _syncStep3Mode() {
    const hub = document.getElementById('playlist-hub-root');
    const wrap = document.getElementById('wiz-library-wrap');
    if (!hub || !wrap) return;
    const isLib = _isLibraryProvider();
    hub.classList.toggle('hidden', isLib);
    wrap.classList.toggle('hidden', !isLib);
    // Upstream hides the wizard's CTA band on frame 3 because the Playlist
    // Hub brings its own Back/Continue. Crate Digger has no hub, so without
    // this flag step 3 has no navigation at all. library.css restores the
    // band for `body.wiz-lib-step`.
    document.body.classList.toggle('wiz-lib-step', isLib);
    if (isLib) {
        const root = document.getElementById('wiz-library-root');
        if (root && !_wizLibraryInst) {
            _wizLibraryInst = mountLibraryPanel(root, {
                mode: 'wizard',
                onChanged: _persistGameSettings,
                // #2939: the playlist check re-labels Continue ("Continue with 37 songs").
                onSourceChanged: () => { if (currentStep === 3) _updateCta(); },
            });
        } else if (_wizLibraryInst) {
            _wizLibraryInst.refresh();
        }
    }
}

/**
 * #3367: which way a step change moves. 'forward' comes from the right, 'back'
 * from the left, null does not move at all.
 * @param {number} from
 * @param {number} to
 * @param {boolean} reduced - prefers-reduced-motion
 * @returns {'forward'|'back'|null}
 */
export function wizardStepDirection(from, to, reduced) {
    if (reduced || from === to) return null;
    return to > from ? 'forward' : 'back';
}

function _reducedMotion() {
    return !!(typeof window !== 'undefined' && window.matchMedia
        && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
}

// ------------------------------------------------------------------
// #3391: Android Back (and the browser's Back) goes one step back
// ------------------------------------------------------------------
// Without a history entry of its own the wizard is one page, so the system
// Back left the admin for whatever HA page came before — mid-setup, with the
// host's choices only rescued by localStorage. Now, while the wizard is past
// its first step, one "guard" entry sits on top of the history. Back pops it,
// the wizard shows the step before, and the guard goes back on if there is
// still a step to return to. On step 1, or once the wizard is closed, there is
// no guard, so Back behaves as it always did. One entry at most, however many
// steps are walked: going forward and back in the wizard never piles up
// history the host would have to press through later.

/**
 * Pure, exported for the #3391 tests.
 * @param {Object} deps
 * @param {{pushState: Function, back: Function}} deps.history
 * @param {() => boolean} deps.isOpen - the wizard is on screen
 * @param {() => number} deps.getStep
 * @param {() => void} deps.stepBack - show the step before (calls sync again)
 */
export function createWizardBackGuard({ history, isOpen, getStep, stepBack }) {
    let guarded = false;
    let swallowNextPop = false;
    function sync() {
        if (!history) return;
        const want = isOpen() && getStep() > 1;
        if (want && !guarded) {
            try {
                history.pushState({ beatifyWizardGuard: true }, '');
                guarded = true;
            } catch (e) { /* sandboxed frame — Back stays as it was */ }
        } else if (!want && guarded) {
            // Our entry is on top; take it off so the next Back leaves as usual.
            guarded = false;
            swallowNextPop = true;
            try { history.back(); } catch (e) { swallowNextPop = false; }
        }
    }
    function onPopState() {
        if (swallowNextPop) { swallowNextPop = false; return; }
        if (!guarded) return;  // not our entry
        guarded = false;
        if (isOpen() && getStep() > 1) stepBack();
        else sync();
    }
    return { sync, onPopState, isGuarded: () => guarded };
}

let _backGuard = null;

function _wizardOpen() {
    const root = document.getElementById('wizard-root');
    return !!root && !root.classList.contains('hidden');
}

function _syncBackGuard() {
    if (_backGuard) _backGuard.sync();
}

/**
 * @param {number} n - the step to show
 * @param {Object} [opts]
 * @param {boolean} [opts.instant] - opening or resuming: the final picture, no movement
 */
export function _showFrame(n, opts = {}) {
    // Play without a speaker: a browser target plays Deezer previews only, so
    // step 2 (the music service) has nothing to ask. Going forward it is
    // skipped, going back from step 3 it lands on step 1.
    if (n === 2 && isBrowserTargetId(chosenSpeaker)) {
        chosenProvider = 'deezer';
        n = currentStep >= 3 ? 1 : 3;
        if (n === 3) _persistGameSettings();
    }
    _closeMoreSheet();  // KISS option B: the step 4 sheet never outlives its step
    const direction = opts.instant ? null : wizardStepDirection(currentStep, n, _reducedMotion());
    document.querySelectorAll('.wiz-frame').forEach((frame) => {
        const frameNum = parseInt(frame.dataset.frame, 10);
        if (frameNum === n) {
            frame.removeAttribute('hidden');
            if (direction && frame.animate) {
                const dx = direction === 'forward' ? 48 : -48;
                frame.animate(
                    [{ transform: `translateX(${dx}px)`, opacity: 0 }, { transform: 'none', opacity: 1 }],
                    { duration: 240, easing: 'cubic-bezier(.2,.7,.2,1)' }
                );
            }
        } else frame.setAttribute('hidden', '');
    });
    currentStep = n;
    // #3987: step 4 shows numbers that depend on the service and playlist
    // picked on the way here (song count, minutes, round presets, summary).
    // Draw it on every entry, also when resuming from localStorage.
    if (n === 4) _renderGameMode();
    if (n === 3) {
        _syncStep3Mode();
    } else {
        document.body.classList.remove('wiz-lib-step');
    }
    _setProgress(Math.min(n, TOTAL_STEPS), !!direction);
    _updateCta();
    _syncBackGuard();  // #3391
    // Persist wizard state so refresh / revisit resumes at the right step.
    // Skip step 6 (done) here — _advance() writes the final 'done' state.
    if (n >= 1 && n <= 5) {
        try { localStorage.setItem(LS_WIZARD_STATE, `step${n}`); } catch (e) { /* private mode */ }
    }
}

function _updateCta() {
    const nextBtn = document.getElementById('wiz-next');
    const backBtn = document.getElementById('wiz-back');
    const skipBtn = document.getElementById('wiz-skip');
    if (!nextBtn || !backBtn) return;

    // Step 3 hands the entire CTA to the Playlist Hub — hide the legacy
    // wiz-next AND wiz-back so we don't stack chrome. Hub renders its
    // own Back + Continue in a single row.
    if (currentStep === 3 && !_isLibraryProvider()) {
        nextBtn.style.display = 'none';
        backBtn.style.display = 'none';
    } else {
        nextBtn.style.display = '';
        backBtn.style.display = currentStep > 1 ? '' : 'none';
    }

    if (currentStep === 1) {
        nextBtn.textContent = _t('wizard.continue', 'Continue');
        nextBtn.disabled = !chosenSpeaker;
    } else if (currentStep === 2) {
        nextBtn.textContent = _t('wizard.continue', 'Continue');
        // Block Continue unless the picked provider is supported on the picked
        // speaker — prevents #772-style silent failures at playback time.
        nextBtn.disabled = !chosenProvider || !_providerSupported(chosenProvider);
    } else if (currentStep === 3 && _isLibraryProvider()) {
        // Crate Digger generates its own playlist — nothing to select, so
        // Continue is always available. #2939: with a Music Assistant playlist
        // as the source it needs a checked playlist with usable songs, and
        // the button carries the number, so the collapsed "37 of 45" line is
        // not the only place the host reads it.
        const src = getLibrarySourceStatus();
        if (src.playlist && src.ready) {
            nextBtn.textContent = _t('wizard.continueWithSongs', 'Continue with {n} songs', { n: String(src.songs) });
        } else {
            nextBtn.textContent = _t('wizard.continue', 'Continue');
        }
        nextBtn.disabled = src.playlist && !src.ready;
    } else if (currentStep === 3) {
        // Not shown — hub's Continue takes over. Keep the disabled/text
        // logic so if CSS ever un-hides it the behavior is correct.
        const n = chosenPlaylists.size;
        nextBtn.textContent = n > 1
            ? `${_t('wizard.continue', 'Continue')} (${n})`
            : _t('wizard.continue', 'Continue');
        nextBtn.disabled = n === 0;
    } else if (currentStep === 4) {
        // Game-mode step: always has valid defaults, Continue is always enabled
        nextBtn.textContent = _t('wizard.continue', 'Continue');
        nextBtn.disabled = false;
    } else if (currentStep === 5) {
        nextBtn.textContent = _t('wizard.finish', 'Finish');
        nextBtn.disabled = false;
    } else if (currentStep === 6) {
        nextBtn.textContent = _t('wizard.goToLobby', 'Go to lobby');
        nextBtn.disabled = false;
    }

    if (skipBtn) skipBtn.style.display = currentStep < 6 ? '' : 'none';
}

// ------------------------------------------------------------------
// Step renderers
// ------------------------------------------------------------------

// Match admin.js:126 PLATFORM_LABELS so the wizard shows "Sonos" / "Music Assistant"
// instead of the raw lowercase HA platform slug.
const PLATFORM_LABELS = {
    music_assistant: 'Music Assistant',
    sonos: 'Sonos',
    alexa_media: 'Alexa',
    alexa: 'Alexa',
};

function _platformLabel(raw) {
    if (!raw) return '';
    return PLATFORM_LABELS[raw] || raw;
}

// SVG icon for the speaker-row avatar. Single generic speaker silhouette —
// the platform name already appears below, no need to disambiguate by icon.
const SPEAKER_ICON = `<svg class="wiz-row-avatar-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="2" width="14" height="20" rx="2"/><circle cx="12" cy="15" r="3"/><line x1="12" y1="7" x2="12.01" y2="7"/></svg>`;
// #2583: PLAYLIST_ICON was declared here and never used.

// Summarize a speaker's service capabilities for the Step 1 badge.
function _capabilityBadge(player) {
    return capabilityBadgeForPlayer(player, PROVIDERS, {
        none: _t('wizard.step1.capNone', 'No services'),
        all: _t('wizard.step1.capAll', 'All services'),
        most: _t('wizard.step1.capMost', 'All major services'),
        onlyTemplate: _t('wizard.step1.capOnlyTemplate', '{provider} only'),
        moreTemplate: _t('wizard.step1.capMoreTemplate', '{provider} +{count}'),
    });
}

// Play without a speaker (design gate 2026-11-08, variant B).
const TV_ICON = `<svg class="wiz-row-avatar-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="4" width="20" height="13" rx="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/></svg>`;
const PHONE_ICON = `<svg class="wiz-row-avatar-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="6" y="2" width="12" height="20" rx="2"/><line x1="11" y1="18" x2="13" y2="18"/></svg>`;
const ROW_CHECK = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" class="wiz-row-check"><path d="M5 12l5 5L20 7"/></svg>';

/** True for the TV-screen and this-phone targets. */
export function isBrowserTargetId(entityId) {
    return entityId === 'beatify_browser.tv' || entityId === 'beatify_browser.phone';
}

/**
 * The "without a speaker" group of step 1: label, TV screen, this phone, and
 * the plain-text source note. Pure, so it is unit-tested.
 * @param {Array} targets - status entries with `browser_target`
 * @param {string|null} selectedId - the chosen speaker
 * @param {(key: string, fallback: string) => string} t - translate
 * @returns {string} HTML ('' without targets)
 */
export function browserTargetGroupHtml(targets, selectedId, t) {
    if (!targets || targets.length === 0) return '';
    const rows = targets.map((p) => {
        const isTv = p.browser_target === 'tv';
        const selected = selectedId === p.entity_id;
        const name = isTv ? t('browserTarget.tvName', 'TV screen') : t('browserTarget.phoneName', 'This phone');
        const nameBadge = isTv
            ? ''
            : ` <span class="target-badge target-badge--device">${escapeText(t('browserTarget.phoneBadge', 'This device'))}</span>`;
        let sub;
        if (isTv) {
            const state = p.connected
                ? `<span class="target-badge target-badge--ok">${escapeText(t('browserTarget.tvConnected', 'connected'))}</span>`
                : escapeText(t('browserTarget.tvOpenHint', 'Open the TV page on it'));
            sub = `${escapeText(t('browserTarget.tvSub', 'Sound from the TV'))} · ${state}`;
        } else {
            sub = escapeText(t('browserTarget.phoneSub', 'For small groups'));
        }
        return `<button type="button" class="wiz-row ${selected ? 'selected' : ''}" data-entity-id="${escapeAttr(p.entity_id)}" data-browser-target="${escapeAttr(p.browser_target)}">
          <div class="wiz-row-avatar wiz-row-avatar--browser">${isTv ? TV_ICON : PHONE_ICON}</div>
          <div class="wiz-row-text">
            <div class="wiz-row-name wiz-row-name--with-badge">${escapeText(name)}${nameBadge}</div>
            <div class="wiz-row-sub">${sub}</div>
          </div>
          ${selected ? ROW_CHECK : ''}
        </button>`;
    }).join('');
    return `<div class="wiz-group-label">${escapeText(t('browserTarget.group', 'Without a speaker · 30-s previews'))}</div>${rows}<p class="wiz-group-note">${escapeText(t('browserTarget.source', 'Previews: Deezer'))}</p>`;
}

// While the TV row says its page is not open, ask every few seconds and
// re-render step 1 once it is.
let _tvWatch = null;
function _watchTv(targets) {
    const tv = (targets || []).find((p) => p.browser_target === 'tv');
    if (!_tvWatch) {
        _tvWatch = createTvConnectionWatch({
            fetchFn: (url) => fetch(url),
            onConnected: async () => {
                cachedStatus = await _fetchStatus();
                _renderSpeakers();
            },
            isVisible: () => currentStep === 1 && _wizardOpen()
                && (typeof document === 'undefined' || document.visibilityState !== 'hidden'),
        });
    }
    if (tv && !tv.connected) {
        if (!_tvWatch.isRunning()) _tvWatch.start();
    } else {
        _tvWatch.stop();
    }
}

function _renderSpeakers() {
    const list = document.getElementById('wiz-speaker-list');
    if (!list) return;
    const players = (cachedStatus && cachedStatus.media_players) || [];
    if (players.length === 0 && statusLoadFailed) {
        // #3390: Home Assistant did not answer — not "no speakers".
        list.innerHTML = loadErrorHtml('speakers');
        list.querySelector('[data-wiz-retry="speakers"]')?.addEventListener('click', async () => {
            cachedStatus = await _fetchStatus();
            _renderSpeakers();
            _renderProviders();
            _updateCta();
        });
        return;
    }
    // Play without a speaker: the TV screen and this phone come in the same
    // list, flagged `browser_target`, and get their own group below.
    const speakers = players.filter((p) => !p.browser_target);
    const browserTargets = players.filter((p) => p.browser_target);
    if (players.length === 0) {
        list.innerHTML = `<div class="wiz-row" style="cursor:default"><div class="wiz-row-text"><div class="wiz-row-name">${_t(
            'wizard.step1.empty',
            'No speakers found yet'
        )}</div><div class="wiz-row-sub">${_t(
            'wizard.step1.emptyHint',
            'Install Music Assistant and refresh'
        )}</div></div></div>`;
        return;
    }
    // #3537: the manage view replaces the list while it is open, and its own
    // Save takes the place of the wizard's Continue.
    document.getElementById('wizard-root')?.classList.toggle('wiz-managing-speakers', !!_speakerManage);
    if (_speakerManage) {
        _renderSpeakerManage(list, speakers);
        return;
    }
    const { short, more } = splitSpeakers(speakers, chosenSpeaker);
    if (more.length === 0) _speakerMoreExpanded = false;
    const moreHtml = more.length
        ? moreRowHtml(more.length, _speakerMoreExpanded, _t)
            + (_speakerMoreExpanded
                ? `<div class="wiz-list wiz-speaker-more" id="wiz-speaker-more">${more.map(_speakerRowHtml).join('')}</div>`
                : '')
        : '';
    list.innerHTML = short.map(_speakerRowHtml).join('')
        + moreHtml
        + (speakers.length ? manageEntryHtml(_t) : '')
        + browserTargetGroupHtml(browserTargets, chosenSpeaker, _t);
    list.querySelector('[data-wiz-more]')?.addEventListener('click', () => {
        _speakerMoreExpanded = !_speakerMoreExpanded;
        _renderSpeakers();
        list.querySelector('[data-wiz-more]')?.focus();
    });
    list.querySelector('[data-wiz-manage]')?.addEventListener('click', () => {
        _openSpeakerManage(speakers);
    });
    _watchTv(browserTargets);
    _bindSpeakerRows(list);
}

// One speaker row of step 1 (short list and the expanded rest alike).
function _speakerRowHtml(p) {
    const selected = chosenSpeaker === p.entity_id;
    const platform = _platformLabel(p.platform) || p.state || '';
    const badge = _capabilityBadge(p);
    // Summarized badges keep the full service list on a title tooltip so
    // no information is lost (#1319 AC: full list still discoverable).
    const badgeTitle = badge && badge.title ? ` title="${badge.title}"` : '';
    const badgeHtml = badge
        ? `<span class="cap-dot" aria-hidden="true"></span><span class="cap-badge ${badge.cls}"${badgeTitle}>${badge.label}</span>`
        : '';
    return `<button type="button" class="wiz-row ${selected ? 'selected' : ''}" data-entity-id="${escapeAttr(p.entity_id)}">
  <div class="wiz-row-avatar">${SPEAKER_ICON}</div>
  <div class="wiz-row-text">
    <div class="wiz-row-name">${escapeText(p.friendly_name || p.entity_id)}</div>
    <div class="wiz-row-sub">${platform}${badgeHtml}</div>
  </div>
  ${selected ? '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" class="wiz-row-check"><path d="M5 12l5 5L20 7"/></svg>' : ''}
</button>`;
}

function _bindSpeakerRows(list) {
    list.querySelectorAll('.wiz-row[data-entity-id]').forEach((btn) => {
        btn.addEventListener('click', () => {
            const newSpeaker = btn.dataset.entityId;
            const speakerChanged = chosenSpeaker !== newSpeaker;
            chosenSpeaker = newSpeaker;
            try { localStorage.setItem(LS_SELECTED_PLAYER, chosenSpeaker); } catch (e) { /* private mode */ }
            // #1927: tell admin.js that this device just changed its speaker, so
            // an /api/status snapshot that was already in flight cannot reconcile
            // the fresh pick away. The POST still happens at wizard finish.
            try { window.BeatifyNoteLocalSetupWrite?.(); } catch (e) { /* admin core not loaded */ }
            // Switching speakers invalidates the provider step — stale explainer
            // would reference the previous platform, and a previously-picked
            // provider may no longer be supported.
            _hideProviderExplainer();
            if (speakerChanged && chosenProvider && !_providerSupported(chosenProvider)) {
                // Clear the now-unsupported provider so Step 2 doesn't trap the
                // user with a selection they can't complete.
                chosenProvider = null;
            }
            // A browser target plays Deezer previews: no service to pick.
            if (isBrowserTargetId(chosenSpeaker)) chosenProvider = 'deezer';
            _renderSpeakers();
            if (speakerChanged) {
                // #3367: the list was just rebuilt, so look the tapped row up again.
                const row = Array.from(list.querySelectorAll('.wiz-row[data-entity-id]'))
                    .find((r) => r.dataset.entityId === newSpeaker);
                if (row) window.BeatifyUtils?.pickFeedback?.(row, row.querySelector('.wiz-row-check'));
            }
            // Capability set changed — Step 2's chip dimming must be recomputed
            // or users see stale lock icons from the previous speaker.
            _renderProviders();
            _updateCta();
        });
    });
}

// #3537: Step 1 shows a short list; the rest sits behind "Show N more".
let _speakerMoreExpanded = false;
// The "Choose which speakers show here" view while it is open:
// { draft: {entity_id: on}, previous: {shown, hidden}, error, saving }.
let _speakerManage = null;

async function _openSpeakerManage(speakers) {
    const draft = {};
    for (const p of speakers) draft[p.entity_id] = defaultVisible(p);
    _speakerManage = { draft, previous: {}, error: '', saving: false };
    _renderSpeakers();
    // The stored choice also holds speakers that are not in the list right
    // now; read it so saving keeps them.
    try {
        const r = await BeatifyAuth.fetch('/beatify/api/speaker-visibility');
        if (r && r.ok && _speakerManage) _speakerManage.previous = await r.json();
    } catch (e) { /* keep {} — the listed speakers are still saved */ }
}

function _renderSpeakerManage(list, speakers) {
    const m = _speakerManage;
    list.innerHTML = manageViewHtml(speakers, m.draft, {
        t: _t,
        platformLabel: _platformLabel,
        error: m.error,
        saving: m.saving,
    });
    list.querySelectorAll('[data-vis-id]').forEach((row) => {
        row.addEventListener('click', () => {
            const id = row.dataset.visId;
            m.draft[id] = !m.draft[id];
            _renderSpeakers();
            list.querySelector(`[data-vis-id="${CSS.escape(id)}"]`)?.focus();
        });
    });
    list.querySelector('[data-vis-cancel]')?.addEventListener('click', () => {
        _speakerManage = null;
        _renderSpeakers();
        list.querySelector('[data-wiz-manage]')?.focus();
    });
    list.querySelector('[data-vis-save]')?.addEventListener('click', () => _saveSpeakerManage(speakers));
}

async function _saveSpeakerManage(speakers) {
    const m = _speakerManage;
    if (!m || m.saving) return;
    m.saving = true;
    m.error = '';
    _renderSpeakers();
    let ok;
    try {
        const r = await BeatifyAuth.fetch('/beatify/api/speaker-visibility', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(buildOverrides(speakers, m.draft, m.previous)),
        });
        ok = !!(r && r.ok);
    } catch (e) { ok = false; }
    if (!ok) {
        m.saving = false;
        m.error = _t('wizard.step1.saveError', "Couldn't save. Try again.");
        _renderSpeakers();
        return;
    }
    _speakerManage = null;
    _speakerMoreExpanded = false;
    cachedStatus = (await _fetchStatus()) || cachedStatus;
    _renderSpeakers();
    document.querySelector('#wiz-speaker-list [data-wiz-manage]')?.focus();
}

// #2713: the chip list IS the integration's provider registry, generated from
// providers.py. It used to be typed out here as well, so a provider added in
// Python appeared in the wizard only if somebody remembered this file — and a
// chip nobody added is not an error, just an option the host never sees.
// Order, labels and the second lines all come from the registry.

// Lock icon SVG for dimmed provider chips (#772 UX).
const CHIP_LOCK_ICON = `<svg class="chip-lock" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>`;

// Look up the currently selected speaker record (with supports_* flags).
function _selectedPlayer() {
    if (!chosenSpeaker) return null;
    const players = (cachedStatus && cachedStatus.media_players) || [];
    return players.find((p) => p.entity_id === chosenSpeaker) || null;
}

// Pure: does the player record say this provider plays on this speaker?
// No player = treat as supported (user hasn't chosen a speaker yet, don't
// hide real options). Exported for tests.
export function providerSupportedForPlayer(player, providerId) {
    if (!player) return true;
    const key = `supports_${providerId}`;
    return player[key] !== false;
}

function _providerSupported(providerId) {
    return providerSupportedForPlayer(_selectedPlayer(), providerId);
}

// Pure: summarize a player's service capabilities into a badge descriptor.
// Returns { cls, label, title? } or null. Exported for tests.
//
// Layout contract (#1319): the badge must fit ONE line at mobile width and
// stay visually secondary to the speaker name. Only the genuinely constrained
// single-service case ("Spotify only") keeps the orange accent (cls 'partial');
// every multi-service case is muted (cls 'summary') and, for 3+ providers,
// collapsed to "first +N" so a typical MA player (5 of 6 services) no longer
// spells out a wrapping uppercase list. The full list is preserved in `title`
// (rendered as a tooltip) so no information is lost.
//
// labels.onlyTemplate is a format string containing `{provider}`. The word
// order of "only" vs. the provider name differs per language — English
// suffixes ("Spotify only") but German, Spanish, Dutch prefix ("nur Spotify",
// "solo Spotify", "alleen Spotify"). Using a template lets each locale pick.
// labels.moreTemplate ("{provider} +{count}") and labels.most ("All major
// services") are the summary strings.
export function capabilityBadgeForPlayer(player, providers, labels = {}) {
    if (!player) return null;
    const supported = providers.filter((p) => player[`supports_${p.id}`]);
    const n = supported.length;
    if (n === 0) return { cls: 'none', label: labels.none || 'No services' };
    if (n === providers.length) {
        return { cls: 'full', label: labels.all || 'All services' };
    }
    if (n === 1) {
        // The one case that genuinely limits playback — keep the accent.
        const template = labels.onlyTemplate || '{provider} only';
        return { cls: 'partial', label: template.replace('{provider}', supported[0].label) };
    }
    // Everything below is multi-service: muted, single-line, full list in title.
    const fullList = supported.map((p) => p.label).join(', ');
    // "Most" = all but one (only meaningful from 4+ providers, else it overlaps
    // the two-service case). A typical MA player (5 of 6) lands here.
    if (n >= 3 && n === providers.length - 1) {
        return { cls: 'summary', label: labels.most || 'All major services', title: fullList };
    }
    if (n === 2) {
        // Two still fits one line — list both, just de-emphasized.
        return { cls: 'summary', label: fullList, title: fullList };
    }
    // 3+ (but not "most"): first provider + overflow count, full list on tooltip.
    const moreTemplate = labels.moreTemplate || '{provider} +{count}';
    const label = moreTemplate.replace('{provider}', supported[0].label).replace('{count}', String(n - 1));
    return { cls: 'summary', label, title: fullList };
}

function _renderProviders() {
    const list = document.getElementById('wiz-provider-list');
    if (!list) return;
    list.innerHTML = PROVIDERS.map((p) => {
        const active = chosenProvider === p.id;
        const supported = _providerSupported(p.id);
        const classes = ['wiz-provider-chip'];
        if (active && supported) classes.push('active');
        if (!supported) classes.push('disabled');
        const lock = supported ? '' : CHIP_LOCK_ICON;
        // #1583: aria-pressed conveys the single-select state to screen readers
        // (these are native <button>s, so role + Enter/Space activation are native).
        const pressed = active && supported ? 'true' : 'false';
        const aria = supported ? `aria-pressed="${pressed}"` : 'aria-pressed="false" aria-disabled="true"';
        // An optional second line explains a provider whose name alone
        // doesn't say what it plays — Crate Digger draws from the host's own
        // Music Assistant library, which new players can't guess.
        const sub = p.sub
            ? `<span class="wiz-provider-sub">${_t(p.subKey || '', p.sub)}</span>`
            : '';
        const labelHtml = sub
            ? `<span class="wiz-provider-label"><span>${p.label}</span>${sub}</span>`
            : `<span>${p.label}</span>`;
        return `<button type="button" class="${classes.join(' ')}${sub ? ' wiz-provider-chip--stacked' : ''}" data-provider="${p.id}" ${aria}>${labelHtml}${lock}</button>`;
    }).join('');
    list.querySelectorAll('[data-provider]').forEach((btn) => {
        btn.addEventListener('click', () => {
            const id = btn.dataset.provider;
            if (!_providerSupported(id)) {
                // Dimmed chips open the explainer instead of being selected.
                _showProviderExplainer(id);
                return;
            }
            chosenProvider = id;
            _hideProviderExplainer();
            _renderProviders();
            _updateCta();
        });
    });
}

function _showProviderExplainer(providerId) {
    const host = document.getElementById('wiz-provider-explainer');
    if (!host) return;
    const player = _selectedPlayer();
    const platform = player ? _platformLabel(player.platform) : _t('wizard.step2.explainer.yourSpeaker', 'your speaker');
    const provider = (PROVIDERS.find((p) => p.id === providerId) || {}).label || providerId;
    const vars = { provider, platform };
    const ghost = _t('wizard.step2.explainer.ghost', 'Pick a different service');

    let innerHtml;
    if (providerId === 'amazon_music') {
        const title = _t('wizard.step2.explainer.amazonTitle', 'Amazon Music needs an Amazon Echo', vars);
        const body = _t(
            'wizard.step2.explainer.amazonBody',
            'Amazon Music is not available through Music Assistant. To use it, select an Amazon Echo device (via the alexa_media integration) as your speaker.',
            vars,
        );
        const step1 = _t('wizard.step2.explainer.amazonStep1', 'Install the <strong>Alexa Media Player</strong> integration in Home Assistant');
        const step2 = _t('wizard.step2.explainer.amazonStep2', 'Link your Amazon account and Echo device');
        const step3 = _t('wizard.step2.explainer.amazonStep3', 'Come back — your Echo appears as an available speaker');
        const primary = _t('wizard.step2.explainer.amazonPrimary', 'Set up Alexa Media Player →');
        innerHtml = `
            <div class="wiz-explainer-title">
                <span class="icon" aria-hidden="true">⚠️</span>
                <span>${title}</span>
            </div>
            <p class="wiz-explainer-body">${body}</p>
            <ol class="wiz-explainer-steps">
                <li>${step1}</li>
                <li>${step2}</li>
                <li>${step3}</li>
            </ol>
            <div class="wiz-explainer-actions">
                <a class="btn btn-primary" href="https://github.com/alandtse/alexa_media_player" target="_blank" rel="noopener">${primary}</a>
                <button type="button" class="btn btn-ghost" id="wiz-explainer-dismiss">${ghost}</button>
            </div>
        `;
    } else {
        const title = _t('wizard.step2.explainer.title', '{provider} on {platform} needs Music Assistant', vars);
        const body = _t(
            'wizard.step2.explainer.body',
            "{platform} plays Spotify directly from Home Assistant. {provider} and other streaming services need the Music Assistant add-on to route the track — it handles the login and format conversion {platform} can't do on its own.",
            vars,
        );
        const step1 = _t('wizard.step2.explainer.step1', 'Install <strong>Music Assistant</strong> from HACS');
        const step2 = _t('wizard.step2.explainer.step2', 'Add your {provider} account in MA → Providers', vars);
        const step3 = _t('wizard.step2.explainer.step3', 'Come back — your {platform} appears as a Music Assistant speaker', vars);
        const primary = _t('wizard.step2.explainer.primary', 'Set up Music Assistant →');
        const footer = _t('wizard.step2.explainer.footer', 'Prefer Spotify? It works on {platform} directly — no add-on needed.', vars);
        innerHtml = `
            <div class="wiz-explainer-title">
                <span class="icon" aria-hidden="true">⚠️</span>
                <span>${title}</span>
            </div>
            <p class="wiz-explainer-body">${body}</p>
            <ol class="wiz-explainer-steps">
                <li>${step1}</li>
                <li>${step2}</li>
                <li>${step3}</li>
            </ol>
            <div class="wiz-explainer-actions">
                <a class="btn btn-primary" href="https://www.home-assistant.io/integrations/music_assistant/" target="_blank" rel="noopener">${primary}</a>
                <button type="button" class="btn btn-ghost" id="wiz-explainer-dismiss">${ghost}</button>
            </div>
            <div class="wiz-explainer-footer">${footer}</div>
        `;
    }
    host.innerHTML = innerHtml;
    host.hidden = false;
    const dismiss = document.getElementById('wiz-explainer-dismiss');
    if (dismiss) {
        dismiss.addEventListener('click', () => {
            _hideProviderExplainer();
            const firstEnabled = document.querySelector('#wiz-provider-list .wiz-provider-chip:not(.disabled)');
            if (firstEnabled) firstEnabled.focus();
        });
    }
}

function _hideProviderExplainer() {
    const host = document.getElementById('wiz-provider-explainer');
    if (!host) return;
    host.hidden = true;
    host.innerHTML = '';
}

/** Take the hub's selection; a changed one may switch Title only (#4293). */
function _setChosenPlaylists(paths) {
    const changed = paths.length !== chosenPlaylists.size
        || paths.some((p) => !chosenPlaylists.has(p));
    chosenPlaylists.clear();
    for (const p of paths) chosenPlaylists.add(p);
    if (!changed) return;
    const next = titleOnlyAfterSelection(
        { titleOnly: chosenTitleOnly, auto: chosenTitleOnlyAuto },
        Array.from(chosenPlaylists),
        (cachedStatus && cachedStatus.playlists) || [],
    );
    chosenTitleOnly = next.titleOnly;
    chosenTitleOnlyAuto = next.auto;
}

function _renderPlaylists() {
    // v3.3: delegate to PlaylistHub module. The legacy flat wiz-row picker
    // is gone; PlaylistHub handles search, filters, shelves, detail sheet,
    // and the Mine / Community surfaces. We only sync selection state
    // with chosenPlaylists (Set) so the rest of the wizard still reads
    // it as a source of truth.
    const root = document.getElementById('playlist-hub-root');
    if (!root) return;
    if (_hubMounted) {
        plhSetSelection(Array.from(chosenPlaylists));
        return;
    }
    plhMount(root, {
        initialSelected: Array.from(chosenPlaylists),
        // Hand the hub the playlist list we already fetched — saves a round-trip.
        initialPlaylists: (cachedStatus && Array.isArray(cachedStatus.playlists)) ? cachedStatus.playlists : null,
        // rc3: the hub owns both Continue AND Back on step 3 so the whole
        // nav lives in one row at the bottom instead of stacking with the
        // wizard's own chrome.
        showBack: true,
        backLabel: _t('wizard.back', 'Back'),
        // #2987: "STEP 3 · PLAYLIST", like the eyebrow on every other step.
        eyebrow: _t('wizard.step3.eyebrow', 'Step 3 · Playlist'),
        // KISS option B: the three suggestions only offer playlists the
        // service picked in step 2 can play. A getter, because Back to step 2
        // can change it after the hub is mounted.
        getProvider: () => chosenProvider,
        onSelectionChange(paths) {
            _setChosenPlaylists(paths);
            _updateCta();
        },
        onContinue(paths) {
            // Hub owns the Continue button on step 3. Sync selection, then
            // reuse the wizard's normal advance path so persistence + step
            // transitions stay in one place.
            _setChosenPlaylists(paths);
            _advance();
        },
        onBack() {
            // Mirrors the handler on #wiz-back (line ~926).
            if (currentStep > 1) _showFrame(currentStep - 1);
        },
        onRequestClick() {
            // Reuse the existing request modal — it's mounted on admin.html
            // and already wired up via the legacy #wiz-request-playlist path.
            const modal = document.getElementById('request-modal');
            if (modal) {
                modal.classList.remove('hidden');
                const input = document.getElementById('spotify-url-input');
                if (input) input.focus();
            }
        },
    });
    _hubMounted = true;
}

export function refreshPlaylistHub() {
    // Called from admin.js after a new request lands so the Mine tab
    // re-pulls data. Idempotent — safe to call when not mounted.
    if (_hubMounted) plhRefresh();
}

const DIFFICULTIES = [
    { id: 'easy', labelKey: 'wizard.step4.easy', labelFallback: 'Easy' },
    { id: 'normal', labelKey: 'wizard.step4.normal', labelFallback: 'Normal' },
    { id: 'hard', labelKey: 'wizard.step4.hard', labelFallback: 'Hard' },
];

const DURATIONS = [15, 30, 45, 60]; // seconds per round
// #2626: built from REVEAL_AUTO_ADVANCE_OPTIONS (the mirror of const.py) rather
// than hand-listed. A delay the server does not accept can no longer reach a
// chip, which is how a chip could look selected while the game ran with
// auto-advance off.
export const AUTO_ADVANCE_OPTIONS = REVEAL_AUTO_ADVANCE_OPTIONS.map((seconds) => {
    const label = autoAdvanceChipLabel(seconds);
    return label.key
        ? { id: seconds, labelKey: label.key, labelFallback: label.fallback }
        : { id: seconds, label: label.fallback };
});
const LANGUAGES = [
    { id: 'en', label: 'English' },
    { id: 'de', label: 'Deutsch' },
    { id: 'es', label: 'Español' },
    { id: 'fr', label: 'Français' },
    { id: 'nl', label: 'Nederlands' },
    { id: 'it', label: 'Italiano' },
];

/**
 * Build a wizard chip button. Pure helper so the attribute contract is testable
 * (#1228 regression: the `data-<group>` name must stay kebab-case so the
 * `[data-light-mode]` click binding + `dataset.lightMode` read keep matching —
 * a `data-lightMode` typo silently unbinds the Static/Dynamic/WLED chips).
 * @param {string} id - chip value, written into data-<group>
 * @param {string} label - visible text
 * @param {string} group - kebab-case attribute group (e.g. "light-mode")
 * @param {string} activeId - currently-selected id; adds "active" when it matches
 * @returns {string} button HTML
 */
export function buildWizChip(id, label, group, activeId) {
    const active = activeId === id ? ' active' : '';
    return `<button type="button" class="wiz-chip${active}" data-${group}="${id}">${label}</button>`;
}

/**
 * #3367: a chip group rebuilds on every tap, so the tapped chip is found again
 * in the new markup. Tapping the chip that was already on stays quiet.
 */
function _chipPicked(elId, value, wasActive) {
    if (wasActive) return;
    const el = document.getElementById(elId);
    if (!el) return;
    const chip = Array.from(el.querySelectorAll('.wiz-chip.active')).find((c) => c.dataset.value === value);
    if (chip) window.BeatifyUtils?.pickFeedback?.(chip);
}

// KISS (sheet option B): a number of seconds shows as the bare number, as a
// segment in a row whose label already says what it counts; the unit is spoken.
function _secondsAria(seconds, t) {
    return escapeAttr(t('wizard.step4.secondsAria', '{n} seconds', { n: String(seconds) })
        .replace('{n}', String(seconds)));
}

/**
 * The "Time to guess" chips on step 4: 15/30/45/60 seconds and "♪ Song"
 * (#4299). On a preview speaker ("TV screen", "This phone") a round lasts at
 * most 30 s, so 45, 60 and "♪ Song" stay visible but disabled (#4294), and a
 * longer pick shows as the 30 the game will run.
 *
 * @param {number} chosen - selected timer, 0 = "♪ Song"
 * @param {boolean} previewSpeaker - a browser target plays the music
 * @param {Function} t - translate(key, fallback)
 * @returns {string} button HTML
 */
export function timerChipsHtml(chosen, previewSpeaker, t) {
    const active = effectiveRoundTimer(chosen, previewSpeaker);
    const chips = DURATIONS.map((seconds) => ({
        id: seconds,
        label: String(seconds),
        aria: _secondsAria(seconds, t),
    })).concat([{
        id: ROUND_DURATION_SONG,
        label: `♪ ${escapeText(t('admin.timerSong', 'Song'))}`,
        aria: escapeAttr(t('admin.timerSongAria', 'Whole song: the round ends once everyone has answered')),
    }]);
    return chips
        .map((chip) => {
            const off = timerUnavailable(chip.id, previewSpeaker) ? ' disabled aria-disabled="true"' : '';
            const on = chip.id === active;
            return `<button type="button" class="wiz-chip ${on ? 'active' : ''}" data-value="${chip.id}" aria-pressed="${on}" aria-label="${chip.aria}"${off}>${chip.label}</button>`;
        })
        .join('');
}

/**
 * The line under the "Time to guess" chips (#4299, #4294): why 45, 60 and
 * "♪ Song" are greyed out on a preview speaker, or what "♪ Song" does.
 *
 * @param {number} chosen - selected timer, 0 = "♪ Song"
 * @param {boolean} previewSpeaker - a browser target plays the music
 * @param {Function} t - translate(key, fallback)
 * @returns {{text: string, warn: boolean}} text '' when there is nothing to say
 */
export function timerHintText(chosen, previewSpeaker, t) {
    if (previewSpeaker) {
        return {
            text: t('admin.timerPreviewCap', 'TV screen and This phone play 30-second previews, so a round lasts at most 30 s.'),
            warn: true,
        };
    }
    if (isSongTimer(chosen)) {
        return {
            text: t('wizard.step4.timerSongHint', 'The song plays to the end. The round ends once everyone has answered.'),
            warn: false,
        };
    }
    return { text: '', warn: false };
}

function _renderTimer() {
    const preview = isBrowserTargetId(chosenSpeaker);
    // #4294: what a preview speaker cannot run falls back to its 30 s, the
    // same cap the server applies.
    chosenDuration = effectiveRoundTimer(chosenDuration, preview);
    const el = document.getElementById('wiz-timer');
    if (el) {
        el.innerHTML = timerChipsHtml(chosenDuration, preview, _t);
        el.querySelectorAll('.wiz-chip:not([disabled])').forEach((btn) => {
            btn.addEventListener('click', () => {
                const before = chosenDuration;
                chosenDuration = parseInt(btn.dataset.value, 10);
                _renderGameMode();
                _chipPicked('wiz-timer', btn.dataset.value, before === chosenDuration);
            });
        });
    }
    const hint = document.getElementById('wiz-timer-hint');
    if (hint) {
        const { text, warn } = timerHintText(chosenDuration, preview, _t);
        hint.textContent = text;
        hint.classList.toggle('hidden', !text);
        hint.classList.toggle('wiz-difficulty-hint--warn', warn);
    }
}

function _renderChipGroup(elId, items, active, onPick) {
    const el = document.getElementById(elId);
    if (!el) return;
    el.innerHTML = items
        .map((item) => {
            const id = typeof item === 'object' ? item.id : item;
            const label = typeof item === 'object'
                ? (item.labelKey ? _t(item.labelKey, item.labelFallback) : item.label)
                : String(item);
            const aria = typeof item === 'object' ? '' : ` aria-label="${_secondsAria(item, _t)}"`;
            const isActive = id === active;
            return `<button type="button" class="wiz-chip ${isActive ? 'active' : ''}" data-value="${id}" aria-pressed="${isActive}"${aria}>${label}</button>`;
        })
        .join('');
    el.querySelectorAll('.wiz-chip').forEach((btn) => {
        btn.addEventListener('click', () => {
            const raw = btn.dataset.value;
            const wasActive = btn.classList.contains('active');
            // Duration is numeric
            const done = onPick(items[0] && typeof items[0] === 'number' ? parseInt(raw, 10) : raw);
            // The language chip re-renders only after its strings have loaded.
            Promise.resolve(done).then(() => _chipPicked(elId, raw, wasActive));
        });
    });
}

/**
 * The "Song plays for" chips on step 4 (#3152).
 *
 * "All" (the whole round) first, then one chip per SAMPLE_DURATION_OPTIONS
 * entry, in the same markup as the timer chips. A step that is not shorter than the answer
 * time stays visible but is disabled: the host sees that it exists and why it
 * is out of reach, and the server would reject it anyway.
 *
 * @param {number} chosen - selected sample length, 0 = whole round
 * @param {number} roundDuration - selected answer time in seconds
 * @param {Function} t - translate(key, fallback)
 * @returns {string} button HTML
 */
export function sampleChipsHtml(chosen, roundDuration, t) {
    const active = normalizeSampleDuration(chosen, roundDuration);
    // KISS (sheet option B): "All" and bare numbers, as segments in the
    // "Song plays" row; the full wording is what a screen reader hears.
    const chips = [{
        id: 0,
        label: t('wizard.step4.sampleAll', 'All'),
        aria: escapeAttr(t('wizard.step4.sampleWholeRound', 'Whole round')),
        disabled: false,
    }]
        .concat(SAMPLE_DURATION_OPTIONS.map((seconds) => ({
            id: seconds,
            label: String(seconds),
            aria: _secondsAria(seconds, t),
            disabled: !(seconds < roundDuration),
        })));
    return chips
        .map((chip) => {
            const off = chip.disabled ? ' disabled aria-disabled="true"' : '';
            const on = chip.id === active;
            return `<button type="button" class="wiz-chip ${on ? 'active' : ''}" data-value="${chip.id}" aria-pressed="${on}" aria-label="${chip.aria}"${off}>${chip.label}</button>`;
        })
        .join('');
}

/**
 * The line under the "Song plays for" chips (#3152). Empty for "Whole round" —
 * there is nothing to explain when the song simply runs with the timer.
 *
 * @param {number} chosen - selected sample length, 0 = whole round
 * @param {number} roundDuration - selected answer time in seconds
 * @param {Function} t - translate(key, fallback)
 * @returns {string} hint text, or ''
 */
export function sampleHintText(chosen, roundDuration, t) {
    const sample = normalizeSampleDuration(chosen, roundDuration);
    if (!sample) return '';
    return t('wizard.step4.sampleHint', 'Music stops after {song}s. Players keep {round}s to answer.')
        .replace('{song}', String(sample))
        .replace('{round}', String(roundDuration));
}

function _renderSampleDuration() {
    // A shorter answer time can leave the chosen sample no longer shorter than
    // the round. That falls back to "Whole round" here, on every render.
    chosenSampleDuration = normalizeSampleDuration(chosenSampleDuration, chosenDuration);
    const el = document.getElementById('wiz-sample');
    if (el) {
        el.innerHTML = sampleChipsHtml(chosenSampleDuration, chosenDuration, _t);
        el.querySelectorAll('.wiz-chip:not([disabled])').forEach((btn) => {
            btn.addEventListener('click', () => {
                const before = chosenSampleDuration;
                chosenSampleDuration = normalizeSampleDuration(parseInt(btn.dataset.value, 10), chosenDuration);
                _renderGameMode();
                _chipPicked('wiz-sample', btn.dataset.value, before === chosenSampleDuration);
            });
        });
    }
    const hint = document.getElementById('wiz-sample-hint');
    if (hint) {
        const text = sampleHintText(chosenSampleDuration, chosenDuration, _t);
        hint.textContent = text;
        hint.classList.toggle('hidden', !text);
    }
}

// Apply a Step-4 toggle through the pure precedence helper and write the
// result back into the module's chosen* state. Centralizes the mutual-
// exclusion so the four year-round setters and the TA setter share one
// (tested) rule. Crucially, turning TA on does NOT zero the year-round flags
// (see applyGameModeTogglePrecedence) — that would persist false over the
// host's saved bonus choices in beatify_game_settings.
function _setGameModeToggle(key, value) {
    const next = applyGameModeTogglePrecedence(
        {
            artistChallenge: chosenArtistChallenge,
            movieQuiz: chosenMovieQuiz,
            introMode: chosenIntroMode,
            closestWinsMode: chosenClosestWins,
            titleArtistMode: chosenTitleArtistMode,
        },
        key,
        value,
    );
    chosenArtistChallenge = next.artistChallenge;
    chosenMovieQuiz = next.movieQuiz;
    chosenIntroMode = next.introMode;
    chosenClosestWins = next.closestWinsMode;
    chosenTitleArtistMode = next.titleArtistMode;
    chosenTitleArtistRaceMode = raceModeFor(chosenTitleArtistMode, chosenTitleArtistRaceMode);
}

const GAME_MODES = [
    {
        key: 'artist',
        group: 'bonus',
        lineKey: 'wizard.step4.modeLineArtist',
        lineFallback: '+5 for the artist',
        icon: '🎤',
        titleKey: 'admin.artistChallenge',
        titleFallback: 'Artist Challenge',
        hintKey: 'admin.artistChallengeHint',
        hintFallback: 'During each round, players can guess the artist. The first correct guess earns +5 points.',
        get: () => chosenArtistChallenge,
        set: (v) => { _setGameModeToggle('artist', v); },
    },
    {
        key: 'movie',
        group: 'bonus',
        nameKey: 'wizard.step4.modeNameMovie',
        nameFallback: 'Movie Quiz',
        lineKey: 'wizard.step4.modeLineMovie',
        lineFallback: 'soundtracks only',
        icon: '🎬',
        titleKey: 'admin.movieQuiz',
        titleFallback: 'Movie Quiz Bonus',
        hintKey: 'admin.movieQuizHint',
        hintFallback: 'For soundtrack songs, players guess the movie for tiered bonus points. Only triggers on songs with movie metadata.',
        get: () => chosenMovieQuiz,
        set: (v) => { _setGameModeToggle('movie', v); },
    },
    {
        key: 'intro',
        group: 'twists',
        lineKey: 'wizard.step4.modeLineIntro',
        lineFallback: '1 in 5 rounds: intro only',
        icon: '⚡',
        titleKey: 'admin.introMode',
        titleFallback: 'Intro Mode',
        hintKey: 'admin.introModeHint',
        hintFallback: '~20% of rounds play only the song intro. Players must guess the year from just the opening seconds. Requires at least 3 rounds.',
        get: () => chosenIntroMode,
        set: (v) => { _setGameModeToggle('intro', v); },
    },
    {
        key: 'closest',
        group: 'twists',
        lineKey: 'wizard.step4.modeLineClosest',
        lineFallback: 'only the closest scores',
        icon: '🎯',
        titleKey: 'admin.closestWinsMode',
        titleFallback: 'Closest Wins',
        hintKey: 'admin.closestWinsHint',
        hintFallback: 'Only the player with the closest guess scores points each round. All-or-nothing showdown.',
        get: () => chosenClosestWins,
        set: (v) => { _setGameModeToggle('closest', v); },
    },
    // Issue #827 — Sudden Death. Standalone toggle (not part of the
    // year-round/TA precedence group), so it sets chosenSuddenDeath directly.
    // Defaults ON, but is gated to >=3 connected players (see _renderGameModes).
    {
        key: 'suddenDeath',
        group: 'twists',
        lineKey: 'wizard.step4.modeLineSuddenDeath',
        lineFallback: 'lowest drops out · {min}+ players',
        icon: '💀',
        titleKey: 'admin.suddenDeathMode',
        titleFallback: 'Sudden Death',
        hintKey: 'admin.suddenDeathModeHint',
        hintFallback: 'When the timer runs out, the lowest-scoring player is eliminated. Last player standing wins. Requires at least {min} players.',
        get: () => chosenSuddenDeath,
        set: (v) => { chosenSuddenDeath = v; },
    },
    // #2692: the six that were finished and unreachable. Their strings already
    // ship in all six locales (admin.* keys), so the cards need no new copy —
    // only a place to be rendered.
    {
        key: 'rampupOrder',
        group: 'close',
        nameKey: 'wizard.step4.modeNameRampup',
        nameFallback: 'Ramp-up',
        lineKey: 'wizard.step4.modeLineRampup',
        lineFallback: 'hardest song last',
        icon: '📈',
        titleKey: 'admin.rampupOrder',
        titleFallback: 'Ramp-up Ordering',
        hintKey: 'admin.rampupOrderHint',
        hintFallback: 'Easy rounds first, the hardest known song saved for the finale.',
        get: () => chosenRampupOrder,
        set: (v) => { chosenRampupOrder = v; },
    },
    {
        key: 'finaleDouble',
        group: 'close',
        lineKey: 'wizard.step4.modeLineFinaleDouble',
        lineFallback: 'last round counts double',
        icon: '✨',
        titleKey: 'admin.finaleDouble',
        titleFallback: 'Finale ×2',
        hintKey: 'admin.finaleDoubleHint',
        hintFallback: "Double every player's score on the final round.",
        get: () => chosenFinaleDouble,
        set: (v) => { chosenFinaleDouble = v; },
    },
    {
        key: 'finaleTiebreaker',
        group: 'close',
        nameKey: 'wizard.step4.modeNameTiebreaker',
        nameFallback: 'Tiebreaker',
        lineKey: 'wizard.step4.modeLineTiebreaker',
        lineFallback: 'a tie plays one more song',
        icon: '⚔️',
        titleKey: 'admin.finaleTiebreaker',
        titleFallback: 'Finale Tiebreaker',
        hintKey: 'admin.finaleTiebreakerHint',
        hintFallback: 'A tie for first plays one more song instead of sharing the win.',
        get: () => chosenFinaleTiebreaker,
        set: (v) => { chosenFinaleTiebreaker = v; },
    },
    {
        key: 'comebackToken',
        group: 'close',
        lineKey: 'wizard.step4.modeLineComeback',
        lineFallback: 'steal for the trailing third',
        icon: '🎁',
        titleKey: 'admin.comebackToken',
        titleFallback: 'Comeback Token',
        hintKey: 'admin.comebackTokenHint',
        hintFallback: 'After halftime the trailing third is handed a steal.',
        get: () => chosenComebackToken,
        set: (v) => { chosenComebackToken = v; },
    },
    {
        key: 'betScaling',
        group: 'mess',
        nameKey: 'wizard.step4.modeNameBetScaling',
        nameFallback: 'Bet Scaling',
        lineKey: 'wizard.step4.modeLineBetScaling',
        lineFallback: 'bets pay more on Hard',
        icon: '🎲',
        titleKey: 'admin.difficultyBetScaling',
        titleFallback: 'Difficulty Bet Scaling',
        hintKey: 'admin.difficultyBetScalingHint',
        hintFallback: "Scale a won bet's payout with difficulty.",
        get: () => chosenBetScaling,
        set: (v) => { chosenBetScaling = v; },
    },
    {
        key: 'sabotage',
        group: 'mess',
        lineKey: 'wizard.step4.modeLineSabotage',
        lineFallback: 'one token per player',
        icon: '💣',
        titleKey: 'admin.sabotage',
        titleFallback: 'Sabotage',
        hintKey: 'admin.sabotageHint',
        hintFallback: 'Every player gets one sabotage token per game.',
        get: () => chosenSabotage,
        set: (v) => { chosenSabotage = v; },
        // #3887: a three-way choice (Off / 1 per game / Refill every 7 songs)
        // instead of a switch. `get`/`set` stay the on/off half, so the play
        // styles and detectPlayStyle keep working through them.
        choices: 'sabotage',
    },
];

/**
 * #3887: the Sabotage choice is one pick over two flags, same mapping as the
 * hidden admin chips (#3881). Refill only counts while sabotage is on; "Off"
 * keeps the stored refill choice but shows "Off".
 *
 * @param {boolean} enabled
 * @param {boolean} refill
 * @returns {'off'|'once'|'refill'}
 */
export function sabotageModeFromFlags(enabled, refill) {
    if (!enabled) return 'off';
    return refill ? 'refill' : 'once';
}

/**
 * @param {string} mode - 'off' | 'once' | 'refill'
 * @returns {{enabled: boolean, refill: boolean|null}} refill null = leave as is
 */
export function sabotageFlagsFromMode(mode) {
    if (mode === 'refill') return { enabled: true, refill: true };
    if (mode === 'once') return { enabled: true, refill: false };
    return { enabled: false, refill: null };
}

const SABOTAGE_CHOICES = [
    { id: 'off', labelKey: 'admin.sabotageModeOff', labelFallback: 'Off' },
    { id: 'once', labelKey: 'admin.sabotageModeOnce', labelFallback: '1 per game' },
    { id: 'refill', labelKey: 'admin.sabotageModeRefill', labelFallback: 'Refill every 7 songs' },
];

function _sabotageChoicesHtml(name) {
    const current = sabotageModeFromFlags(chosenSabotage, chosenSabotageRefill);
    const chips = SABOTAGE_CHOICES.map((c) => {
        const on = c.id === current;
        return `<button type="button" class="wiz-chip${on ? ' active' : ''}" data-sabotage-mode="${c.id}" aria-pressed="${on}">${_t(c.labelKey, c.labelFallback)}</button>`;
    }).join('');
    return `<div class="wiz-segs wiz-segs--block" role="group" aria-label="${escapeAttr(name)}">${chips}</div>`;
}

// #2692: the play styles.
//
// The six modes did not go missing because they were hard to reach — they went
// missing because a host with eight guests watching makes ONE decision, not
// six. A style is that one decision; the eleven switches stay reachable one tap
// below it for anyone who wants a different combination.
//
// `modes` lists every key the style turns ON. Everything not named is turned
// OFF, so picking a style is a complete statement rather than an addition to
// whatever was set before — otherwise switching from Chaos to Classic would
// silently leave Sabotage running.
//
// Sabotage appears in exactly one style, and that style is never the default:
// it is the only mode that actively takes something away from a guest, and an
// angry guest the host cannot explain is worse than an unused feature.
export const PLAY_STYLES = [
    {
        key: 'classic',
        glyph: '🎵',
        accent: 'cyan',
        nameKey: 'wizard.step4.styleClassic',
        nameFallback: 'Classic',
        lineKey: 'wizard.step4.styleClassicLine',
        lineFallback: 'Guess the year, plus the artist bonus. For rounds where people talk.',
        // #3718: the core mode decides what is guessed, so Classic reads
        // differently when Title & Artist (or Race) is the core mode.
        lineKeyTitleArtist: 'wizard.step4.styleClassicLineTitleArtist',
        lineFallbackTitleArtist: 'Name the song and the artist, nothing else. For rounds where people talk.',
        modes: ['artist'],
    },
    {
        key: 'dramatic',
        glyph: '🏆',
        accent: 'pink',
        nameKey: 'wizard.step4.styleDramatic',
        nameFallback: 'Dramatic',
        lineKey: 'wizard.step4.styleDramaticLine',
        lineFallback: 'It builds, and the last round decides it.',
        modes: ['artist', 'rampupOrder', 'finaleDouble', 'finaleTiebreaker', 'comebackToken'],
    },
    {
        key: 'chaos',
        glyph: '💣',
        accent: 'orange',
        nameKey: 'wizard.step4.styleChaos',
        nameFallback: 'Chaos',
        lineKey: 'wizard.step4.styleChaosLine',
        lineFallback: 'They get to mess with each other. Not for the in-laws.',
        modes: [
            'artist', 'rampupOrder', 'finaleDouble', 'finaleTiebreaker',
            'comebackToken', 'sabotage', 'betScaling', 'intro',
        ],
    },
];

/**
 * Apply a play style: every mode it names ON, every other mode OFF.
 *
 * Pure over the GAME_MODES setters so it can be unit-tested through them, and
 * exported for exactly that reason. The "everything else OFF" half is the part
 * worth testing — a style that only adds would leave Sabotage running after a
 * host switched from Chaos back to Classic, which is precisely the kind of
 * silent state #2692 is about.
 *
 * `suddenDeath` is deliberately left alone: it defaults ON, is gated on the
 * player count, and is not a flavour of the evening but a rule about it.
 *
 * The core game mode (Year vs Title & Artist, and the Race variant under it)
 * is left alone too (#3557). A play style flavours the bonus layer; it is not
 * a core-mode choice. The Classic style names 'artist', and `m.set` for it goes
 * through `_setGameModeToggle`, whose precedence turns Title & Artist OFF when
 * a year bonus goes ON. Without the snapshot/restore below, tapping a play
 * style in Title & Artist or Race mode silently dropped the host back to
 * guessing years. Year bonuses stay suppressed under Title & Artist at
 * payload-build time, so restoring the core mode loses nothing.
 */
export function applyPlayStyle(styleKey) {
    const style = PLAY_STYLES.find((s) => s.key === styleKey);
    if (!style) return false;
    const coreTitleArtist = chosenTitleArtistMode;
    const coreRace = chosenTitleArtistRaceMode;
    GAME_MODES.forEach((m) => {
        if (m.key === 'suddenDeath') return;
        m.set(style.modes.indexOf(m.key) !== -1);
    });
    chosenTitleArtistMode = coreTitleArtist;
    chosenTitleArtistRaceMode = raceModeFor(coreTitleArtist, coreRace);
    chosenPlayStyle = style.key;
    return true;
}

/**
 * Which style the current switch positions correspond to, or null.
 *
 * Recomputed rather than trusted from `chosenPlayStyle`, because the host can
 * flip a single switch after picking a style — and then the style label is a
 * lie. Returning null is what makes the UI drop back to "Custom" honestly.
 */
export function detectPlayStyle() {
    const onKeys = GAME_MODES
        .filter((m) => m.key !== 'suddenDeath' && m.get())
        .map((m) => m.key)
        .sort();
    const match = PLAY_STYLES.find((s) => {
        const want = s.modes.slice().sort();
        return want.length === onKeys.length
            && want.every((k, i) => k === onKeys[i]);
    });
    return match ? match.key : null;
}

// Issue #827 — Sudden Death needs SUDDEN_DEATH_MIN_PLAYERS connected players to
// be playable; the floor itself lives in const.py (#2699).
// The wizard already fetches /beatify/api/status into cachedStatus; an active
// game's connected players live under active_game.players (built by
// build_status_response → game_state.get_state()). No game / no players ⇒ 0.
function _connectedPlayerCount() {
    const game = cachedStatus && cachedStatus.active_game;
    const players = game && Array.isArray(game.players) ? game.players : [];
    // Count only genuinely connected players — the backend keeps disconnected
    // players in the list with connected:false, and the ≥3 floor is about who
    // can actually play (mirrors the server-side connected check in #827).
    return players.filter(function (p) { return p && p.connected !== false; }).length;
}

// Core game mode — exactly one selected. Backed by the chosenTitleArtistMode
// boolean (Jahr = false, Titel & Interpret = true). Clicking routes through the
// tested precedence helper so T&I auto-clears the incompatible year-modifiers.
const CORE_MODES = [
    {
        key: 'year',
        icon: '📅',
        accent: 'pink',
        titleKey: 'wizard.step4.modeYear',
        titleFallback: 'Year mode',
        shortKey: 'wizard.step4.modeYearShort',
        shortFallback: 'Year',
        hintKey: 'wizard.step4.modeYearHint',
        hintFallback: "Guess each song's release year.",
        selected: () => !chosenTitleArtistMode,
        pick: () => { _setGameModeToggle('titleArtist', false); },
    },
    {
        key: 'titleArtist',
        icon: '✍️',
        accent: 'cyan',
        titleKey: 'wizard.step4.modeTitleArtist',
        titleFallback: 'Title & Artist',
        shortKey: 'wizard.step4.modeTitleArtist',
        shortFallback: 'Title & Artist',
        hintKey: 'wizard.step4.modeTitleArtistHint',
        hintFallback: 'Type the song title + artist.',
        selected: () => chosenTitleArtistMode,
        pick: () => { _setGameModeToggle('titleArtist', true); },
    },
];

function _renderCoreMode() {
    const el = document.getElementById('wiz-coremode');
    if (!el) return;
    // KISS (option B): the same icon-over-label card as the play styles and
    // "How long?". The one-line explanation stays reachable as the tooltip and
    // the accessible description.
    el.innerHTML = CORE_MODES.map((m) => {
        const sel = m.selected();
        const hint = escapeAttr(_t(m.hintKey, m.hintFallback));
        return `<div class="wiz-pick wiz-coremode-card wiz-coremode-card--${m.accent} ${sel ? 'sel selected' : ''}" data-accent="${m.accent}" data-coremode="${m.key}" role="button" tabindex="0" aria-pressed="${sel}" title="${hint}" aria-description="${hint}">
            <span class="wiz-pick-icon" aria-hidden="true">${m.icon}</span>
            <span class="wiz-pick-label">${_t(m.shortKey, m.shortFallback)}</span>
        </div>`;
    }).join('');
    el.querySelectorAll('[data-coremode]').forEach((card) => {
        card.addEventListener('click', () => {
            const m = CORE_MODES.find((x) => x.key === card.dataset.coremode);
            if (!m) return;
            m.pick();
            // A mode change cascades into the difficulty + bonus sections.
            _renderCoreMode();
            _renderRaceToggle();
            _renderDifficulty();
            _renderGameModes();
            // #2692: Title & Artist hides two cards, which changes both the
            // switch count and whether the current combination is still a style.
            _renderPlayStyles();
        });
    });
}

/** #4325: one segmented row of the "What do players enter?" field. */
function _enterSegmentsHtml(field, choices) {
    const chips = choices.map((c) =>
        `<button type="button" class="wiz-chip${c.on ? ' active' : ''}" data-ta-${field}="${c.value}" aria-pressed="${c.on}"${c.disabled ? ' disabled' : ''}>${c.label}</button>`,
    ).join('');
    return `<div class="wiz-segs wiz-segs--block" role="group" aria-label="${escapeAttr(_t('admin.playersEnter', 'What do players enter?'))}">${chips}</div>`;
}

function _playersEnterHtml() {
    const race = chosenTitleArtistRaceMode;
    const what = _enterSegmentsHtml('only', [
        { value: 'both', on: !chosenTitleOnly, label: _t('admin.enterBoth', 'Title + Artist') },
        { value: 'title', on: chosenTitleOnly, label: _t('admin.enterTitleOnly', 'Title only') },
    ]);
    const how = _enterSegmentsHtml('input', [
        { value: 'type', on: !chosenTitleChoice, label: _t('admin.enterType', 'Type') },
        { value: 'choose', on: chosenTitleChoice, label: _t('admin.enterChoose', 'Choose'), disabled: race },
    ]);
    const auto = chosenTitleOnly && chosenTitleOnlyAuto
        ? `<div class="wiz-difficulty-hint">${_t('admin.titleOnlyAutoHint', 'All songs are by one artist, so only the title is asked.')}</div>`
        : '';
    const blocked = race
        ? `<div class="wiz-difficulty-hint">${_t('admin.chooseBlockedByRace', 'Choose does not work with Live race.')}</div>`
        : '';
    return `<div class="wiz-enter-field">
            <span class="wiz-field-label">${_t('admin.playersEnter', 'What do players enter?')}</span>
            ${what}${auto}${how}${blocked}
        </div>`;
}

/**
 * #3557: the Title & Artist options under the two core-mode cards: what players
 * enter (#4293, #4325) and the Race switch. They live in their own full-width
 * container instead of the cards' two-column grid, so at phone width they are
 * not squeezed into one column.
 */
function _renderRaceToggle() {
    const el = document.getElementById('wiz-coremode-race');
    if (!el) return;
    if (!chosenTitleArtistMode) {
        el.classList.add('hidden');
        el.innerHTML = '';
        return;
    }
    el.classList.remove('hidden');
    const on = chosenTitleArtistRaceMode;
    const blocked = chosenTitleChoice;
    const hint = chosenTitleOnly
        ? _t('admin.titleOnlyRaceHint', 'Unlimited guesses, shown live to everyone. The first to name the title wins 10 points.')
        : _t('admin.titleArtistRaceModeHint', 'Unlimited guesses, shown live to everyone. The first to name the title or the artist wins those 10 points.');
    el.innerHTML = `${_playersEnterHtml()}<div class="wiz-mode-card wiz-race-card ${on ? 'on' : ''}${blocked ? ' disabled' : ''}" data-race-toggle role="switch" tabindex="0" aria-checked="${on}" aria-disabled="${blocked}">
            <div class="wiz-mode-icon" aria-hidden="true">⚡</div>
            <div class="wiz-mode-body">
                <div class="wiz-mode-title">${_t('admin.titleArtistRaceMode', 'Live race (buzzer)')}</div>
                ${modeHintHtml(blocked, _t('admin.raceBlockedByChoose', 'Live race does not work with Choose.'), hint)}
            </div>
            <div class="wiz-lvl-toggle"></div>
        </div>`;
    const rerender = (selector) => {
        _renderRaceToggle();
        _renderDifficulty();
        const again = el.querySelector(selector);
        if (again) again.focus();
    };
    el.querySelectorAll('[data-ta-only]').forEach((btn) => {
        btn.addEventListener('click', () => {
            chosenTitleOnly = btn.dataset.taOnly === 'title';
            chosenTitleOnlyAuto = false;  // the host's own pick now
            rerender(`[data-ta-only="${btn.dataset.taOnly}"]`);
        });
    });
    el.querySelectorAll('[data-ta-input]').forEach((btn) => {
        btn.addEventListener('click', () => {
            chosenTitleChoice = btn.dataset.taInput === 'choose';
            rerender(`[data-ta-input="${btn.dataset.taInput}"]`);
        });
    });
    const card = el.querySelector('[data-race-toggle]');
    if (!card) return;
    const flip = () => {
        if (chosenTitleChoice) return;
        chosenTitleArtistRaceMode = !chosenTitleArtistRaceMode;
        rerender('[data-race-toggle]');
    };
    card.addEventListener('click', flip);
    card.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); flip(); }
    });
}

/**
 * #2692: render the three play styles.
 *
 * KISS (option B): one segmented row, and under it the line of the selected
 * style only. Listing all three explanations at once turns the one decision
 * back into a comparison table, and a comparison table is what the host has no
 * time for. With a hand-picked combination no segment is on and the line says
 * so ("Custom").
 */
function _renderPlayStyles() {
    const el = document.getElementById('wiz-play-styles');
    if (!el) return;

    // Recomputed from the switches, never trusted from the last click — a
    // single manual toggle must drop the label back to "Custom".
    const active = detectPlayStyle();

    el.innerHTML = PLAY_STYLES.map((style) => {
        const on = style.key === active;
        return `<button type="button" class="wiz-pick wiz-style-seg ${on ? 'sel' : ''}" data-style="${style.key}"
                     data-accent="${style.accent}" aria-pressed="${on}">
            <span class="wiz-pick-icon" aria-hidden="true">${style.glyph}</span>
            <span class="wiz-pick-label">${_t(style.nameKey, style.nameFallback)}</span>
        </button>`;
    }).join('');

    const lineEl = document.getElementById('wiz-play-style-line');
    if (lineEl) {
        const style = PLAY_STYLES.find((s) => s.key === active);
        let line;
        if (!style) {
            line = _t('wizard.step4.styleCustomLine', 'Custom: your own mix of switches. See Change.');
        } else {
            line = chosenTitleArtistMode && style.lineKeyTitleArtist
                ? _t(style.lineKeyTitleArtist, style.lineFallbackTitleArtist)
                : _t(style.lineKey, style.lineFallback);
        }
        lineEl.textContent = line;
    }

    el.querySelectorAll('[data-style]').forEach((btn) => {
        btn.addEventListener('click', () => {
            const wasOn = btn.classList.contains('sel');
            applyPlayStyle(btn.dataset.style);
            _renderPlayStyles();
            _renderGameModes();
            if (!wasOn) {
                const again = el.querySelector(`[data-style="${btn.dataset.style}"]`);
                if (again) window.BeatifyUtils?.pickFeedback?.(again);
            }
        });
    });
}

// KISS (sheet option B): the eleven switches in four themes. A theme with no
// visible switch (Title & Artist hides two) is left out.
export const MODE_GROUPS = [
    { key: 'bonus', labelKey: 'wizard.step4.themeBonus', labelFallback: 'Bonus questions' },
    { key: 'twists', labelKey: 'wizard.step4.themeTwists', labelFallback: 'Round twists' },
    { key: 'close', labelKey: 'wizard.step4.themeClose', labelFallback: 'Keep it close' },
    { key: 'mess', labelKey: 'wizard.step4.themeMess', labelFallback: 'Mess with friends' },
];

/**
 * Which switches sit under which theme, in display order. Pure so the grouping
 * can be tested: every mode in exactly one theme, none lost.
 *
 * @param {Array<{key: string, group: string}>} modes - GAME_MODES or a subset
 * @returns {Array<{group: Object, modes: Array}>} non-empty themes only
 */
export function groupModes(modes) {
    return MODE_GROUPS
        .map((group) => ({ group, modes: modes.filter((m) => m.group === group.key) }))
        .filter((g) => g.modes.length > 0);
}

function _modeRowHtml(m, suddenDeathDisabled) {
    const on = m.get();
    // Issue #827 — Sudden Death below the player floor: dimmed, its switch
    // disabled, and (#1799) the short line swapped for the requirement itself,
    // because a tooltip never shows on touch.
    const disabled = m.key === 'suddenDeath' && suddenDeathDisabled;
    // #2699: the floor is `{min}`-interpolated, so the number on screen can
    // only ever be the one const.py holds.
    const minParams = { min: SUDDEN_DEATH_MIN_PLAYERS };
    const titleAttr = disabled
        ? ` title="${escapeAttr(_t('admin.suddenDeathDisabledTooltip', 'Sudden Death needs at least {min} players.', minParams))}"`
        : '';
    const name = m.nameKey ? _t(m.nameKey, m.nameFallback) : _t(m.titleKey, m.titleFallback);
    // #4284: the artist row carries the penalty sub-switch while it is on.
    const penalty = m.key === 'artist' && on;
    const lineKey = penalty && chosenArtistPenalty ? 'wizard.step4.modeLineArtistPenalty' : m.lineKey;
    const lineFallback = penalty && chosenArtistPenalty ? '+5 for the artist, −2 if wrong' : m.lineFallback;
    const line = modeHintHtml(
        disabled,
        _t('admin.suddenDeathDisabledGate', 'Needs at least {min} players', minParams),
        _t(lineKey, lineFallback, minParams),
    )
        // Phrasing content: the line sits inside the name button.
        .replace('<div class="wiz-mode-hint', '<span class="wiz-mode-line')
        .replace(/<\/div>$/, '</span>');
    const open = expandedModeHints.has(m.key);
    const descId = `wiz-mode-desc-${m.key}`;
    // #3887: a row with a choice has chips under its name and no switch.
    const choices = m.choices === 'sabotage';
    const tail = choices
        ? ''
        : `<button type="button" class="wiz-mode-switch" role="switch" aria-checked="${on}" aria-label="${escapeAttr(name)}"${disabled ? ' disabled' : ''}><span class="wiz-lvl-toggle"></span></button>`;
    return `<div class="wiz-mode-card wiz-mode-row ${on ? 'on' : ''}${choices ? ' wiz-mode-row--choice' : ''}${disabled ? ' disabled' : ''}" data-mode="${m.key}" aria-disabled="${disabled}"${titleAttr}>
            <div class="wiz-mode-icon" aria-hidden="true">${m.icon}</div>
            <div class="wiz-mode-body">
                <button type="button" class="wiz-mode-name" aria-expanded="${open}" aria-controls="${descId}">
                    <span class="wiz-mode-title">${name}</span>
                    ${line}
                </button>
                <div class="wiz-mode-hint" id="${descId}"${open ? '' : ' hidden'}>${_t(m.hintKey, m.hintFallback, minParams)}</div>
                ${choices ? _sabotageChoicesHtml(name) : ''}
            </div>
            ${tail}
            ${penalty ? artistPenaltyRowHtml(chosenArtistPenalty, _t) : ''}
        </div>`;
}

/**
 * #4284: the sub-switch under the Artist Challenge row. Pure, for the tests.
 *
 * @param {boolean} on
 * @param {Function} t - translate(key, fallback)
 * @returns {string}
 */
export function artistPenaltyRowHtml(on, t) {
    const name = t('admin.artistPenalty', 'Minus points for wrong guesses');
    return `<div class="wiz-mode-sub">
                    <div class="wiz-mode-sub-row">
                        <span class="wiz-mode-sub-name">${name}</span>
                        <button type="button" class="wiz-mode-switch wiz-mode-switch--sub${on ? ' on' : ''}" data-artist-penalty role="switch" aria-checked="${on}" aria-label="${escapeAttr(name)}"><span class="wiz-lvl-toggle"></span></button>
                    </div>
                    <span class="wiz-mode-line">${t('admin.artistPenaltyHint', 'A wrong artist guess costs 2 points, so guessing blind no longer pays. Scores never drop below 0.')}</span>
                </div>`;
}

function _renderGameModes() {
    const el = document.getElementById('wiz-modes');
    if (!el) return;
    // Issue #827 — Sudden Death is only playable at or above the const.py floor.
    // When below that, force the choice off so an undersized game never starts in
    // Sudden Death.
    const suddenDeathDisabled = _connectedPlayerCount() < SUDDEN_DEATH_MIN_PLAYERS;
    if (suddenDeathDisabled) chosenSuddenDeath = false;
    // #1180: hide modes incompatible with Title & Artist mode (artist
    // challenge + closest wins). Movie quiz and intro stay (compatible).
    const visible = GAME_MODES.filter((m) => !(
        chosenTitleArtistMode && (m.key === 'artist' || m.key === 'closest')
    ));
    el.innerHTML = groupModes(visible).map(({ group, modes }) => `<div class="wiz-mode-group" data-mode-group="${group.key}">
            <div class="wiz-mode-group-label">${_t(group.labelKey, group.labelFallback)}</div>
            ${modes.map((m) => _modeRowHtml(m, suddenDeathDisabled)).join('')}
        </div>`).join('');
    el.querySelectorAll('[data-mode]').forEach((card) => {
        const key = card.dataset.mode;
        // Tapping the name opens the long description; anywhere else on the
        // row flips the switch.
        card.querySelector('.wiz-mode-name')?.addEventListener('click', (e) => {
            e.stopPropagation();
            if (expandedModeHints.has(key)) expandedModeHints.delete(key);
            else expandedModeHints.add(key);
            _renderGameModes();
            el.querySelector(`[data-mode="${key}"] .wiz-mode-name`)?.focus();
        });
        // #4284: the penalty switch is its own control, not the row's.
        card.querySelector('.wiz-mode-sub')?.addEventListener('click', (e) => {
            e.stopPropagation();
            if (!e.target.closest('[data-artist-penalty]')) return;
            chosenArtistPenalty = !chosenArtistPenalty;
            _renderGameModes();
            el.querySelector('[data-artist-penalty]')?.focus();
        });
        // #3887: the Sabotage chips pick one of three; they never flip a switch.
        card.querySelectorAll('[data-sabotage-mode]').forEach((chip) => {
            chip.addEventListener('click', (e) => {
                e.stopPropagation();
                const wasActive = chip.classList.contains('active');
                const next = sabotageFlagsFromMode(chip.dataset.sabotageMode);
                chosenSabotage = next.enabled;
                if (next.refill !== null) chosenSabotageRefill = next.refill;
                _renderGameModes();
                _renderPlayStyles();
                const again = el.querySelector(`[data-sabotage-mode="${chip.dataset.sabotageMode}"]`);
                if (again) {
                    if (!wasActive) window.BeatifyUtils?.pickFeedback?.(again);
                    again.focus();
                }
            });
        });
        card.addEventListener('click', (e) => {
            const mode = GAME_MODES.find((m) => m.key === key);
            if (!mode) return;
            if (mode.choices) return;
            // Issue #827 — the disabled Sudden Death switch must not be flippable on.
            if (mode.key === 'suddenDeath' && suddenDeathDisabled) return;
            const fromSwitch = !!(e.target && e.target.closest && e.target.closest('.wiz-mode-switch'));
            mode.set(!mode.get());
            _renderGameModes();
            // #2692: a hand-flipped switch can invalidate the style label.
            _renderPlayStyles();
            if (fromSwitch) el.querySelector(`[data-mode="${key}"] .wiz-mode-switch`)?.focus();
        });
    });
}

// KISS (sheet option B): the icon for each difficulty card.
const DIFFICULTY_ICONS = { easy: '🌱', normal: '🎯', hard: '🔥' };

/**
 * The short scoring line under a difficulty card: the widest band that still
 * scores, from DIFFICULTY_SCORING (so "±5 yrs" for Normal). Hard has no near
 * band, so its close band is the widest.
 *
 * @param {string} level - 'easy' | 'normal' | 'hard'
 * @param {Function} t - translate(key, fallback, params)
 * @returns {string}
 */
export function difficultyShortLine(level, t) {
    const scoring = DIFFICULTY_SCORING[level] || DIFFICULTY_SCORING.normal;
    const range = scoring.near_range > 0 && scoring.near_points > 0
        ? scoring.near_range
        : scoring.close_range;
    return t('wizard.step4.difficultyShort', '±{n} yrs', { n: String(range) })
        .replace('{n}', String(range));
}

// Same card as step 4 (.wiz-pick), cyan when selected. The full scoring
// sentence stays in #wiz-difficulty-hint, read out as the group's description.
function _renderDifficultyCards() {
    const el = document.getElementById('wiz-difficulty');
    if (!el) return;
    el.innerHTML = DIFFICULTIES.map((d) => {
        const on = d.id === chosenDifficulty;
        const full = escapeAttr(difficultyHint(d.id, _t));
        return `<button type="button" class="wiz-pick wiz-diff-card ${on ? 'sel active' : ''}" data-value="${d.id}" aria-pressed="${on}" title="${full}">
            <span class="wiz-pick-icon" aria-hidden="true">${DIFFICULTY_ICONS[d.id]}</span>
            <span class="wiz-pick-label">${_t(d.labelKey, d.labelFallback)}</span>
            <span class="wiz-pick-sub">${escapeText(difficultyShortLine(d.id, _t))}</span>
        </button>`;
    }).join('');
    el.querySelectorAll('[data-value]').forEach((btn) => {
        btn.addEventListener('click', () => {
            const val = btn.dataset.value;
            const wasOn = val === chosenDifficulty;
            chosenDifficulty = val;
            _renderDifficulty();
            if (!wasOn) {
                const again = el.querySelector(`[data-value="${val}"]`);
                if (again) window.BeatifyUtils?.pickFeedback?.(again);
            }
        });
    });
}

function _renderDifficultyHint() {
    const el = document.getElementById('wiz-difficulty-hint');
    if (!el) return;
    // #2625: composed from DIFFICULTY_SCORING, not restated. The locale strings
    // hold the sentence; every number in it comes from const.py.
    el.textContent = difficultyHint(chosenDifficulty, _t);
}

const SCORING_FALLBACKS = {
    'wizard.step4.taScoring': 'Title 10 · Artist 5 · Partial 5/3',
    'wizard.step4.taRaceScoring': 'Title 10 · Artist 10 · first correct guess wins',
    'wizard.step4.taChoiceScoring': 'Title 10 · Artist 5',
    'wizard.step4.titleOnlyScoring': 'Title 10 · Partial 5',
    'wizard.step4.titleOnlyTileScoring': 'Title 10',
};

// Difficulty area depends on the core mode. Jahr: year-distance chips + hint.
// Title & Artist: chips hidden, a fixed scoring summary shown instead.
function _renderDifficulty() {
    const display = difficultyDisplayFor(
        chosenTitleArtistMode, chosenTitleArtistRaceMode, chosenTitleOnly, chosenTitleChoice);
    const group = document.getElementById('wiz-difficulty');
    const hintEl = document.getElementById('wiz-difficulty-hint');
    const summaryEl = document.getElementById('wiz-difficulty-summary');
    if (group) group.classList.toggle('hidden', !display.showChips);
    if (hintEl) hintEl.classList.toggle('hidden', !display.showChips);
    if (summaryEl) {
        summaryEl.classList.toggle('hidden', display.showChips);
        if (display.summaryKey) {
            summaryEl.textContent = _t(display.summaryKey, SCORING_FALLBACKS[display.summaryKey]);
        }
    }
    if (display.showChips) {
        _renderDifficultyCards();
        _renderDifficultyHint();
    }
    _renderMoreSummary();  // KISS option B: difficulty is on the summary line
}

// KISS (sheet option B): the 10/20/All presets live in "How long?" on step 4,
// so the sheet keeps only a stepper for a number of your own.
const ROUND_STEP = 5;

/**
 * One tap on the "Custom rounds" stepper.
 *
 * Steps to the next multiple of ROUND_STEP, never under MIN_ROUNDS, and
 * through clampRoundCount, so a cap at or above the pool comes back as 0
 * ("all songs"), the same value the "All" card on step 4 sets. From "all
 * songs", minus starts at the pool (or at the largest preset when the pool is
 * unknown) and plus has nowhere to go.
 *
 * @param {number} current - chosen cap, 0 = all songs
 * @param {number} direction - -1 or +1
 * @param {number} pool - playable songs (0 = unknown)
 * @returns {number} the new cap, 0 = all songs
 */
export function stepRoundCount(current, direction, pool) {
    if (direction > 0) {
        if (!current) return 0;
        return clampRoundCount(Math.floor(current / ROUND_STEP) * ROUND_STEP + ROUND_STEP, pool);
    }
    const from = current > 0 ? current : (pool > 0 ? pool : ROUND_STEP * 7);
    const next = Math.max(MIN_ROUNDS, Math.ceil(from / ROUND_STEP) * ROUND_STEP - ROUND_STEP);
    return clampRoundCount(next, pool);
}

function _renderRounds() {
    const el = document.getElementById('wiz-rounds');
    if (!el) return;
    const pool = availableSongs(_chosenPlaylistPaths(), (cachedStatus && cachedStatus.playlists) || []);

    el.querySelectorAll('[data-rounds-step]').forEach((btn) => {
        const dir = parseInt(btn.dataset.roundsStep, 10);
        // Plus is spent on "all songs"; minus at the floor.
        const stuck = dir > 0
            ? chosenMaxRounds === 0
            : (chosenMaxRounds > 0 && chosenMaxRounds <= MIN_ROUNDS)
                || (chosenMaxRounds === 0 && pool > 0 && pool <= MIN_ROUNDS);
        btn.disabled = stuck;
        if (btn.dataset.wired) return;
        btn.dataset.wired = '1';
        btn.addEventListener('click', () => {
            const p = availableSongs(_chosenPlaylistPaths(), (cachedStatus && cachedStatus.playlists) || []);
            chosenMaxRounds = stepRoundCount(chosenMaxRounds, dir, p);
            _renderGameMode();
        });
    });

    const field = document.getElementById('wiz-rounds-custom');
    if (field) {
        const input = field.querySelector('input');
        if (input) {
            input.min = String(MIN_ROUNDS);
            if (pool > 0) input.max = String(pool);
            // "All songs" shows as the word, so the field never claims a cap.
            input.placeholder = _t('wizard.step4.roundsAll', 'All');
            if (document.activeElement !== input) {
                input.value = chosenMaxRounds > 0 ? String(chosenMaxRounds) : '';
            }
            if (!input.dataset.wired) {
                input.dataset.wired = '1';
                // Clamp on blur, not on every keystroke: clamping while typing
                // turns a half-entered "2" (heading for 25) into 10 and eats
                // the next digit.
                input.addEventListener('change', () => {
                    const p = availableSongs(_chosenPlaylistPaths(), (cachedStatus && cachedStatus.playlists) || []);
                    chosenMaxRounds = clampRoundCount(input.value, p);
                    _renderGameMode();
                });
            }
        }
    }

    const hint = document.getElementById('wiz-rounds-hint');
    if (hint) {
        const effective = chosenMaxRounds > 0 ? chosenMaxRounds : pool;
        const minutes = estimateGameMinutes(effective, chosenDuration);
        hint.textContent = minutes > 0
            ? _t('wizard.step4.howLongMinutes', '~{min} min', { min: String(minutes) })
            : '';
    }
}

// Icons for the "How long?" cards: a quick game, a longer one, the whole pool.
const HOW_LONG_ICONS = { 10: '⏱️', 20: '⏳', 0: '🎶' };

/**
 * KISS (option B): the "How long?" cards on step 4 — 10, 20 or all songs.
 *
 * Pure so it can be tested without a DOM. The presets come from
 * roundCountOptions, so a preset the pool cannot fill is dropped. Any other
 * cap is set with the "Custom rounds" stepper in the sheet.
 * Minutes are estimateGameMinutes (round time plus a reveal estimate), shown
 * with "~" because they are an estimate. A cap set in the sheet (say 30)
 * matches no segment, so none is on and the summary line names the cap.
 *
 * @param {number} pool - playable songs across the selected playlists (0 = unknown)
 * @param {number} duration - seconds per round
 * @param {number} maxRounds - chosen cap, 0 = all songs
 * @param {boolean} customOpen - the sheet's Custom field is open
 * @param {function(string, string, Object=): string} t - key, fallback, params
 * @returns {Array<{id: number, icon: string, top: string, sub: string, label: string, active: boolean}>}
 */
export function howLongOptions(pool, duration, maxRounds, customOpen, t) {
    const presets = roundCountOptions(pool)
        .filter((o) => o.kind === 'preset' && o.id <= 20);
    const approx = (rounds) => {
        const min = estimateGameMinutes(rounds, duration);
        return min > 0
            ? t('wizard.step4.roundsHint', 'approx. {min} min for {rounds} rounds')
                .replace('{min}', String(min))
                .replace('{rounds}', String(rounds))
            : '';
    };
    const out = presets.map((o) => ({
        id: o.id,
        icon: HOW_LONG_ICONS[o.id] || HOW_LONG_ICONS[20],
        top: String(o.id),
        sub: t('wizard.step4.howLongMinutes', '~{min} min', { min: String(estimateGameMinutes(o.id, duration)) }),
        label: approx(o.id),
        active: !customOpen && maxRounds === o.id,
    }));
    out.push({
        id: 0,
        icon: HOW_LONG_ICONS[0],
        top: t('wizard.step4.roundsAll', 'All'),
        sub: pool > 0 ? t('wizard.step4.howLongSongs', '{n} songs', { n: String(pool) }) : '',
        label: pool > 0 ? approx(pool) : '',
        active: !customOpen && maxRounds === 0,
    });
    return out;
}

function _renderHowLong() {
    const el = document.getElementById('wiz-howlong');
    if (!el) return;
    const pool = availableSongs(_chosenPlaylistPaths(), (cachedStatus && cachedStatus.playlists) || []);
    const options = howLongOptions(pool, chosenDuration, chosenMaxRounds, false, _t);
    el.innerHTML = options.map((o) => {
        const label = o.label ? ` aria-label="${escapeAttr(`${o.top} · ${o.label}`)}" title="${escapeAttr(o.label)}"` : '';
        const sub = o.sub ? `<span class="wiz-pick-sub">${escapeText(o.sub)}</span>` : '';
        return `<button type="button" class="wiz-pick wiz-howlong-seg ${o.active ? 'sel' : ''}" data-howlong="${o.id}" aria-pressed="${o.active}"${label}>
            <span class="wiz-pick-icon" aria-hidden="true">${o.icon}</span>
            <span class="wiz-pick-label">${escapeText(o.top)}</span>${sub}
        </button>`;
    }).join('');
    el.querySelectorAll('[data-howlong]').forEach((btn) => {
        btn.addEventListener('click', () => {
            const raw = btn.dataset.howlong;
            const wasOn = btn.classList.contains('sel');
            chosenMaxRounds = clampRoundCount(parseInt(raw, 10), pool);
            _renderGameMode();
            if (!wasOn) {
                const again = el.querySelector(`[data-howlong="${raw}"]`);
                if (again) window.BeatifyUtils?.pickFeedback?.(again);
            }
        });
    });
}

/**
 * KISS (option B): the one line on step 4 that stands for everything in the
 * "Change" sheet. Built from the same pieces as the finished summary
 * (difficulty label, `{n}s`, sampleSummaryPart, roundsSummaryPart, the
 * language code), so both say the same thing about the same game. Difficulty
 * is left out under Title & Artist, as on the finished summary. The round cap
 * only appears when the "How long?" row cannot show it (30 or Custom).
 *
 * @returns {string} segments joined by ' · ', for summarySegmentsHtml
 */
/**
 * The round timer in a summary line: "45s", or "♪ Song" (#4299).
 *
 * @param {number} duration - seconds, 0 = "♪ Song"
 * @param {Function} t - translate(key, fallback)
 * @returns {string}
 */
export function timerSummaryLabel(duration, t) {
    return isSongTimer(duration) ? `♪ ${t('admin.timerSong', 'Song')}` : `${duration}s`;
}

export function step4SummaryText({
    titleArtist, difficulty, duration, sample, autoAdvance, language, maxRounds, roundsShown,
}, t) {
    const parts = [];
    if (!titleArtist) parts.push(t(`wizard.step4.${difficulty}`, difficulty));
    parts.push(`${timerSummaryLabel(duration, t)}${sampleSummaryPart(sample, duration, t)}`);
    if (!roundsShown) parts.push(roundsSummaryPart(maxRounds, t));
    const adv = autoAdvanceChipLabel(normalizeRevealAutoAdvance(autoAdvance));
    parts.push(t('wizard.step4.summaryAutoAdvance', 'Auto-advance {value}', {
        value: adv.key ? t(adv.key, adv.fallback) : adv.fallback,
    }));
    parts.push(String(language || 'en').toUpperCase());
    return parts.join(' · ');
}

function _renderMoreSummary() {
    const el = document.getElementById('wiz-more-summary');
    if (!el) return;
    const pool = availableSongs(_chosenPlaylistPaths(), (cachedStatus && cachedStatus.playlists) || []);
    const roundsShown = howLongOptions(pool, chosenDuration, chosenMaxRounds, false, _t)
        .some((o) => o.active);
    el.innerHTML = summarySegmentsHtml(step4SummaryText({
        titleArtist: chosenTitleArtistMode,
        difficulty: chosenDifficulty,
        duration: chosenDuration,
        sample: chosenSampleDuration,
        autoAdvance: chosenRevealAutoAdvance,
        language: chosenLanguage,
        maxRounds: chosenMaxRounds,
        roundsShown,
    }, _t));
}

// The "Change" sheet. It only shows and hides: the groups inside it are the
// ones step 4 always rendered, so their state is the wizard's state.
let _moreSheetTrap = null;

function _openMoreSheet() {
    const sheet = document.getElementById('wiz-more-sheet');
    if (!sheet) return;
    sheet.classList.remove('hidden');
    sheet.setAttribute('aria-hidden', 'false');
    document.getElementById('wiz-more-open')?.setAttribute('aria-expanded', 'true');
    if (!_moreSheetTrap) _moreSheetTrap = createModalFocusTrap(sheet);
    _moreSheetTrap.activate({
        onEscape: _closeMoreSheet,
        initialFocus: sheet.querySelector('.wiz-more-x'),
    });
}

function _closeMoreSheet() {
    const sheet = document.getElementById('wiz-more-sheet');
    if (!sheet || sheet.classList.contains('hidden')) return;
    sheet.classList.add('hidden');
    sheet.setAttribute('aria-hidden', 'true');
    document.getElementById('wiz-more-open')?.setAttribute('aria-expanded', 'false');
    if (_moreSheetTrap) _moreSheetTrap.deactivate();
}

function _wireMoreSheet() {
    const open = document.getElementById('wiz-more-open');
    const sheet = document.getElementById('wiz-more-sheet');
    if (!open || !sheet || open.dataset.wired === '1') return;
    open.dataset.wired = '1';
    open.setAttribute('aria-expanded', 'false');
    open.addEventListener('click', _openMoreSheet);
    sheet.querySelectorAll('[data-wiz-more-close]').forEach((btn) => {
        btn.addEventListener('click', _closeMoreSheet);
    });
}

// KISS (sheet option B): "Next round" — on the host's tap, or after a delay.
// The delays are REVEAL_AUTO_ADVANCE_OPTIONS (the mirror of const.py), shown as
// bare seconds like the other timing rows.
const NEXT_ROUND_SEGMENTS = REVEAL_AUTO_ADVANCE_OPTIONS.map((seconds) => (seconds > 0
    ? seconds
    : { id: 0, labelKey: 'wizard.step4.nextRoundTap', labelFallback: 'Tap' }));

// KISS (sheet option B): the announcement language is one row with a native
// picker. Same values and the same handler the chip row had.
function _renderLanguagePicker(onPick) {
    const select = document.getElementById('wiz-language-select');
    if (!select) return;
    select.innerHTML = LANGUAGES
        .map((l) => `<option value="${l.id}"${l.id === chosenLanguage ? ' selected' : ''}>${l.label}</option>`)
        .join('');
    select.value = chosenLanguage;
    if (select.dataset.wired) return;
    select.dataset.wired = '1';
    select.addEventListener('change', () => {
        const val = select.value;
        Promise.resolve(onPick(val)).then(() => {
            document.getElementById('wiz-language-select')?.focus();
        });
    });
}

function _renderGameMode() {
    _renderCoreMode();
    _renderRaceToggle();  // #3557
    _renderDifficulty();
    _renderTimer();  // #4299, #4294
    _renderSampleDuration();  // #3152
    _renderRounds();
    _renderChipGroup('wiz-autoadvance', NEXT_ROUND_SEGMENTS, chosenRevealAutoAdvance, (val) => {
        chosenRevealAutoAdvance = normalizeRevealAutoAdvance(val);
        _renderGameMode();
    });
    _renderLanguagePicker(async (val) => {
        chosenLanguage = val;
        // Switch the UI language immediately so the user sees the wizard in the
        // language they just picked. Without this, "Ansagesprache" only took
        // effect after the wizard closed + the page reloaded.
        if (typeof window !== 'undefined' && window.BeatifyI18n && typeof window.BeatifyI18n.setLanguage === 'function') {
            try {
                await window.BeatifyI18n.setLanguage(val);
                if (typeof window.BeatifyI18n.initPageTranslations === 'function') {
                    window.BeatifyI18n.initPageTranslations();
                }
            } catch (e) { console.warn('[Beatify] language switch failed:', e); }
        }
        _renderGameMode();
    });
    _renderGameModes();
    _renderPlayStyles();   // #2692
    _renderHowLong();      // KISS option B
    _renderMoreSummary();
    _wireMoreSheet();
}

function _lightsDetailHtml() {
    const lights = cachedLights || [];
    // #3390: a failed load gets its own block instead of "No lights available".
    if (lightsLoadFailed && cachedLights === null) {
        return `<div class="wiz-detail"><div class="wiz-field">${loadErrorHtml('lights')}</div></div>`;
    }
    const rows = lights.length
        ? lights.map((l) => {
              const checked = chosenLightEntityIds.has(l.entity_id) ? 'checked' : '';
              const searchable = `${l.friendly_name || ''} ${l.entity_id}`.toLowerCase();
              return `<label class="wiz-detail-check" data-light-search="${escapeAttr(searchable)}">
            <input type="checkbox" data-light-id="${escapeAttr(l.entity_id)}" ${checked}>
            <span class="wiz-detail-check-name">${escapeText(l.friendly_name || l.entity_id)}</span>
          </label>`;
          }).join('')
        : `<div class="wiz-detail-empty">${_t('wizard.step5.lights.noneFound', 'No lights available')}</div>`;
    // #1039: search input above the entity list — long HA installs have 10+
    // light.* entities, alphabetical scroll is the only way to find one today.
    // Filter is applied via class toggle so chosenLightEntityIds (the source
    // of truth for selection state) is untouched when rows hide/show.
    const searchInput = lights.length > 1
        ? `<input type="text" id="wiz-light-search" class="wiz-detail-input wiz-light-search"
             placeholder="${_t('wizard.step5.lights.searchPlaceholder', 'Search lights…')}"
             aria-label="${_t('wizard.step5.lights.searchPlaceholder', 'Search lights…')}">`
        : '';
    const chip = (id, label, group) => buildWizChip(id, label, group, group === 'intensity' ? chosenLightIntensity : chosenLightMode);

    const wledBlock = chosenLightMode === 'wled'
        ? `<div class="wiz-field">
             <span class="wiz-field-label">${_t('wizard.step5.lights.wledPresets', 'WLED preset per phase')}</span>
             <div class="wiz-wled-grid">
               ${WLED_PHASES.map((phase) => {
                   const val = chosenWledPresets[phase] !== undefined ? chosenWledPresets[phase] : '';
                   return `<label class="wiz-wled-row">
                     <span class="wiz-wled-phase">${phase}</span>
                     <input type="number" min="0" class="wiz-detail-input wiz-wled-input" data-wled-phase="${phase}" value="${val}" placeholder="—">
                   </label>`;
               }).join('')}
             </div>
             <span class="wiz-field-hint">${_t('wizard.step5.lights.wledHint', 'Enter the WLED preset slot number (0–16) to trigger for each game phase.')}</span>
           </div>`
        : '';

    return `
        <div class="wiz-detail">
          <div class="wiz-field">
            <span class="wiz-field-label">${_t('wizard.step5.lights.pickLabel', 'Lights to sync')}</span>
            ${searchInput}
            <div class="wiz-detail-checks">${rows}</div>
          </div>
          <div class="wiz-field">
            <span class="wiz-field-label">${_t('wizard.step5.lights.intensity', 'Intensity')}</span>
            <div class="wiz-chip-group">
              ${chip('subtle', _t('wizard.step5.lights.subtle', 'Subtle'), 'intensity')}
              ${chip('medium', _t('wizard.step5.lights.medium', 'Medium'), 'intensity')}
              ${chip('party', _t('wizard.step5.lights.party', 'Party'), 'intensity')}
            </div>
          </div>
          <div class="wiz-field">
            <span class="wiz-field-label">${_t('wizard.step5.lights.mode', 'Mode')}</span>
            <div class="wiz-chip-group">
              ${chip('static', _t('wizard.step5.lights.modeStatic', 'Static'), 'light-mode')}
              ${chip('dynamic', _t('wizard.step5.lights.modeDynamic', 'Dynamic'), 'light-mode')}
              ${chip('wled', 'WLED', 'light-mode')}
            </div>
          </div>
          ${wledBlock}
        </div>`;
}

function _ttsDetailHtml() {
    // Verbosity presets mirror the admin TTS panel. Picking one here expands
    // to the same 23 announce_* booleans on save (see _persistLevelUpDetails).
    const presetChip = (id, label) => `<button type="button" class="wiz-chip ${chosenTtsPreset === id ? 'active' : ''}" data-tts-preset="${id}">${label}</button>`;
    // A hand-tuned config (preset 'custom', set in the admin panel) shows a
    // non-selectable Custom chip so the user sees their tuning is preserved.
    const customChip = chosenTtsPreset === 'custom'
        ? `<button type="button" class="wiz-chip active" aria-disabled="true" data-tts-preset-custom>${_t('wizard.step5.tts.presetCustom', 'Custom')}</button>`
        : '';
    // #1073: dropdown of registered tts.* entities instead of a free-text
    // field. Falls back to the legacy text input only if the API failed to
    // load any entities (e.g. offline or older HA) so the wizard never
    // becomes un-completable.
    const entities = cachedTtsEntities || [];
    const known = new Set(entities.map((e) => e.entity_id));
    const optsHtml = entities.map((e) => {
        const label = e.friendly_name && e.friendly_name !== e.entity_id
            ? `${e.friendly_name} (${e.entity_id})`
            : e.entity_id;
        const selected = e.entity_id === chosenTtsEntityId ? ' selected' : '';
        return `<option value="${escapeAttr(e.entity_id)}"${selected}>${escapeText(label)}</option>`;
    }).join('');
    // Preserve renamed/removed entities so the saved value is visible.
    const staleOpt = (chosenTtsEntityId && !known.has(chosenTtsEntityId))
        ? `<option value="${escapeAttr(chosenTtsEntityId)}" selected>${escapeText(chosenTtsEntityId)} ${_t('wizard.step5.tts.entityStale', '(not currently registered)')}</option>`
        : '';
    // #3390: "add one in HA first" only when HA said there are none.
    const ttsFailed = ttsLoadFailed && cachedTtsEntities === null;
    const placeholderLabel = entities.length === 0 && !ttsFailed
        ? _t('wizard.step5.tts.entityNone', 'No TTS entities — add one in HA first')
        : _t('wizard.step5.tts.entityPlaceholder', '— Select TTS entity —');
    const entityFieldHtml = `
            <select id="wiz-tts-entity" class="wiz-detail-input">
              <option value=""${chosenTtsEntityId ? '' : ' selected'}>${escapeText(placeholderLabel)}</option>
              ${optsHtml}
              ${staleOpt}
            </select>`;
    return `
        <div class="wiz-detail">
          <div class="wiz-field">
            <span class="wiz-field-label">${_t('wizard.step5.tts.entityLabel', 'TTS service (entity ID)')}</span>
            ${ttsFailed ? loadErrorHtml('tts') : ''}
            ${entityFieldHtml}
            <span class="wiz-field-hint">${_t('wizard.step5.tts.entityHint', "No TTS service yet? In Home Assistant: Settings → Devices & Services → Add Integration → 'Google Translate text-to-speech' (free, no API key). It will then appear in this list.")}</span>
            <button type="button" id="wiz-tts-test" class="btn btn-ghost wiz-detail-test" ${chosenTtsEntityId ? '' : 'disabled'}>
              🔊 ${_t('wizard.step5.tts.test', 'Send test announcement')}
            </button>
          </div>
          <div class="wiz-field">
            <span class="wiz-field-label">${_t('wizard.step5.tts.verbosity', 'Verbosity')}</span>
            <div class="wiz-chip-group">
              ${presetChip('minimal', _t('wizard.step5.tts.presetMinimal', 'Minimal'))}
              ${presetChip('standard', _t('wizard.step5.tts.presetStandard', 'Standard'))}
              ${presetChip('full', _t('wizard.step5.tts.presetFull', 'Full'))}
              ${customChip}
            </div>
            <span class="wiz-field-hint">${_t('wizard.step5.tts.verbosityHint', 'How much the game announces. Fine-tune individual events later in admin settings.')}</span>
          </div>
        </div>`;
}

function _renderLevelUp() {
    const list = document.getElementById('wiz-levelup-list');
    if (!list || !cachedCapabilities) return;
    const caps = cachedCapabilities;
    const cards = [
        {
            key: 'lights',
            title: _t('wizard.step5.lights.title', 'Party lights'),
            desc: caps.has_lights
                ? _t('wizard.step5.lights.desc', 'Sync your Hue lights to the beat. Pulse on round changes, flash on winner.')
                : _t('wizard.step5.lights.unavailable', 'No lights found in Home Assistant.'),
            available: caps.has_lights,
            detail: _lightsDetailHtml,
        },
        {
            key: 'tts',
            title: _t('wizard.step5.tts.title', 'Voice announcements'),
            desc: caps.has_tts
                ? _t('wizard.step5.tts.desc', 'TTS calls out round numbers, winners, and fun facts.')
                : _t('wizard.step5.tts.unavailable', 'No TTS service registered in Home Assistant.'),
            available: caps.has_tts,
            detail: _ttsDetailHtml,
        },
    ];
    list.innerHTML = cards
        .map((card) => {
            const on = chosenLevelUps[card.key] && card.available;
            const disabled = !card.available ? 'aria-disabled="true"' : '';
            return `<div class="wiz-lvl-card ${on ? 'on' : ''} ${!card.available ? 'unavailable' : ''}" data-levelup="${card.key}" ${disabled}>
          <div class="wiz-lvl-head" role="button" tabindex="0">
            <div class="wiz-lvl-text">
              <div class="wiz-lvl-title">${card.title}</div>
              <div class="wiz-lvl-desc">${card.desc}</div>
            </div>
            <div class="wiz-lvl-toggle"></div>
          </div>
          ${on ? card.detail() : ''}
        </div>`;
        })
        .join('');

    // Card toggle — head is the clickable area (not the whole card, so clicks inside the detail panel don't collapse it)
    list.querySelectorAll('.wiz-lvl-card').forEach((card) => {
        if (card.getAttribute('aria-disabled')) return;
        const head = card.querySelector('.wiz-lvl-head');
        if (!head) return;
        head.addEventListener('click', () => {
            const key = card.dataset.levelup;
            chosenLevelUps[key] = !chosenLevelUps[key];
            _renderLevelUp();
        });
    });

    // #3390: "Try again" on a list that did not load.
    list.querySelectorAll('[data-wiz-retry]').forEach((btn) => {
        btn.addEventListener('click', async () => {
            if (btn.dataset.wizRetry === 'lights') cachedLights = await _fetchLights();
            if (btn.dataset.wizRetry === 'tts') cachedTtsEntities = await _fetchTtsEntities();
            _renderLevelUp();
        });
    });

    // Light checkboxes + intensity
    list.querySelectorAll('[data-light-id]').forEach((cb) => {
        cb.addEventListener('change', () => {
            const id = cb.dataset.lightId;
            if (cb.checked) chosenLightEntityIds.add(id);
            else chosenLightEntityIds.delete(id);
        });
    });
    // #1039: filter light rows by substring match on friendly_name/entity_id.
    // Hide via inline display so chosenLightEntityIds is unaffected — clearing
    // the search restores rows with their original checkbox state intact.
    const lightSearch = list.querySelector('#wiz-light-search');
    if (lightSearch) {
        lightSearch.addEventListener('input', () => {
            const q = lightSearch.value.trim().toLowerCase();
            list.querySelectorAll('[data-light-search]').forEach((row) => {
                const hay = row.getAttribute('data-light-search') || '';
                row.style.display = !q || hay.includes(q) ? '' : 'none';
            });
        });
    }
    list.querySelectorAll('[data-intensity]').forEach((btn) => {
        btn.addEventListener('click', (e) => {
            e.stopPropagation();
            chosenLightIntensity = btn.dataset.intensity;
            _renderLevelUp();
        });
    });
    list.querySelectorAll('[data-light-mode]').forEach((btn) => {
        btn.addEventListener('click', (e) => {
            e.stopPropagation();
            chosenLightMode = btn.dataset.lightMode;
            _renderLevelUp();
        });
    });
    list.querySelectorAll('[data-wled-phase]').forEach((input) => {
        input.addEventListener('input', () => {
            const phase = input.dataset.wledPhase;
            const v = parseInt(input.value, 10);
            if (Number.isFinite(v) && v >= 0) chosenWledPresets[phase] = v;
            else delete chosenWledPresets[phase];
        });
    });

    // TTS fields — #1073 made wiz-tts-entity a <select>; listen for change.
    const ttsInput = document.getElementById('wiz-tts-entity');
    const ttsTestBtn = document.getElementById('wiz-tts-test');
    if (ttsInput) {
        const ttsOnPick = () => {
            chosenTtsEntityId = (ttsInput.value || '').trim();
            if (ttsTestBtn) ttsTestBtn.disabled = !chosenTtsEntityId;
        };
        ttsInput.addEventListener('change', ttsOnPick);
        // Keep 'input' too for older fallback environments.
        ttsInput.addEventListener('input', ttsOnPick);
    }
    if (ttsTestBtn) {
        ttsTestBtn.addEventListener('click', async () => {
            if (!chosenTtsEntityId) return;
            // #793: tts.speak needs both a TTS entity AND a media player.
            // Use the speaker the user picked in Step 1 — announcements
            // come out of the same speaker as the music.
            if (!chosenSpeaker) {
                ttsTestBtn.innerHTML = '✗ ' + _t('wizard.step5.tts.testNoSpeaker', 'Pick a speaker first');
                setTimeout(() => {
                    ttsTestBtn.innerHTML = '🔊 ' + _t('wizard.step5.tts.test', 'Test');
                    ttsTestBtn.disabled = !chosenTtsEntityId;
                }, 3000);
                return;
            }
            const orig = ttsTestBtn.innerHTML;
            ttsTestBtn.disabled = true;
            ttsTestBtn.innerHTML = '🔊 …';
            try {
                const r = await BeatifyAuth.fetch('/beatify/api/tts-test', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        entity_id: chosenTtsEntityId,
                        media_player_entity_id: chosenSpeaker,
                        message: 'Beatify TTS test — this is working!',
                    }),
                });
                ttsTestBtn.innerHTML = r.ok
                    ? '✓ ' + _t('wizard.step5.tts.testOk', 'Sent')
                    : '✗ ' + _t('wizard.step5.tts.testFail', 'Failed');
            } catch (e) {
                ttsTestBtn.innerHTML = '✗ ' + _t('wizard.step5.tts.testFail', 'Failed');
            }
            setTimeout(() => {
                ttsTestBtn.innerHTML = orig;
                ttsTestBtn.disabled = !chosenTtsEntityId;
            }, 2000);
        });
    }
    list.querySelectorAll('[data-tts-preset]').forEach((btn) => {
        btn.addEventListener('click', (e) => {
            e.stopPropagation();
            chosenTtsPreset = btn.dataset.ttsPreset;
            _renderLevelUp();
        });
    });
}

/**
 * Build the beatify_tts localStorage payload the wizard writes on finish.
 *
 * Pure + exported so it can be unit-tested. `prevTts` is the previously stored
 * beatify_tts object (parse of localStorage); `presets` is window.BeatifyTtsPresets.
 *
 * #1401: the admin TTS panel (tts-settings.js) writes `tts_pre_round_delay`
 * (the #1211 setting) into beatify_tts, but the wizard rebuilt the payload from
 * scratch — silently wiping the delay back to 0 whenever the wizard was
 * finished. Carry over any previously-stored keys the wizard doesn't manage
 * (at minimum tts_pre_round_delay) so finishing the wizard never clobbers them.
 */
export function buildTtsPayload(prevTts, { enabled, entityId, preset, presets }) {
    const prev = prevTts || {};
    const ttsPayload = {
        enabled,
        entity_id: entityId,
        preset,
    };
    if (presets && preset !== 'custom') {
        const vals = presets.presetValues(preset);
        presets.KEYS.forEach((k) => { ttsPayload[k] = vals[k]; });
    } else if (presets && preset === 'custom') {
        // Preserve hand-tuned toggles from the admin panel — don't clobber.
        presets.KEYS.forEach((k) => {
            if (typeof prev[k] === 'boolean') ttsPayload[k] = prev[k];
        });
    }
    // #1401: preserve unmanaged keys the admin TTS panel owns. The wizard never
    // edits tts_pre_round_delay (#1211), so carry the previous value over.
    if (prev.tts_pre_round_delay !== undefined) {
        ttsPayload.tts_pre_round_delay = prev.tts_pre_round_delay;
    }
    return ttsPayload;
}

/**
 * Build the `beatify_party_lights` entry the wizard persists (#3159).
 *
 * #1011: `enabled` must be written so party-lights.js hydrates the toggle
 * (it reads `saved.enabled || false`); without it the start-game request sent
 * `enabled: false` and lights never reacted. #3159: it must also be written
 * when false, otherwise switching lights off in the wizard never persists.
 */
export function buildLightsPayload({ enabled, entityIds, intensity, mode, wledPresets }) {
    const payload = {
        enabled: !!enabled,
        lights: Array.from(entityIds),
        intensity,
        light_mode: mode,
    };
    if (mode === 'wled' && Object.keys(wledPresets).length > 0) {
        payload.wled_presets = wledPresets;
    }
    return payload;
}

function _persistLevelUpDetails() {
    try {
        // #3159: always write the lights entry. Persisting only when the card was
        // on meant switching lights off in the wizard never reached storage, so
        // every later game still started with the old `enabled: true`. The
        // entities stay stored, like the TTS block below.
        localStorage.setItem('beatify_party_lights', JSON.stringify(buildLightsPayload({
            enabled: chosenLevelUps.lights,
            entityIds: chosenLightEntityIds,
            intensity: chosenLightIntensity,
            mode: chosenLightMode,
            wledPresets: chosenWledPresets,
        })));
        // Write a complete config: enabled + entity + preset + all 23
        // announce_* booleans, so the admin TTS panel and game engine read a
        // consistent state. BeatifyTtsPresets is exposed by tts-settings.js.
        const prevTts = JSON.parse(localStorage.getItem('beatify_tts') || '{}');
        const ttsPayload = buildTtsPayload(prevTts, {
            enabled: chosenLevelUps.tts,
            entityId: chosenTtsEntityId,
            preset: chosenTtsPreset,
            presets: window.BeatifyTtsPresets,
        });
        localStorage.setItem('beatify_tts', JSON.stringify(ttsPayload));
    } catch (e) { /* private mode */ }
}

function _speakerLabel(entityId) {
    if (!entityId) return '—';
    if (entityId === 'beatify_browser.tv') return _t('browserTarget.tvName', 'TV screen');
    if (entityId === 'beatify_browser.phone') return _t('browserTarget.phoneName', 'This phone');
    // Prefer the friendly_name from /api/status over deriving from the entity_id.
    // Sonos speakers in particular often have entity_ids like "media_player.unnamed_room"
    // while the friendly_name is the actual room name ("Esszimmer", "Küche", etc.).
    const players = (cachedStatus && cachedStatus.media_players) || [];
    const match = players.find((p) => p.entity_id === entityId);
    if (match && match.friendly_name) return match.friendly_name;
    return entityId.replace('media_player.', '').replace(/_/g, ' ');
}

function _renderDoneSummary() {
    const el = document.getElementById('wiz-done-summary');
    if (!el) return;
    const speaker = _speakerLabel(chosenSpeaker);
    const providerMatch = chosenProvider ? PROVIDERS.find((p) => p.id === chosenProvider) : null;
    const provider = providerMatch ? providerMatch.label : (chosenProvider ? chosenProvider.replace(/_/g, ' ') : '—');
    // #3004: every value on the card goes through _t. The level-ups are named
    // the way step 5 names them; "none" has its own key because it has to
    // agree with the "Atmosphere" label in the gendered languages.
    const extras = [];
    // #3737: the game only gets lights when at least one is picked (the payload
    // is null otherwise), so the summary must not claim them either.
    if (chosenLevelUps.lights && chosenLightEntityIds.size > 0) extras.push(_t('wizard.step5.lights.title', 'Party lights'));
    if (chosenLevelUps.tts) extras.push(_t('wizard.step5.tts.title', 'Voice announcements'));
    const atmosphere = extras.length ? extras.join(' + ') : _t('wizard.summary.atmosphereNone', 'none');

    // Playlists: compact single name when one picked, count + preview when many
    const playlistLabel = playlistSummaryLabel(chosenProvider, _chosenPlaylistPaths(), _playlistName, _t);

    // #1180: lead the mode line with the core game mode so the host can confirm
    // Title & Artist vs Year at a glance. Difficulty is year-only, so it's
    // dropped in T&I mode (where it doesn't affect scoring).
    let coreModeLabel = chosenTitleArtistMode
        ? _t('wizard.step4.modeTitleArtist', 'Title & Artist')
        : _t('wizard.step4.modeYear', 'Year mode');
    if (chosenTitleArtistMode && chosenTitleArtistRaceMode) {
        coreModeLabel += ` · ${_t('wizard.step4.raceShort', 'Race')}`;  // #3557
    }
    if (chosenTitleArtistMode && chosenTitleOnly) {
        coreModeLabel += ` · ${_t('admin.enterTitleOnly', 'Title only')}`;  // #4293
    }
    if (chosenTitleArtistMode && chosenTitleChoice && !chosenTitleArtistRaceMode) {
        coreModeLabel += ` · ${_t('admin.enterChoose', 'Choose')}`;  // #4325
    }
    const roundsPart = ` · ${roundsSummaryPart(chosenMaxRounds, _t)}`;
    // #4299: 0 is the "♪ Song" timer.
    const timerPart = chosenDuration === 0 ? `♪ ${_t('admin.timerSong', 'Song')}` : `${chosenDuration}s`;
    const durationPart = `${timerPart}${sampleSummaryPart(chosenSampleDuration, chosenDuration, _t)}`;
    // #3004: the same label as the difficulty chip on step 4, not the raw id.
    const difficultyLabel = _t(`wizard.step4.${chosenDifficulty}`, chosenDifficulty);
    const modeSummary = chosenTitleArtistMode
        ? `${coreModeLabel} · ${durationPart}${roundsPart} · ${chosenLanguage.toUpperCase()}`
        : `${coreModeLabel} · ${difficultyLabel} · ${durationPart}${roundsPart} · ${chosenLanguage.toUpperCase()}`;

    el.innerHTML = doneSummaryHtml({ speaker, provider, playlistLabel, modeSummary, atmosphere }, _t);
}

/**
 * The round count on the summary's mode line (#2988).
 *
 * #1475 left it out for "All songs" because that is the default — but the
 * round count is the setting that decides how long the game runs, and with it
 * missing the host could not see it at all. A cap reads "10 rounds"; no cap
 * reads "All songs", the words the TV lobby uses for the same setting since
 * #2958, rather than a pool size nobody chose.
 *
 * @param {number} maxRounds - the chosen cap, 0 for all songs
 * @param {function(string, string): string} t - key, fallback
 */
export function roundsSummaryPart(maxRounds, t) {
    return maxRounds > 0
        ? `${maxRounds} ${t('wizard.summary.rounds', 'rounds')}`
        : t('dashboard.allSongs', 'All songs');
}

/**
 * The sample length on the summary's mode line (#3738).
 *
 * A song cut after 10 s changes how the round feels — the speaker goes quiet
 * while players are still answering — yet only the TV lobby said so. The
 * segment sits right after the answer time it belongs to ("15s · Song 10s").
 * "Whole round" is the default and adds nothing, so the line stays as it was.
 *
 * @param {number} sample - chosen sample length, 0 = whole round
 * @param {number} roundDuration - the answer time in seconds
 * @param {function(string, string, Object=): string} t - key, fallback, params
 * @returns {string} `' · Song 10s'`, or `''`
 */
export function sampleSummaryPart(sample, roundDuration, t) {
    const seconds = normalizeSampleDuration(sample, roundDuration);
    if (!seconds) return '';
    return ` · ${t('wizard.summary.sample', 'Song {n}s', { n: String(seconds) })}`;
}

// Issue #2874 — the "you're ready" summary on the last wizard step. `speaker` is
// the device's friendly_name and `playlistLabel` a playlist name, so every value
// goes through escapeText before it reaches innerHTML (same rule as #1370). The
// labels are our own translations and stay as they are.
//
// #2995: the mode line runs to five segments ("Jahres-Modus · normal · 45s ·
// Alle Songs · DE") and wraps on a phone in most languages. Each segment is its
// own no-wrap span, so the line only breaks between segments — never inside
// "Alle Songs" or "10 Runden", and never leaving a lone "DE" behind. The "·"
// stays at the end of the line it closes. Same text as before, only split.
//
// The segment markup is its own export so step 4's summary line (KISS option B)
// wraps the same way.
export function summarySegmentsHtml(modeSummary) {
    const segments = String(modeSummary).split(' · ');
    return segments
        .map((seg, i) => `<span class="wiz-done-seg">${escapeText(seg)}${i < segments.length - 1 ? ' ·' : ''}</span>`)
        .join(' ');
}

export function doneSummaryHtml({ speaker, provider, playlistLabel, modeSummary, atmosphere }, t) {
    const line = (key, fallback, valueHtml) =>
        `<div class="wiz-done-line"><span>${t(key, fallback)}</span><strong>${valueHtml}</strong></div>`;
    const modeHtml = summarySegmentsHtml(modeSummary);
    return `
        ${line('wizard.summary.speaker', 'Speaker', escapeText(speaker))}
        ${line('wizard.summary.service', 'Service', escapeText(provider))}
        ${line('wizard.summary.playlist', 'Playlist', escapeText(playlistLabel))}
        ${line('wizard.summary.mode', 'Mode', modeHtml)}
        ${line('wizard.summary.atmosphere', 'Atmosphere', escapeText(atmosphere))}
    `;
}

function _playlistName(id) {
    if (!id) return '—';
    // Prefer the hub's lookup — it's the authoritative source after step 3.
    // Falls back to cachedStatus for the case where the summary renders
    // before the hub has ever been mounted (shouldn't happen, defensive).
    const hubMatch = plhGetPlaylistByPath(id);
    if (hubMatch) return hubMatch.name || hubMatch.filename || id;
    const playlists = (cachedStatus && cachedStatus.playlists) || [];
    const match = playlists.find((p) => (p.path || p.filename || p.name) === id);
    if (match) return match.name || match.filename || id;
    // Fallback: strip path + .json
    return id.split('/').pop().replace('.json', '').replace(/-/g, ' ');
}

// Merge wizard choices into beatify_game_settings so admin.js picks them up on load.
// Preserves existing keys (artistChallenge, introMode, closestWinsMode, suddenDeathMode) the wizard doesn't touch.
function _persistGameSettings() {
    try {
        const raw = localStorage.getItem(LS_GAME_SETTINGS);
        const existing = raw ? JSON.parse(raw) : {};
        const merged = {
            ...existing,
            provider: chosenProvider || existing.provider,
            difficulty: chosenDifficulty,
            duration: chosenDuration,
            sampleDuration: normalizeSampleDuration(chosenSampleDuration, chosenDuration),  // #3152
            revealAutoAdvance: chosenRevealAutoAdvance,
            maxRounds: chosenMaxRounds,  // #1475
            language: chosenLanguage,
            artistChallenge: chosenArtistChallenge,
            artistPenalty: chosenArtistPenalty,           // #4284
            movieQuiz: chosenMovieQuiz,
            introMode: chosenIntroMode,
            closestWinsMode: chosenClosestWins,
            suddenDeathMode: chosenSuddenDeath,  // Issue #827
            titleArtistMode: chosenTitleArtistMode,  // #1180
            titleArtistRaceMode: chosenTitleArtistMode && chosenTitleArtistRaceMode,  // #3557, #3603
            titleOnlyMode: chosenTitleOnly,  // #4293
            titleOnlyAuto: chosenTitleOnlyAuto,
            titleArtistChoiceMode: chosenTitleChoice,  // #4325
            // #2692: the six that had no path out of the wizard at all. The key
            // names match what admin/util.js `applySavedSettings` reads, which
            // is the only reason they reach the server.
            rampupOrder: chosenRampupOrder,               // #1726
            finaleDouble: chosenFinaleDouble,             // #1725
            finaleTiebreaker: chosenFinaleTiebreaker,     // #1725
            comebackToken: chosenComebackToken,           // #1724
            difficultyBetScaling: chosenBetScaling,       // #1727
            sabotage: chosenSabotage,                     // #1665
            sabotageRefill: chosenSabotageRefill,         // #3887, read by applySavedSettings (#3881)
            playStyle: detectPlayStyle(),                 // null = hand-picked
        };
        if (merged.provider === 'ma_library') {
            // #3979: My Music generates its songs from the library pool and has
            // no playlist picker in the wizard. The hidden Playlist Hub still
            // preselects a built-in playlist (or a pick survives from another
            // service); saving it made start-game filter that playlist for
            // library songs instead of using the pool.
            delete merged.selectedPlaylists;
        } else if (chosenPlaylists.size > 0) {
            // admin.js stores selectedPlaylists as [{ path, songCount }]; include minimally.
            merged.selectedPlaylists = Array.from(chosenPlaylists).map((path) => ({ path }));
        }
        localStorage.setItem(LS_GAME_SETTINGS, JSON.stringify(merged));
    } catch (e) { /* private mode */ }
}

// ------------------------------------------------------------------
// Public API
// ------------------------------------------------------------------

export async function show(stepOverride) {
    if (!cachedStatus) cachedStatus = await _fetchStatus();
    const root = document.getElementById('wizard-root');
    if (!root) return;
    root.classList.remove('hidden');
    root.setAttribute('aria-hidden', 'false');
    document.body.classList.add('wizard-active');
    _speakerManage = null;  // #3537: always open on the list, not the manage view
    _speakerMoreExpanded = false;
    const ls = typeof window !== 'undefined' ? window.localStorage : null;
    const start = stepOverride || resumeAtStep(ls) || 1;
    // Hydrate chosen values from admin's localStorage so Continue works immediately
    try {
        chosenSpeaker = ls ? ls.getItem(LS_SELECTED_PLAYER) : null;
        const rawSettings = ls ? ls.getItem(LS_GAME_SETTINGS) : null;
        const savedSettings = rawSettings ? JSON.parse(rawSettings) : null;

        // #2692: hydrate the six previously-unreachable modes, so reopening the
        // wizard shows what the game is actually set to rather than resetting
        // it to off the moment the host taps Continue.
        if (savedSettings) {
            if (typeof savedSettings.rampupOrder === 'boolean') chosenRampupOrder = savedSettings.rampupOrder;
            if (typeof savedSettings.finaleDouble === 'boolean') chosenFinaleDouble = savedSettings.finaleDouble;
            if (typeof savedSettings.finaleTiebreaker === 'boolean') chosenFinaleTiebreaker = savedSettings.finaleTiebreaker;
            if (typeof savedSettings.comebackToken === 'boolean') chosenComebackToken = savedSettings.comebackToken;
            if (typeof savedSettings.difficultyBetScaling === 'boolean') chosenBetScaling = savedSettings.difficultyBetScaling;
            if (typeof savedSettings.sabotage === 'boolean') chosenSabotage = savedSettings.sabotage;
            if (typeof savedSettings.sabotageRefill === 'boolean') chosenSabotageRefill = savedSettings.sabotageRefill;  // #3887
            if (typeof savedSettings.artistPenalty === 'boolean') chosenArtistPenalty = savedSettings.artistPenalty;  // #4284
        }

        // #1354 + #815 + #822: resolve the game-language default from the
        // BROWSER on EVERY wizard open, regardless of whether saved settings
        // exist. Previously this lived inside the `if (rawSettings)` block, so
        // a first-time user with no saved settings kept the hard-coded
        // chosenLanguage='en' default — the wizard UI rendered in German (via
        // BeatifyI18n auto-detect) but the started game went out as 'en',
        // leaving the player/game screens in English (#1354).
        //
        // Why navigator.language (via detectBrowserLanguage), not
        // BeatifyI18n.getLanguage()?  Earlier rc15/rc17 attempts used
        // getLanguage() but `admin.js:loadSavedSettings()` calls
        // BeatifyI18n.setLanguage(settings.language) on every page
        // load — which silently overrides the auto-detected language
        // with whatever's in localStorage. A user with `navigator
        // .language='de-DE'` plus stale settings.language='en' from a
        // pre-rc15 wizard run would see currentLanguage='en' by the
        // time the wizard opened, and the rc17 fix returned 'en' too.
        // detectBrowserLanguage() is a pure read of navigator.language
        // — no session state, no race.
        //
        // Power users who actually want game-language ≠ browser-
        // language can tap the chip during the wizard; that explicit
        // tap re-saves and persists across reloads via the chip
        // handler in wizard.js's _renderChipGroup callback.
        const _detectFn = (typeof window !== 'undefined' && window.BeatifyI18n
            && typeof window.BeatifyI18n.detectBrowserLanguage === 'function')
            ? window.BeatifyI18n.detectBrowserLanguage
            : null;
        chosenLanguage = resolveGameLanguageDefault(_detectFn, savedSettings, chosenLanguage);

        if (savedSettings) {
            const s = savedSettings;
            if (s.provider) chosenProvider = s.provider;
            if (s.difficulty) chosenDifficulty = s.difficulty;
            // #4299: 0 is the "♪ Song" timer, a pick like the seconds.
            if (s.duration || s.duration === 0) chosenDuration = s.duration;
            // #3152: a blob written before this setting has no key and stays
            // on "whole round"; a stored step the round no longer allows does
            // too.
            chosenSampleDuration = normalizeSampleDuration(s.sampleDuration, chosenDuration);
            // #1475: only a positive number is a cap; anything else stays 0
            // ("all songs"), so a settings blob written before this release
            // keeps behaving exactly as it did.
            if (typeof s.maxRounds === 'number' && Number.isFinite(s.maxRounds) && s.maxRounds > 0) {
                chosenMaxRounds = Math.floor(s.maxRounds);
            }
            // #2626: a blob from an older build (or another device) can hold a
            // delay the server no longer accepts — normalize before it becomes a
            // selected chip.
            if (typeof s.revealAutoAdvance === 'number') chosenRevealAutoAdvance = normalizeRevealAutoAdvance(s.revealAutoAdvance);
            if (typeof s.artistChallenge === 'boolean') chosenArtistChallenge = s.artistChallenge;
            if (typeof s.artistPenalty === 'boolean') chosenArtistPenalty = s.artistPenalty;  // #4284
            if (typeof s.movieQuiz === 'boolean') chosenMovieQuiz = s.movieQuiz;
            if (typeof s.introMode === 'boolean') chosenIntroMode = s.introMode;
            if (typeof s.closestWinsMode === 'boolean') chosenClosestWins = s.closestWinsMode;
            if (typeof s.suddenDeathMode === 'boolean') chosenSuddenDeath = s.suddenDeathMode;  // Issue #827
            if (typeof s.titleArtistMode === 'boolean') chosenTitleArtistMode = s.titleArtistMode;
            chosenTitleArtistRaceMode = raceModeFor(chosenTitleArtistMode, s.titleArtistRaceMode);  // #3557, #3603
            if (typeof s.titleOnlyMode === 'boolean') chosenTitleOnly = s.titleOnlyMode;  // #4293
            chosenTitleOnlyAuto = s.titleOnlyAuto === true;
            chosenTitleChoice = s.titleArtistChoiceMode === true && !chosenTitleArtistRaceMode;  // #4325
            if (Array.isArray(s.selectedPlaylists)) {
                s.selectedPlaylists.forEach((entry) => {
                    const path = typeof entry === 'string' ? entry : entry && entry.path;
                    if (path) chosenPlaylists.add(path);
                });
            }
        }
    } catch (e) { /* private mode or malformed JSON */ }
    _hydrateLevelUpDetails();
    _renderSpeakers();
    _renderProviders();
    _renderPlaylists();
    _renderGameMode();
    _showFrame(start, { instant: true });
}

export function hide({ dismissed } = {}) {
    const root = document.getElementById('wizard-root');
    if (!root) return;
    root.classList.add('hidden');
    root.setAttribute('aria-hidden', 'true');
    document.body.classList.remove('wizard-active');
    _syncBackGuard();  // #3391: closed — Back leaves the admin again
    if (dismissed) {
        try { localStorage.setItem(LS_WIZARD_STATE, 'dismissed'); } catch (e) { /* private mode */ }
    }
    _updatePill();
    // #1940: the home view is already on screen underneath — refresh it, or the
    // user is left looking at the placeholder meta line ("—") instead of the
    // speaker, playlist and mode the next game will use. Only the *completion*
    // path called BeatifyHome.enter() (which refreshes); skipping the wizard
    // went straight to a stale screen.
    try {
        window.BeatifyHome?.refresh?.();
    } catch (e) { /* home view not mounted — nothing to refresh */ }
}

function _updatePill() {
    const pill = document.getElementById('finish-setup-pill');
    if (!pill) return;
    const ls = typeof window !== 'undefined' ? window.localStorage : null;
    if (shouldShowPill(ls)) pill.classList.remove('hidden');
    else pill.classList.add('hidden');
}

async function _advance() {
    // Persist on every advance past the config steps so admin's next read of
    // beatify_game_settings reflects every wizard choice.
    if (currentStep === 2 || currentStep === 3 || currentStep === 4) {
        _persistGameSettings();
    }
    if (currentStep === 4) {
        // Leaving game-mode → fetch capabilities + lights so Step 5 can render details
        if (!cachedCapabilities) cachedCapabilities = await _fetchCapabilities();
        if (cachedCapabilities && cachedCapabilities.has_lights && cachedLights === null) {
            cachedLights = await _fetchLights();
        }
        // #1073: prefetch TTS entities so the picker renders synchronously
        // alongside the lights detail. Cheap call, gated on has_tts.
        if (cachedCapabilities && cachedCapabilities.has_tts && cachedTtsEntities === null) {
            cachedTtsEntities = await _fetchTtsEntities();
        }
        _renderLevelUp();
        _showFrame(5);
        return;
    }
    if (currentStep === 5) {
        _persistLevelUpDetails();
        _renderDoneSummary();
        _showFrame(6);
        return;
    }
    if (currentStep === 6) {
        // "Go to lobby" — mark done, close wizard, flip admin into home-mode
        // (the lobby landing card with Start Game + Edit setup), then refresh status.
        try { localStorage.setItem(LS_WIZARD_STATE, 'done'); } catch (e) { /* private mode */ }
        hide({ dismissed: false });
        // Sync the admin's in-memory game settings from the choices the wizard
        // just persisted (mode, difficulty, bonuses, language, playlists) BEFORE
        // refreshing status + entering home. The admin reads beatify_game_settings
        // only once at page-init, so without this the start-game payload would
        // ignore the wizard's selections (e.g. Title & Artist mode) and run with
        // stale/default values. See window.loadSavedSettings in admin.js (#1180).
        if (typeof window !== 'undefined' && typeof window.loadSavedSettings === 'function') {
            try { await window.loadSavedSettings(); } catch (e) { /* non-fatal */ }
        }
        // #1663: persist the freshly-completed setup server-side so the host is
        // recognised as configured on any other device — even before the first
        // game starts. Best-effort; localStorage still drives this device.
        if (typeof window !== 'undefined' && typeof window.BeatifyPersistSetup === 'function') {
            try { await window.BeatifyPersistSetup({ edited: true }); } catch (e) { /* non-fatal */ }
        }
        if (typeof window !== 'undefined' && typeof window.loadStatus === 'function') {
            window.loadStatus();
        }
        if (typeof window !== 'undefined' && window.BeatifyHome) {
            window.BeatifyHome.enter();
        }
        return;
    }
    _showFrame(currentStep + 1);
}

export async function init(options) {
    if (!_backGuard && typeof window !== 'undefined' && window.history
        && typeof window.addEventListener === 'function') {
        _backGuard = createWizardBackGuard({
            history: window.history,
            isOpen: _wizardOpen,
            getStep: () => currentStep,
            stepBack: () => _showFrame(currentStep - 1),
        });
        window.addEventListener('popstate', _backGuard.onPopState);
    }
    const nextBtn = document.getElementById('wiz-next');
    const backBtn = document.getElementById('wiz-back');
    const skipBtn = document.getElementById('wiz-skip');
    const pill = document.getElementById('finish-setup-pill');

    if (nextBtn) nextBtn.addEventListener('click', _advance);
    if (backBtn) backBtn.addEventListener('click', () => {
        if (currentStep > 1) _showFrame(currentStep - 1);
    });
    if (skipBtn) skipBtn.addEventListener('click', () => hide({ dismissed: true }));
    const reqBtn = document.getElementById('wiz-request-playlist');
    if (reqBtn) reqBtn.addEventListener('click', () => {
        const modal = document.getElementById('request-modal');
        if (modal) {
            modal.classList.remove('hidden');
            document.getElementById('spotify-url-input')?.focus();
        }
    });
    if (pill) pill.addEventListener('click', async () => {
        // Reopen: clear "dismissed" so the wizard can run again, then resume
        try { localStorage.removeItem(LS_WIZARD_STATE); } catch (e) { /* private mode */ }
        cachedStatus = await _fetchStatus();
        show();
    });

    const ls = typeof window !== 'undefined' ? window.localStorage : null;
    // #4036: the saved step stays, so a later load without a party resumes it.
    if (shouldTrigger(ls) && !isPartyUnderWay(options && options.activeGame)) {
        show();
    } else {
        _updatePill();
    }
}

// Expose globally so admin.js (not an ES module) can call BeatifyWizard.init()
if (typeof window !== 'undefined') {
    window.BeatifyWizard = { init, show, hide, refreshPlaylistHub };
}
