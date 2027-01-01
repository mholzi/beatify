/**
 * Beatify Admin Page
 * Vanilla JS - no frameworks
 *
 * #1279 Schritt 2/6: admin.js is now an ES module (`<script type="module">`).
 * Pure helpers live in ./admin/util.js. Token helpers read the live
 * `adminState.currentGame` via a resolver registered once at module init.
 *
 * #2637: this file used to publish 14 names on `window` and the extracted
 * sections called back through six of them. Six were dead, one was a section's
 * own export routed out and back, one was never defined by anyone, and the two
 * config getters belonged to classic scripts that are now bundle modules. The
 * six that remain are listed in full below, next to the shim block they
 * replaced; all six cross to a separate entry point, none of them to a sibling
 * module.
 */

// #1279 Schritt 5/6: centralized mutable setup-/game-state. Previously the ~24
// setup `let`s (incl. `currentGame`) lived as top-level bindings here. They are
// now a single shared `adminState` object exported from ./admin/state.js so the
// (read-only live-binding) module boundary doesn't block cross-module writes —
// the enabler for the deferred setup-section split (step 4b). Reads are
// `adminState.x`, writes `adminState.x = …`. Pure infra handles (timers,
// wake-lock, `_homeStartBtnHTML`, `rematchInProgress`) stay as admin.js `let`s.
import { getLibraryConfig } from './admin/sections/library.js';
import './admin/sections/library-fix.js';
import { adminState } from './admin/state.js';

// #1279 step 4b: shared constants (localStorage keys) extracted so both this
// core and the setup-section modules import the same literals.
import { STORAGE_LAST_PLAYER, STORAGE_GAME_SETTINGS } from './admin/constants.js';
// #2626/#2627: the values that must match the server. One mirror of const.py
// for the whole frontend — see js/game-constants.js.
import { MAX_NAME_LENGTH, normalizeSampleDuration } from './game-constants.js';
// #1927: reconcile the server-side setup blob with this browser's localStorage
// so a stale local speaker can no longer outlive a newer pick from another device.
import { reconcileSavedSetup, speakerLabelFor, roomCardFailure } from './admin/setup-sync.js';
// #1402 B7: consolidated modal Escape-close registry (replaces 3 duplicate
// document keydown listeners; adds Escape to the reset + request modals).
import { registerModalClose, setupModalEscapeHandler } from './admin/modal-escape.js';
import { setupRoundSettings, renderRoundSettings, closeRoundSettings } from './round-settings.js';
// #3059: the pending "join once the socket opens" wait, cancellable by the modal.
import { startJoinWait, cancelJoinWait } from './admin/join-wait.js';
// #3391: the refused-name mark, shared with the guest join form.
import { markNameRejected, clearNameRejected } from './name-field.js';
// #2646: the "End round N" card Next opens while a round is still running, the
// ask/no-ask rule behind it, and the reveal's "does not count" banner. Shared
// with the phone (player-game.js / player-reveal.js) so the wording and the
// rule cannot drift apart between the two host surfaces.
import {
    noteRoundState, shouldAskBeforeEnding, askBeforeEndingRound as askRoundEnd, makeRoundEndT, renderVoidedBanner,
    closeRoundEndChoice
} from './round-end-choice.js';
// #1715: in-flight guard for in-game Next/Skip/Stop/Volume controls (debounce
// double-taps that would otherwise skip a whole round).
import { createControlGuard } from './admin/control-guard.js';
import { createSongNotice } from './admin/song-notice.js';
// GitHub star hint under "Start New Game" on the host end screen.
import { updateStarHint, setupStarHint } from './admin/star-hint.js';
// #3800: the ⋯ menu in the header (Stats, Install app, End game, Reset).
import { setupHostMenu } from './admin/host-menu.js';
// #3947: the host controls the phone had and this page did not — close calls
// on the reveal, party lights while a round runs ...
import {
    renderAdminCloseCalls, setupAdminCloseCalls, renderAdminPartyLights, setupAdminPartyLights
} from './admin/sections/host-controls.js';
// ... and the end screen's "What's next?" picker, the phone's own module.
import {
    setGoButtonId, bindSearchInput, loadNextPlaylists, invalidateNextPlaylists,
    selectedPlaylists, markGoButtonBusy, resetGoButton, releaseGoButtonOnError
} from './player-next-playlist.js';

// #2645: the host's pause and its announcement — shared with the player page's
// drawer so a reason added once shows up on every surface.
import {
    HOST_PAUSE_GENERIC, HOST_PAUSE_TILES, isHostPause, hostPauseAnnouncement
} from './host-pause.js';

// #1663 item 1: non-blocking notices replace the old blocking alert(). Transient
// notices → neon top-toast; setup/validation errors → inline panel-banner docked
// above the home Start button.
import { showToast, showBanner, clearBanner } from './notify.js';

import {
    setCurrentGameResolver,
    _getAdminToken,
    _setAdminToken,
    escapeHtml,
    errorHeadlineAndDetail,
    speakerRejectedText,
    acquireWakeLockFirst,
    applyStoredGameSettings,
    roundDurationLabel,
    activeSampleDuration,
    adminHasVisibleView,
    createRenderCoalescer,
    adminStateEqual,
    bannerAnchorFor,
    tr,
    buildHomeMeta,
    lobbyPlaylistPaths,
    adminJoinNameValid,
    isLibrarySong,
    openSetupStepOne,
    createLobbyFreshness,
} from './admin/util.js';

// #1279 Schritt 3/6: REST/WS hub layer. The admin WS connection lifecycle +
// message dispatch live in ./admin/api.js; admin.js keeps the view/game-state
// code and registers its callbacks + state setters once via initAdminApi()
// (below, after the state declarations). The ~18 sites that used to poke
// `adminWs` directly now call the exported accessors.
import {
    initAdminApi,
    connectAdminWebSocket,
    sendAdminCommand,
    isAdminWsOpen,
    sendAdminWs,
    closeAdminWs,
    resetReconnectAttempts,
} from './admin/api.js';
// Play without a speaker: this phone as the speaker (30-second previews).
import { createPhonePlayback } from './admin/browser-playback.js';

// #1279 Schritt 4/6: pure spectator-view render helpers. These are fully
// data-in / DOM-out (no admin-private state, no cross-refs) so they lift out
// cleanly into a unit-testable module. No window shims needed: every caller is
// inside admin.js (verified) and none of these were ever global.
import {
    renderAdminSubmissionDots,
    renderAdminLeaderboard,
    renderAdminResultCards,
    adminMyAccuracyText,
    taGuessText,
    renderAdminChallengeOptions,
    buildHomePlayerTiles,
    buildHomePlayerCount,
    buildHomeAwayList,
    _providerDisplayName,
} from './admin/sections/render-helpers.js';

// #1279 Schritt 4b/6: the four setup-sections (playlists, media-players,
// game-settings) now share the centralized `adminState` object (step 5), so
// they lift out into their own ES modules and read/write state directly — no DI
// closures. The start-game/lobby core (startGame, loadStatus, BeatifyHome) stays
// here and imports the section functions it drives. Circular-import-safe: every
// cross-module call is event/runtime-driven, none run at module init.
//
// playlists.js: list render + selection + tag-filter, plus the shared
// selection-summary / start-button-validation helpers. The intra-section
// callees (handlePlaylistToggle, filter-bar render, etc.) are wired up inside
// the module; admin.js core only drives the entry points below. Since #2637 it
// also wires its own "clear the filters" buttons, so nothing of it has to be
// held on `window` by this file.
import {
    renderPlaylists,
    updateStartButtonState,
} from './admin/sections/playlists.js';

// mix.js (#1538): Smart Playlist Mixer "Mix" tab. initMixTab() is wired once at
// admin init with the core startGame injected (the mixer reuses the validated
// start-game path); renderMixChipCloud() is re-run after each playlist (re)load
// so the chip-cloud reflects the live catalogue.
import {
    initMixTab,
    renderMixChipCloud,
} from './admin/sections/mix.js';

// media-players.js: speaker list render + radio-selection + platform-capability
// gate (updateProviderOptions toggles the music-service provider chips).
// #2637: the no-players empty state's Refresh button used to be an inline
// onclick="loadStatus()" resolved through a window shim; it now runs on the
// `refreshStatus` handed to initMediaPlayers() at init. admin.js core drives
// renderMediaPlayers (from loadStatus) + handleMediaPlayerSelect (from
// BeatifyHome.hydrateFromStorage); the rest are intra-section.
import {
    initMediaPlayers,
    renderMediaPlayers,
    handleMediaPlayerSelect,
    postLobbyUpdate,
} from './admin/sections/media-players.js';

// game-settings.js: chip/toggle wiring (language, timer, difficulty, bonus
// flags + the music-service provider chips), the localStorage load/save
// round-trip, the summary badge, and the Title&Artist-mode UI sync. admin.js
// core calls setupGameSettings(opts) + loadSavedSettings() at init; the rest
// are intra-section. #2679: the opts bag exists because the Crate Digger panel
// this section mounts saves playlists and has to refresh the list.
// `loadSavedSettings` is shimmed onto window below for wizard.js.
import {
    setupGameSettings,
    loadSavedSettings,
} from './admin/sections/game-settings.js';

// #1589 (continuation of #1279 step 4b): two fully self-contained "modal
// wiring" slices lifted out of the admin.js god file with no behavior change.
// qr-modal.js: the tap-to-enlarge join-QR modal. admin.js init calls
// setupQRModal() once; the home-view handlers call openQRModal() (still behind
// their `typeof openQRModal === 'function'` guards). closeQRModal is internal.
// #2621 added the in-game triggers: setupInviteTriggers() wires the PLAYING and
// REVEAL header buttons to the same modal, syncInviteTriggers() hides them
// while no join URL is cached.
import {
    openQRModal,
    setupQRModal,
    setupInviteTriggers,
    syncInviteTriggers,
} from './admin/sections/qr-modal.js';
// force-reset.js: the emergency #777 recovery modal (no admin token needed).
// Only setupResetModal() crosses the module boundary (admin.js init); show/
// close/confirm are wired internally.
import {
    setupResetModal,
} from './admin/sections/force-reset.js';

// #2637: the TTS + party-lights setup sections. Both used to be classic
// <script> tags at the very bottom of admin.html that published their config
// getter on `window` for this file to read back when a game starts. That
// handshake depended on the order of two script tags and on nothing at all
// verifying it — the #1263 failure mode. They are ES modules now, so the
// start-game payload is built from real imports and `npm run build:check`
// covers their source.
import { initTtsSettings, ttsConfig } from './tts-settings.js';
import { initPartyLights, partyLightsConfig, refreshPartyLightsLabels } from './party-lights.js';

// #2680: the first-run wizard and the playlist hub it mounts are part of this
// bundle now. They used to be their own `<script type="module">` tags in
// admin.html while wizard.js also `import`ed ./admin/sections/library.js — a
// file this bundle inlines. The page therefore evaluated library.js (and
// library-ai.js, admin/state.js, game-constants.js, providers.generated.js)
// twice, as two module instances with two separate sets of module-level state,
// and whichever instance a call path reached was the state it saw. A file may
// be a bundle input OR its own entry point, never both; wizard.js is now the
// former, and playlist-hub.js comes with it because wizard.js imports it.
//
// Imported for its side effect only. wizard.js publishes `window.BeatifyWizard`
// and reads `window.loadStatus` / `loadSavedSettings` / `BeatifyHome` /
// `BeatifyPersistSetup` back off this file — a genuine mutual dependency, so
// `window` stays as the cycle-breaker rather than becoming a circular import.
// What changed is that there is exactly one copy of each module now.
import './wizard.js';

// #3236: update-lobby accepts a speaker switch in these phases besides LOBBY.
const SPEAKER_BANNER_GAME_PHASES = ['PLAYING', 'REVEAL'];
const INGAME_SPEAKER_BANNER_ID = 'ingame-speaker-banner';

// Token helpers in util.js need the live `currentGame`. The resolver reads it
// off the shared `adminState` object (#1279 step 5), so it stays in sync across
// every `adminState.currentGame = …` without touching each assignment site.
setCurrentGameResolver(() => adminState.currentGame);

// #2637: the six helper shims that used to sit here (escapeHtml,
// groupPlayersByPlatform, buildRequestRowHtml, _getAdminToken, _setAdminToken,
// _adminHeaders) are gone. The comment claimed party-lights.js and
// tts-settings.js read them by name; neither ever did — party-lights.js carries
// its own escapeHtml (party-lights.js:7) and no file in www/ reads any of the
// six off `window`. They were dead weight that made admin.js look like a
// dependency of scripts that do not depend on it.
//
// What this file still publishes on `window`, and why — the whole list, so the
// next person does not have to grep for it:
//
//   window.loadStatus                 ← wizard.js (refresh after the wizard finishes)
//   window.loadSavedSettings          ← wizard.js (re-read the settings it just wrote)
//   window.BeatifyHome                ← wizard.js (enter/refresh the home view)
//   window.BeatifyPersistSetup        ← wizard.js (publish the host's picks)
//   window.BeatifyNoteLocalSetupWrite ← wizard.js (stamp a local-only setup write)
//   window.BEATIFY_VERSION            ← playlist-requests.js (version gate)
//
// `window.BEATIFY_VERSION` crosses from this bundle to `playlist-requests.min.js`,
// a classic `<script>` that cannot import from admin.min.js — an import would
// fetch a second copy of the module with its own state. That is a boundary
// between entry points, not the cycle #2637 was about.
//
// The five wizard.js names are a different case since #2680: wizard.js is a
// module of this bundle now, so it *could* import them — but this file imports
// wizard.js in turn, so a direct import would close a cycle. `window` stays as
// the cycle-breaker; what it no longer papers over is a second copy of the
// module graph.
// Every read above is event-driven (after DOMContentLoaded, or on a click), so
// the assignment has always happened first.
//
// Two modules under `./admin/` do read one of these after all (#2712), which
// this comment used to deny: `admin/sections/mix.js` reads `BeatifyHome` and
// `admin/sections/media-players.js` reads `BeatifyPersistSetup`. Both write
// `globalThis.` rather than `window.`, and that is the only reason #2637's
// sentinel — a Proxy around `window` — does not refuse them. Both should take
// the dependency as a parameter the way `initMixTab({ startGame, refreshStatus })`
// already does; neither is pinned by #2637 today.
//
// What IS pinned, on every run: `__tests__/admin-window-contract-2712.test.js`
// derives both ends of every `window` handshake from the tree — the page's
// `<script>` list, esbuild's metafile, an acorn parse of each file — and fails
// when a name appears, disappears or changes ends. Every read on the far side
// is guarded with `typeof … === 'function'` or `?.()`, so without that check a
// name that goes missing does not throw; it just stops happening (#2679). The
// table there carries a verdict per handshake and cannot go stale the way the
// list above has, more than once.

// Screen Wake Lock (#622, #1122)
// Layer 1: navigator.wakeLock — Safari ≥16.4, Chrome, Edge, Firefox.
// Layer 2: NoSleep.js silent-video fallback — iOS HA Companion WKWebView,
//          older Safari, anywhere Layer 1 is unavailable or rejected.
// NoSleep dependency loaded via /beatify/static/js/vendor/no-sleep.min.js
// in admin.html before this script runs.
var _wakeLock = null;
var _noSleep = null;
var _noSleepActive = false;

function _ensureNoSleep() {
    if (_noSleep) return _noSleep;
    if (typeof window !== 'undefined' && typeof window.NoSleep === 'function') {
        try { _noSleep = new window.NoSleep(); } catch (err) {
            console.debug('[BeatifyWakeLock] NoSleep instantiation failed:', err);
        }
    }
    return _noSleep;
}

async function _requestWakeLock() {
    if ('wakeLock' in navigator) {
        try {
            _wakeLock = await navigator.wakeLock.request('screen');
            _wakeLock.addEventListener('release', function() {
                console.debug('[BeatifyWakeLock] Layer 1 released by browser');
                _wakeLock = null;
            });
            console.debug('[BeatifyWakeLock] Layer 1 (native wakeLock) acquired');
            return;
        } catch (err) {
            console.debug('[BeatifyWakeLock] Layer 1 request failed:', err, '— trying Layer 2');
        }
    } else {
        console.debug('[BeatifyWakeLock] Layer 1 unavailable — using Layer 2');
    }
    var ns = _ensureNoSleep();
    if (!ns) {
        console.debug('[BeatifyWakeLock] Layer 2 unavailable (NoSleep vendor not loaded)');
        return;
    }
    if (_noSleepActive) return;
    try {
        var p = ns.enable();
        _noSleepActive = true;
        if (p && typeof p.catch === 'function') {
            p.catch(function(err) {
                console.debug('[BeatifyWakeLock] Layer 2 enable promise rejected:', err);
            });
        }
        console.debug('[BeatifyWakeLock] Layer 2 (NoSleep video) enabled');
    } catch (err) {
        console.debug('[BeatifyWakeLock] Layer 2 enable failed:', err);
        _noSleepActive = false;
    }
}

function _releaseWakeLock() {
    if (_wakeLock) {
        try { _wakeLock.release(); } catch (e) { /* may already be released */ }
        _wakeLock = null;
    }
    if (_noSleepActive && _noSleep) {
        try { _noSleep.disable(); } catch (e) { /* defensive */ }
        _noSleepActive = false;
        console.debug('[BeatifyWakeLock] Layer 2 (NoSleep) disabled');
    }
}

// #647: Re-acquire wake lock when admin tab becomes visible during an active game
// #648: Reconnect admin WS on tab return (e.g. after screen sleep)
document.addEventListener('visibilitychange', function() {
    if (document.visibilityState === 'visible' && adminState.currentGame && adminState.currentGame.phase !== 'END') {
        _requestWakeLock();
        // Reconnect WS if it died while tab was hidden
        if (!isAdminWsOpen()) {
            resetReconnectAttempts(); // reset backoff on user-initiated return
            connectAdminWebSocket();
        }
    }
});

// Module-level state
// #1279 step 5: the setup-/game-state (playlists, media-player, game settings,
// bonus flags, view, currentGame, lobby/admin-as-player) now lives in the shared
// `adminState` object (./admin/state.js) — see the import at the top. Only the
// admin-private infra handles below stay as plain `let`s (timers, the
// "Start game" button HTML stash); they never cross a module boundary.

// Lobby polling timer handle (Story 16.8)
let lobbyPollingInterval = null;

// #1927: epoch ms of the last setup change made ON THIS DEVICE (set by
// persistSetupToServer). loadStatus() uses it to tell "my pick is newer than
// the snapshot I am holding" from "the server knows something I don't" —
// both timestamps come from this browser's clock, so no cross-machine
// clock comparison is involved.
let localSetupWriteAt = 0;

// #949: the home "Start game" button's pre-"Starting…" HTML, stashed so a WS
// start-failure error (MEDIA_PLAYER_UNAVAILABLE etc.) can un-stick the button.
let _homeStartBtnHTML = null;
let countdownInterval = null;

// #1279 step 3: register admin.js's live state readers, setters and view
// callbacks with the WS hub (./admin/api.js). Same DI pattern as the step-2
// `setCurrentGameResolver`: the hub never owns admin's mutable state — it reads
// it through these closures and writes via the setters. Functions referenced
// here (handleAdminStateUpdate, startLobbyPolling, …) are declared later but
// are only ever *invoked* at runtime, so hoisting makes this init-safe.
// Play without a speaker: plays the previews on this page when the host
// picked "This phone". Wakes the audio inside the host's taps (the one on
// "Start game" included), so the phone needs no extra "Sound on" step.
const phonePlayback = createPhonePlayback({
    send: (frame) => sendAdminWs(frame),
    getSelectedEntityId: () => adminState.selectedMediaPlayer?.entityId || null,
    lib: (typeof window !== 'undefined' && window.BeatifyBrowserAudio) || null,
});
if (typeof document !== 'undefined') phonePlayback.armUnlockOnTap(document);

initAdminApi({
    onPlaybackFrame: (data) => phonePlayback.handle(data),
    onAdminConnected: () => { phonePlayback.onConnected(); },
    // #3796: say what the room already hears.
    onSongStartNotice: (mode) => _songNotice.showStart(mode),
    onSongStopped: () => _songNotice.showStopped(),
    // #3843: same landing as a successful REST end-game.
    onGameEnded: () => { adminState.cachedQRUrl = null; showSetupView(); },
    // #3947: a refused rematch (e.g. nothing playable in the picked playlist).
    onRematchError: (msg) => {
        rematchInProgress = false;
        releaseGoButtonOnError();
        showError(msg || tr('admin.startRematchFailed', 'Failed to start rematch'));
    },
    debug: (...args) => debug(...args),
    getCurrentGame: () => adminState.currentGame,
    getCurrentView: () => adminState.currentView,
    getAdminPlayerName: () => adminState.adminPlayerName,
    setIsPlaying: (v) => { adminState.isPlaying = v; },
    setAdminPlayerName: (v) => { adminState.adminPlayerName = v; },
    setAdminSessionId: (v) => { adminState.adminSessionId = v; },
    handleAdminStateUpdate: (data) => handleAdminStateUpdate(data),
    // #3370: after a reconnect this page did not watch the reveal begin.
    onSocketClosed: () => { if (_adminMotionGate) _adminMotionGate.reset(); },
    startLobbyPolling: () => startLobbyPolling(),
    stopLobbyPolling: () => stopLobbyPolling(),
    showError: (msg) => showError(msg),
    showSpeakerSetupError: (msg) => showSpeakerSetupError(msg),
    // #2718: a rejected kick_player. The server's `message` is hard English
    // ("Cannot remove a connected player"), so the host gets the translated
    // line instead and the raw text only goes to the console.
    showKickError: (name, code, message) => {
        console.warn('[Admin WS] kick_player rejected:', code, message);
        showError(tr(
            'admin.kickPlayerFailed',
            "Couldn't remove {name} — they may be back online. Try again in a moment.",
            { name: name || '' },
        ));
    },
    resetHomeStartButton: () => resetHomeStartButton(),
    showJoinRejected: (name, message) => showAdminJoinRejected(name, message),
});
// #1048: REVEAL auto-advance countdown on the sticky Next button
let revealAdvanceInterval = null;
let revealAdvanceOrigIcon = null;

// #2718: teardown of the currently open remove-player modal (null when closed).
// The modal is opened per tile with one-shot listeners, so both the Escape
// registry and a second tap have to reach THAT open instance's close().
let _kickModalClose = null;

// LocalStorage keys + PLATFORM_LABELS now live in ./admin/constants.js (#1279
// step 4b) so the setup-section modules and this core share the same literals.
// STORAGE keys are still read here (BeatifyHome hydrate, force-reset cleanup);
// PLATFORM_LABELS moved entirely into media-players.js with its renderer.

// Setup sections to hide/show as a group.
// #1138 cleanup: 'my-requests' + 'ha-entities' removed — those legacy flat
// sections were deleted from admin.html (dead UI hidden under body.home-mode).
const setupSections = ['media-players', 'music-service', 'playlists', 'game-settings', 'admin-actions', 'party-lights', 'tts-settings'];

// Alias BeatifyUtils for convenience
const utils = window.BeatifyUtils || {};
const debug = utils.debug || function() {};

document.addEventListener('DOMContentLoaded', async () => {
    // #998: the admin console requires a logged-in Home Assistant user.
    // If not authenticated this redirects to HA login and never resolves,
    // so nothing below runs for an unauthenticated visitor.
    if (!await BeatifyAuth.init({ requireAuth: true })) return;

    // Both settings panels fetch protected data during initialization.
    initTtsSettings();
    initPartyLights();

    // Initialize i18n based on browser language (Story 12.4)
    // Guard clause: wait for BeatifyI18n in case fallback script is loading
    const i18nAvailable = await utils.waitForI18n();
    if (!i18nAvailable) {
        console.error('[Beatify] BeatifyI18n module failed to load - UI will use fallback text');
    } else {
        await BeatifyI18n.init();
        BeatifyI18n.initPageTranslations();
        // #2704: the party-lights labels are composed in JS and were painted
        // before the locale finished loading, so initPageTranslations cannot
        // reach them.
        refreshPartyLightsLabels();
        adminState.selectedLanguage = BeatifyI18n.getLanguage();
    }
    // Set initial language chip active state
    document.querySelectorAll('.chip[data-lang]').forEach(c => {
        const active = c.dataset.lang === adminState.selectedLanguage;
        c.classList.toggle('chip--active', active);
        c.setAttribute('aria-pressed', active ? 'true' : 'false');
    });

    // #1941: seed the server-side setup BEFORE the wizard decides whether to
    // open. `shouldTrigger()` reads localStorage, and until now that read
    // happened here — while the seed only landed later, inside loadStatus().
    // A browser opening Beatify for the first time therefore got the wizard
    // even on a fully configured instance, and once open the wizard persisted
    // its own state, so it kept coming back on every later load. One extra
    // fetch of an endpoint the wizard hits anyway is a cheap price for the
    // decision being made on the real state.
    let seedActiveGame = null;  // #4036
    try {
        const seedResp = await BeatifyAuth.fetch('/beatify/api/status');
        if (seedResp.ok) {
            const seedStatus = await seedResp.json();
            adminState.setupComplete = seedStatus.setup_complete === true;
            seedActiveGame = seedStatus.active_game;
            reconcileSavedSetup(seedStatus.saved_setup, globalThis.localStorage);
        }
    } catch (e) {
        // Offline or the endpoint is down: fall through with whatever this
        // device already knows. The wizard then behaves exactly as before.
        console.warn('[Beatify] setup seed before wizard failed:', e);
    }

    // First-run wizard — initializes after i18n is ready (DESIGN.md ## Patterns)
    if (window.BeatifyWizard && typeof window.BeatifyWizard.init === 'function') {
        try { await window.BeatifyWizard.init({ activeGame: seedActiveGame }); } catch (e) { console.warn('[Beatify] wizard init failed:', e); }
    }

    // Expose loadStatus so wizard.js can ask admin to refresh after completion
    window.loadStatus = loadStatus;
    // Expose loadSavedSettings so wizard.js can re-sync the admin's in-memory game
    // settings (mode, difficulty, bonuses, language, playlists) from localStorage
    // after the wizard persists them. The admin only reads beatify_game_settings
    // once at page-init — without this refresh, start-game keeps the stale values
    // and ignores the wizard's choices, e.g. Title & Artist mode (#1180).
    window.loadSavedSettings = loadSavedSettings;

    // Home view — shown when setup is complete and no game is active (post-wizard landing)
    window.BeatifyHome = {
        enter() {
            document.body.classList.add('home-mode');
            // #3277: startGameplay() leaves the button disabled on "Starting..."
            // on the WS path (the home view just hides). A rematch brings the
            // home view back with that stale state, so restore it here.
            resetHomeStartButton();
            const v = document.getElementById('home-view');
            if (v) v.classList.remove('hidden');
            this.refresh();
            // Two paths: configured user → auto-create LOBBY + show QR. Unconfigured
            // user → show the setup prompt hero and wait for them to tap Start setup.
            if (this.isConfigured()) {
                this.setMode('configured');
                // The wizard writes selections to localStorage but never touches the
                // legacy admin globals (adminState.selectedMediaPlayer / adminState.selectedPlaylists).
                // Hydrate them so startGame() has the data it needs to POST.
                this.hydrateFromStorage();
                if (adminState.currentGame && adminState.currentGame.phase === 'LOBBY' && adminState.currentGame.join_url) {
                    this.renderSession(adminState.currentGame);
                } else {
                    this.startSession();
                }
            } else {
                this.setMode('setup');
            }
        },
        // Bridge: read wizard-saved settings from localStorage into admin's module
        // globals. Safe to call repeatedly; only fills gaps left by the legacy
        // click-driven setup flow.
        hydrateFromStorage() {
            try {
                const lastPlayerId = localStorage.getItem(STORAGE_LAST_PLAYER);
                if (lastPlayerId && (!adminState.selectedMediaPlayer || !adminState.selectedMediaPlayer.entityId)) {
                    const radio = document.querySelector(
                        `.media-player-radio[data-entity-id="${CSS.escape(lastPlayerId)}"]`
                    );
                    if (radio) {
                        radio.checked = true;
                        handleMediaPlayerSelect(radio, true);
                    } else {
                        // Players list not rendered yet — populate a minimal stub
                        // so startGame() has an entityId. Capability flags default
                        // to false; backend will validate.
                        adminState.selectedMediaPlayer = { entityId: lastPlayerId, state: 'unknown', platform: 'unknown' };
                    }
                }
                const raw = localStorage.getItem(STORAGE_GAME_SETTINGS);
                if (raw) {
                    const s = JSON.parse(raw);
                    // Single source of truth for the settings→adminState mapping
                    // (incl. title_artist_mode — its omission here shipped "name
                    // the song" as a year game, #1180). Playlists stay inline
                    // below since they need adminState.playlistData.
                    applyStoredGameSettings(adminState, s);
                    const wizPaths = Array.isArray(s.selectedPlaylists)
                        ? s.selectedPlaylists.map((p) => (typeof p === 'string' ? p : p.path)).filter(Boolean)
                        : [];
                    if (wizPaths.length && adminState.selectedPlaylists.length === 0) {
                        adminState.selectedPlaylists = wizPaths.map((path) => {
                            const meta = (adminState.playlistData || []).find((d) => d.path === path);
                            return { path, songCount: (meta && (meta.song_count || meta.songCount)) || 0 };
                        });
                    }
                }
            } catch (e) { console.warn('[Beatify] hydrateFromStorage failed:', e); }
        },
        // Swap the hero card + CTA bar contents based on whether the user has completed setup.
        setMode(mode) {
            const configured = mode === 'configured';
            document.getElementById('home-hero-configured')?.classList.toggle('hidden', !configured);
            document.getElementById('home-hero-setup')?.classList.toggle('hidden', configured);
            // Configured-mode CTAs
            document.getElementById('home-edit-setup')?.classList.toggle('hidden', !configured);
            document.getElementById('home-start-game')?.classList.toggle('hidden', !configured);
            // Unconfigured-mode CTA
            document.getElementById('home-start-setup')?.classList.toggle('hidden', configured);
            // Utility row — hide everything when unconfigured (no session, no QR, no lobby)
            if (!configured) {
                document.getElementById('home-dashboard-url')?.classList.add('hidden');
                document.getElementById('home-join-player')?.classList.add('hidden');
                document.getElementById('home-end-game')?.classList.add('hidden');
                // Meta + players are hidden too — no game state to summarize
                const meta = document.getElementById('home-meta');
                if (meta) meta.textContent = '';
                const players = document.getElementById('home-players');
                if (players) players.innerHTML = '';
            }
        },
        async startSession() {
            const loading = document.getElementById('home-qr-loading');
            const startBtn = document.getElementById('home-start-game');
            if (loading) {
                // #3396: a retry after a failed create starts from the plain
                // "Creating room…" line again, not the error text.
                loading.textContent = tr('admin.home.qrLoading', 'Creating room…');
                loading.setAttribute('data-i18n', 'admin.home.qrLoading');
                loading.removeAttribute('role');
                loading.removeAttribute('tabindex');
                loading.classList.remove('hidden');
            }
            // #3396: no room yet, nothing to start.
            if (startBtn) startBtn.disabled = true;
            adminState._createFailure = null;
            try {
                // Guard: startGame() reads adminState.selectedPlaylists/adminState.selectedMediaPlayer from module globals.
                // Those globals are populated by loadStatus() on page load, which runs before enter().
                await startGame();
            } catch (err) {
                console.warn('[Beatify] Home auto-start failed:', err);
            }
            this.settleRoomCard();
        },
        // #3396: startGame() has settled. If no room came out of it, the card
        // must not keep saying "Creating room…" with Start enabled.
        settleRoomCard() {
            const outcome = roomCardFailure(
                adminState.currentGame, !!adminState._startInFlight, adminState._createFailure);
            if (outcome === 'none') return;
            const loading = document.getElementById('home-qr-loading');
            const startBtn = document.getElementById('home-start-game');
            if (outcome === 'rejected') {
                // The server's reason is on screen as the setup banner; Start
                // stays usable as the retry.
                if (loading) loading.classList.add('hidden');
                if (startBtn) startBtn.disabled = false;
                return;
            }
            if (startBtn) startBtn.disabled = true;
            if (!loading) return;
            loading.textContent = tr('errors.networkRetry', 'Network error. Please try again.');
            loading.removeAttribute('data-i18n');
            loading.setAttribute('role', 'button');
            loading.setAttribute('tabindex', '0');
            loading.classList.remove('hidden');
            if (!loading.dataset.retryBound) {
                loading.dataset.retryBound = '1';
                const retry = () => {
                    if (loading.getAttribute('role') === 'button') window.BeatifyHome.startSession();
                };
                loading.addEventListener('click', retry);
                loading.addEventListener('keydown', (e) => {
                    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); retry(); }
                });
            }
        },
        renderSession(gameData) {
            const loading = document.getElementById('home-qr-loading');
            if (loading) loading.classList.add('hidden');
            // #3396: a room exists, Start is meaningful again.
            adminState._createFailure = null;
            const startNow = document.getElementById('home-start-game');
            if (startNow) startNow.disabled = false;

            // Render the actual QR using the shared QRCode library.
            const qrContainer = document.getElementById('home-qr-code');
            if (qrContainer && gameData.join_url && typeof QRCode !== 'undefined') {
                if (qrContainer.dataset.url !== gameData.join_url) {
                    qrContainer.innerHTML = '';
                    new QRCode(qrContainer, {
                        text: gameData.join_url,
                        width: 180,
                        height: 180,
                        colorDark: '#0a0a12',
                        colorLight: '#ffffff',
                        correctLevel: QRCode.CorrectLevel.M,
                    });
                    qrContainer.dataset.url = gameData.join_url;
                    qrContainer.setAttribute('role', 'button');
                    qrContainer.setAttribute('tabindex', '0');
                    qrContainer.style.cursor = 'pointer';
                }
                // Share the cached URL with the existing openQRModal() so tap-to-enlarge works
                adminState.cachedQRUrl = gameData.join_url;
            }
            // "Open TV Dashboard" link — point at the spectator dashboard.
            // Prefer a server-provided URL; otherwise derive it from join_url:
            // the dashboard lives at /beatify/dashboard on the same host and
            // needs no game parameter (it observes whatever game is live).
            const castEl = document.getElementById('home-dashboard-url');
            if (castEl) {
                let dashboardUrl = gameData.dashboard_url;
                if (!dashboardUrl && gameData.join_url) {
                    dashboardUrl =
                        gameData.join_url.split('/beatify/play')[0] +
                        '/beatify/dashboard';
                }
                if (dashboardUrl) {
                    castEl.href = dashboardUrl;
                    castEl.classList.remove('hidden');
                } else {
                    castEl.classList.add('hidden');
                }
            }

            // End game is hidden while the game hasn't started (LOBBY) — ending a
            // lobby that nobody has joined is not a meaningful admin action. We only
            // want it for the rare case where admin lands on home-view while a
            // PLAYING session is already in flight (e.g. after a reload).
            const hasLobby = gameData.phase === 'LOBBY' && !!gameData.join_url;
            const isPlayingPhase = gameData.phase && gameData.phase !== 'LOBBY' && gameData.phase !== 'END';
            document.getElementById('home-end-game')?.classList.toggle('hidden', !isPlayingPhase);

            // Join-as-player: prominent next step — shown until the admin has
            // joined THIS game. Visibility is driven purely by authoritative
            // state: the current game's player list (adminInPlayers) and the
            // live adminState.isPlaying flag.
            //
            // It used to also consult sessionStorage 'beatify_admin_name', but
            // that marker is set on the admin's first-ever join and never
            // cleared per game — so once the host had joined any game, the
            // button vanished for every later game in the same tab, even a
            // brand-new empty lobby they had not joined. adminInPlayers already
            // answers "did the admin join THIS game" from the server's list.
            const adminInPlayers = (gameData.players || []).some((p) => p.is_admin);
            const canJoin = hasLobby && !adminInPlayers && !adminState.isPlaying;
            // #3800: Join stays secondary; Start game is always the one pink button.
            document.getElementById('home-join-player')?.classList.toggle('hidden', !canJoin);

            this.renderPlayers(gameData.players || []);
        },
        renderPlayers(players) {
            const el = document.getElementById('home-players');
            if (!el) return;
            if (!players.length) {
                // #815: was hard-coded English; now i18n with English fallback.
                const waitingText = (window.BeatifyI18n && BeatifyI18n.t('admin.home.waitingForGuests')) || 'Waiting for guests…';
                el.innerHTML = '<div class="home-players-waiting">' + waitingText + '</div>';
                // #3854: an emptied lobby has nobody left to learn the rules; clear the stale banner.
                document.getElementById('home-learning-warning')?.classList.add('hidden');
                return;
            }
            // Jackbox-style tile grid. Host always wears the pink-primary
            // variant with a 👑 crown badge; guests cycle through the brand
            // neon palette (cyan → green → orange → dim-cyan, then wrap)
            // so each player reads distinctly in a mixed lobby. The onboarding
            // v2 gate (dashed outline + TOUR badge until `onboarded: true`)
            // rides along in buildHomePlayerTiles — pure, so every tile state
            // is unit-tested.
            //
            // #2718 (variant C): the grid answers ONE question — who is
            // playing. Away guests leave it and gather in the list below, each
            // row carrying how long they have been gone, because that is the
            // number the host actually decides on. The count line appears only
            // while somebody is away, i.e. only while the grid alone would
            // undercount the room.
            el.innerHTML = buildHomePlayerCount(players)
                + buildHomePlayerTiles(players)
                + buildHomeAwayList(players);
            // #2718: only the away rows carry a button, and it only opens the
            // confirm card — a misplaced tap on a phone in a dark room must not
            // silently drop a player. Listeners go on freshly written nodes, so
            // no removal bookkeeping is needed: the innerHTML above dropped the
            // previous ones with their elements.
            el.querySelectorAll('.home-away-remove').forEach((btn) => {
                btn.addEventListener('click', () => {
                    confirmKickPlayer(btn.dataset.player);
                });
            });

            // Warning banner above the Start button when any non-admin player is still LEARNING.
            const learning = players.filter((p) => !p.is_admin && p.onboarded === false);
            const warningEl = document.getElementById('home-learning-warning');
            if (warningEl) {
                if (learning.length > 0) {
                    const count = learning.length;
                    const key = count === 1
                        ? 'onboarding.learningWarning'
                        : 'onboarding.learningWarningPlural';
                    const fallback = count === 1
                        ? `⚠️ ${count} player still learning the rules`
                        : `⚠️ ${count} players still learning the rules`;
                    const msg = (window.BeatifyI18n && BeatifyI18n.t)
                        ? BeatifyI18n.t(key, { count })
                        : fallback;
                    warningEl.textContent = (msg === key) ? fallback : msg;
                    warningEl.classList.remove('hidden');
                } else {
                    warningEl.classList.add('hidden');
                }
            }
        },
        exit() {
            document.body.classList.remove('home-mode');
            // #3800: End game sits in the header menu, which outlives home-view;
            // the in-game views carry their own End game control.
            document.getElementById('home-end-game')?.classList.add('hidden');
            const v = document.getElementById('home-view');
            if (v) v.classList.add('hidden');
        },
        refresh() {
            try {
                const raw = localStorage.getItem(STORAGE_GAME_SETTINGS);
                const s = raw ? JSON.parse(raw) : {};
                // #1927: name the speaker that will actually be played on. The
                // wrong-room bug was invisible precisely because no screen ever
                // said which entity the game targets — it took a log dive to
                // see that "Esszimmer" had been started on the kitchen Sonos.
                const speakerId = (adminState.selectedMediaPlayer && adminState.selectedMediaPlayer.entityId)
                    || localStorage.getItem(STORAGE_LAST_PLAYER)
                    || '';
                // #2620: the whole line is assembled by buildHomeMeta so every
                // fragment goes through i18n. It used to be half German, half
                // English literals ("… · 3 playlists · normal · … · ⏭️ Off").
                //
                // #1867: once a game exists, `roundDurationLabel` shows the
                // duration the SERVER is running (`active_game.round_duration`),
                // not what this browser intends to send. `round_duration` is
                // fixed at create_game and no endpoint changes it afterwards, so
                // every settings edit made after the lobby was minted is inert —
                // yet the chip used to render the new value as though it had
                // taken effect. When the two disagree, both are shown.
                //
                // The persisted blob uses `provider`; `selectedProvider` is only
                // the in-memory name in adminState. Accept both so a
                // half-migrated blob can't misreport the setup.
                const setup = {
                    speakerLabel: speakerLabelFor(speakerId, adminState.mediaPlayers, tr),
                    playlists: s.selectedPlaylists,
                    playlistData: adminState.playlistData,
                    isLibrary: (s.provider || s.selectedProvider) === 'ma_library',
                    difficulty: s.difficulty,
                    roundDurationLabel: roundDurationLabel(adminState),
                    language: s.language,
                    revealAutoAdvance: s.revealAutoAdvance,
                    sampleDuration: activeSampleDuration(adminState, s.sampleDuration),  // #3738
                };
                // #4210: a lobby opened outside this page plays its own
                // settings, not the saved ones.
                const game = adminState.currentGame;
                const own = game && game.phase === 'LOBBY' && game.own_setup;
                if (own) {
                    Object.assign(setup, {
                        speakerLabel: speakerLabelFor(own.media_player, adminState.mediaPlayers, tr),
                        playlists: own.playlists,
                        isLibrary: own.provider === 'ma_library',
                        difficulty: game.difficulty,
                        roundDurationLabel: roundDurationLabel({ currentGame: game, selectedDuration: null }),
                        language: game.language,
                        revealAutoAdvance: own.reveal_auto_advance,
                    });
                }
                const meta = buildHomeMeta(setup, tr);
                const metaEl = document.getElementById('home-meta');
                if (metaEl) metaEl.textContent = meta;
            } catch (e) { /* ignore */ }
        },
        isConfigured() {
            try {
                const hasPlayer = !!localStorage.getItem(STORAGE_LAST_PLAYER);
                const raw = localStorage.getItem(STORAGE_GAME_SETTINGS);
                const s = raw ? JSON.parse(raw) : {};
                const hasPlaylist = Array.isArray(s.selectedPlaylists) && s.selectedPlaylists.length > 0;
                // Crate Digger needs no playlist selection — the library IS
                // the source. Mirrors _is_setup_complete() on the server.
                if (hasPlayer && (hasPlaylist || (s.provider || s.selectedProvider) === 'ma_library')) return true;
            } catch (e) { /* fall through to server flag */ }
            // #1663: server-side fallback — a configured instance opened on a
            // new device (empty localStorage) still reports as configured.
            return adminState.setupComplete === true;
        },
    };
    // Home-view: End game (in the header ⋯ menu since #3800) delegates to existing endGame()
    document.getElementById('home-end-game')?.addEventListener('click', () => {
        if (typeof endGame === 'function') endGame();
    });
    // Join as player — delegates to the existing admin-join modal flow
    document.getElementById('home-join-player')?.addEventListener('click', () => {
        if (typeof openAdminJoinModal === 'function') openAdminJoinModal();
    });

    // Home-view QR: tap to enlarge — reuses the existing #qr-modal infrastructure
    document.getElementById('home-qr-code')?.addEventListener('click', () => {
        if (typeof openQRModal === 'function') openQRModal();
    });
    document.getElementById('home-qr-code')?.addEventListener('keydown', (e) => {
        if ((e.key === 'Enter' || e.key === ' ') && typeof openQRModal === 'function') {
            e.preventDefault();
            openQRModal();
        }
    });

    document.getElementById('home-edit-setup')?.addEventListener('click', () => {
        // #3800: the setup line itself is the way in. It re-opens the wizard at
        // Step 1 (not the legacy admin sections).
        // The wizard re-hydrates all picks from localStorage, so the user sees
        // their current choices pre-selected and can change anything.
        openSetupStepOne(window);
    });
    document.getElementById('home-start-game')?.addEventListener('click', async () => {
        // #1122: Acquire the wake lock SYNCHRONOUSLY here, inside the click's
        // user-gesture window. The Layer 2 NoSleep.js silent-video fallback
        // needs an active user activation to call video.play() on iOS — and
        // iOS consumes that activation after the first `await`. Both start
        // paths below (startGameplay / startGame) only reach their existing
        // _requestWakeLock() calls *after* awaiting fetch()/loadStatus(), by
        // which point the gesture is gone and the video silently fails to
        // start, so admin/admin+player screens kept sleeping. This call runs
        // before any await; the later calls are idempotent re-affirms
        // (guarded by _noSleepActive).
        _requestWakeLock();
        // #1663 item 1: clear any stale setup-error banner from a previous
        // rejected start so the host isn't left staring at an outdated error.
        clearBanner('home-start-banner');
        // Home-mode auto-creates the LOBBY session on enter, so the user's Start
        // button triggers the actual "begin rounds" action (startGameplay).
        // #935: adminState.currentGame is null until the async loadStatus() fetch returns,
        // but this button renders immediately on page load. A click in that
        // window (or after any reload / tab-switch) would fall through to the
        // else-branch and call startGame() — the *create* endpoint — which
        // then 409s because the game already exists. Reconcile with the server
        // first so the LOBBY check below is decided against fresh state.
        if (!adminState.currentGame || adminState.currentGame.phase !== 'LOBBY') {
            await loadStatus();
        }
        if (adminState.currentGame && adminState.currentGame.phase === 'LOBBY') {
            // Require at least one player. Starting with 0 players renders a
            // game nobody can answer — previously this was allowed and the
            // server happily transitioned to PLAYING, leaving the admin
            // staring at an empty round with no way to progress.
            const players = adminState.currentGame.players || [];
            if (players.length === 0) {
                const msg = (window.BeatifyI18n && BeatifyI18n.t('admin.home.needPlayerToStart')) ||
                    'Join as player (or ask a guest to scan the QR) before starting.';
                // #1663 item 1: setup/validation error → inline banner above Start.
                showSetupError(msg);
                return;
            }
            // Onboarding v2: confirm if any non-admin player is still on tour.
            // Host can override, but the friction prevents accidental starts (DESIGN.md).
            const learning = players.filter((p) => !p.is_admin && p.onboarded === false);
            if (learning.length > 0) {
                const count = learning.length;
                const key = count === 1
                    ? 'onboarding.startAnyway'
                    : 'onboarding.startAnywayPlural';
                const fallback = count === 1
                    ? `${count} player is still learning the rules. Start anyway?`
                    : `${count} players are still learning the rules. Start anyway?`;
                const rawMsg = (window.BeatifyI18n && BeatifyI18n.t)
                    ? BeatifyI18n.t(key, { count })
                    : fallback;
                const msg = (rawMsg === key) ? fallback : rawMsg;
                // #1758: styled in-page modal (focus-managed) instead of native
                // window.confirm() — which blocks the thread, clashes with the
                // neon theme, and is silently suppressed in some Android
                // WebView/PWA contexts (auto-returns false → Start looks dead).
                showStartAnywayModal(msg, startGameplay);
                return;
            }
            startGameplay();
        } else {
            startGame();
        }
    });

    // Start setup: clear the dismiss flag and open the wizard at Step 1.
    document.getElementById('home-start-setup')?.addEventListener('click', () => {
        try { localStorage.removeItem('beatify_wizard_state'); } catch (e) { /* private mode */ }
        window.BeatifyHome.exit();
        if (window.BeatifyWizard && typeof window.BeatifyWizard.show === 'function') {
            window.BeatifyWizard.show(1);
        }
    });

    // Wire event listeners
    document.getElementById('start-game')?.addEventListener('click', startGame);

    // #1538: Smart Playlist Mixer "Mix" tab. Inject startGame so the mixer
    // funnels through the validated start-game path after assembling its set.
    // #2637: refreshStatus goes in the same way — the mixer needs a status
    // reload after "save as community playlist" and used to reach for
    // window.loadStatus.
    initMixTab({ startGame, refreshStatus: loadStatus });

    // #2637: the media-players section's "no compatible players → Refresh"
    // button. Same reason, same shape.
    initMediaPlayers({
        refreshStatus: loadStatus,
        onSpeakerRejected: showSpeakerRejected,  // #3223
        onSpeakerChanged: clearSpeakerRejectedBanners,  // #3223, #3236
        // Play without a speaker: picking "This phone" registers this page.
        onSpeakerSelected: () => phonePlayback.selectionChanged(),
    });

    // #1402 B7: one document-level Escape handler for all registered modals.
    // Wire it before the per-modal setups so their registerModalClose() calls
    // land in the registry it reads.
    setupModalEscapeHandler();

    // QR modal close/backdrop/escape — wired once at init so the home-view
    // tap-to-enlarge and the admin-playing-view both share the same modal.
    setupQRModal();

    // #2621: the same modal, reachable from the running game. The home-view
    // trigger disappears with home-mode, so PLAYING and REVEAL carry their own
    // button in the round header.
    setupInviteTriggers();

    // Admin join setup
    setupAdminJoin();

    // Issue #477: Wire game phase control buttons
    document.getElementById('admin-stop-song')?.addEventListener('click', adminStopSong);
    // #2645: one button, two jobs — Pause while a round runs, Resume while a
    // host pause stands. The same physical key does and undoes it, so the host
    // never has to look for the way back somewhere else on the page.
    document.getElementById('admin-pause-game')?.addEventListener('click', adminTogglePause);
    document.getElementById('admin-vol-down')?.addEventListener('click', adminVolumeDown);
    document.getElementById('admin-vol-up')?.addEventListener('click', adminVolumeUp);
    document.getElementById('admin-end-game-playing')?.addEventListener('click', endGame);
    document.getElementById('admin-next-round')?.addEventListener('click', adminNextRound);
    document.getElementById('admin-skip-round')?.addEventListener('click', adminNextRound);
    document.getElementById('admin-confirm-intro')?.addEventListener('click', function() {
        sendAdminCommand({ type: 'admin', action: 'confirm_intro_splash' });
    });
    // #2503: five more rounds, scores untouched. No confirmation dialog — the
    // control already states what it does, and a second tap is the drawn
    // behaviour for a host who wants ten. The button is hidden again by the
    // state broadcast that follows, so the disable here only covers the round
    // trip.
    document.getElementById('admin-encore-btn')?.addEventListener('click', function(e) {
        const btn = e.currentTarget;
        if (btn) btn.disabled = true;
        sendAdminCommand({ type: 'admin', action: 'extend_rounds' });
        setTimeout(function() { if (btn) btn.disabled = false; }, 1500);
    });
    // #2586: timer and difficulty for the next round.
    setupRoundSettings({ doc: document, send: sendAdminCommand, nextButtonId: 'admin-next-round' });
    // #3947: the end screen's pink button starts the playlist the picker names.
    // No confirmation dialog, as on the phone: the line under it says what it
    // keeps and what it resets, and it lands in the lobby, not in a round.
    setGoButtonId('admin-rematch');
    document.getElementById('admin-rematch')?.addEventListener('click', startNextGame);
    setupAdminCloseCalls(sendAdminCommand);
    setupAdminPartyLights(sendAdminCommand);
    document.getElementById('admin-new-game')?.addEventListener('click', adminDismissGame);
    setupStarHint();

    // #805: Pause-recovery banner buttons (Resume / End game)
    document.getElementById('admin-resume-game')?.addEventListener('click', function() {
        sendAdminCommand({ type: 'admin', action: 'resume_game' });
    });
    document.getElementById('admin-end-game-paused')?.addEventListener('click', endGame);

    // #2746: per-row host controls on the in-game leaderboards.
    setupSitOutControls();

    // End game modal setup (Story 9.10)
    setupEndGameModal();

    // #1719: "Start New Game" confirmation modal setup
    setupNewGameModal();

    // #777 follow-up: emergency reset button + modal
    setupResetModal();
    setupHostMenu();

    // Collapsible sections setup
    setupCollapsibleSections();

    // Game settings setup (language, timer, difficulty, artist challenge).
    // #2679: the Crate Digger panel inside it saves playlists; hand it the
    // status reload so the list it just added to is re-pulled.
    setupGameSettings({ reloadPlaylists: loadStatus });

    // Playlist requests setup (Story 44.2, 44.3)
    setupPlaylistRequests();

    // #1868: everything from here on can fail — a rejected settings load, a
    // status call that times out, a game the server has since forgotten. The
    // `finally` guarantees the page still ends up on a usable view instead of
    // rendering nothing at all.
    try {
        // Load saved game settings from localStorage
        await loadSavedSettings();

        await loadStatus();

        // #1098: enter home-mode only after loadStatus() has resolved.
        // Previously this ran before the status fetch, so adminState.currentGame was always
        // null at this point — BeatifyHome.enter() would auto-call startSession()
        // → POST /start-game, hit 409 GAME_IN_LOBBY on an existing lobby, and the
        // silent recovery would transition LOBBY → PLAYING (auto-starting the
        // game). Visible regression when navigating Analytics → Admin with a
        // lobby open.
        // - If loadStatus found an active LOBBY, it already called showLobbyView()
        //   which invokes BeatifyHome.renderSession() — no extra enter() needed.
        // - If there is no active game, adminState.currentGame stays null → enter() runs and
        //   (for a configured user) creates a fresh LOBBY, as before.
        // #1365: loadStatus() may already have entered home-mode via showSetupView()
        // (its else-branch) — that path itself calls BeatifyHome.enter(). Re-running
        // enter() here fires a SECOND startSession() → duplicate POST /start-game
        // (the first is still in-flight, so currentGame is null), which 409s and the
        // recovery auto-starts an empty lobby. Only enter() if home-mode isn't on yet.
        if (!adminState.currentGame && !document.body.classList.contains('home-mode')) {
            window.BeatifyHome.enter();
        }

        // Initialize playlist requests display (Story 44.3, 44.4)
        initPlaylistRequests();
    } finally {
        ensureAdminViewVisible();
    }
});

/**
 * Last line of defence against an empty admin page (#1868).
 *
 * Runs in the boot path's `finally`, so it fires whatever happened above —
 * including an exception that skipped the normal routing. If some view is
 * already showing this is a no-op; the interesting case is the dead end, where
 * both roots are hidden and the user's only escape was clearing localStorage.
 *
 * Recovery is ordered by how much it preserves: the home view first (it is
 * where a configured user belongs), and the wizard only if that fails, since
 * reopening the wizard is more disruptive than a lobby card.
 */
function ensureAdminViewVisible() {
    try {
        if (adminHasVisibleView(document)) return;
        console.warn('[Beatify] no admin view visible after init — recovering (#1868)');
        try {
            window.BeatifyHome?.enter();
        } catch (e) {
            console.warn('[Beatify] BeatifyHome.enter failed during recovery:', e);
        }
        if (adminHasVisibleView(document)) return;
        try {
            window.BeatifyWizard?.show(1);
        } catch (e) {
            console.warn('[Beatify] BeatifyWizard.show failed during recovery:', e);
        }
    } catch (e) {
        console.warn('[Beatify] view-visibility guard failed:', e);
    }
}

/**
 * Fetch and render current status from the API
 */
async function loadStatus() {
    try {
        // #1927: remember when this snapshot was requested. A speaker picked on
        // THIS device between the request and the response is newer than the
        // blob in the response, so adopting the response would revert the pick.
        const requestedAt = Date.now();
        const response = await BeatifyAuth.fetch('/beatify/api/status');

        if (!response.ok) {
            throw new Error(`HTTP ${response.status}`);
        }

        const status = await response.json();

        // #1663: server-side setup flag, so a device that was never configured
        // locally still lights up as configured.
        // #1927: the seed used to run ONLY for a pristine browser, which let a
        // stale local speaker outlive a newer pick made on another device — the
        // game then played in the wrong room with nothing in the UI saying so.
        // reconcileSavedSetup() gives the speaker a single source of truth (the
        // server blob) and keeps settings seed-only; see setup-sync.js.
        adminState.setupComplete = status.setup_complete === true;
        if (localSetupWriteAt <= requestedAt) {
            const reconciled = reconcileSavedSetup(status.saved_setup, globalThis.localStorage);
            if (reconciled.playerAdopted) {
                console.info(
                    '[Beatify] speaker taken over from the saved server setup:',
                    reconciled.playerAdopted,
                    '(#1927)'
                );
            }
        }

        // #935 follow-up: the server embeds the active game's admin token in
        // the page (<meta name="beatify-admin-token">). Capture it before the
        // WS connects below, so an admin that *reconnected* to an existing
        // game (reload / second tab) has a token — without it, start-gameplay
        // and other token-gated REST calls 403. Runs before connectAdminWebSocket().
        if (status.active_game && status.active_game.game_id) {
            const embeddedToken = document
                .querySelector('meta[name="beatify-admin-token"]')?.content;
            if (embeddedToken) {
                _setAdminToken(embeddedToken, status.active_game.game_id);
            }
        }

        adminState.playlistDocsUrl = status.playlist_docs_url || '';
        adminState.mediaPlayerDocsUrl = status.media_player_docs_url || '';
        // #1627 follow-up: native→MA twin map used by ensureMediaPlayerHydrated()
        // to heal a stale saved selection that points at a now-hidden native twin.
        adminState.mediaPlayerTwinRemap = status.media_player_twin_remap || {};
        // Set Music Assistant availability from backend (not based on entity names)
        adminState.hasMusicAssistant = status.has_music_assistant === true;
        // Display version in footer and expose globally (Story 44.5)
        const versionEl = document.getElementById('app-version');
        if (versionEl && status.version) {
            versionEl.textContent = 'v' + status.version;
            window.BEATIFY_VERSION = status.version;
        }
        // #1627 follow-up: stash the raw players payload so the wizard-path
        // ensureMediaPlayerHydrated() can validate a saved selection against the
        // live list (the Mix tab renders before the media-players list exists).
        adminState.mediaPlayers = status.media_players || [];
        renderMediaPlayers(status.media_players);
        renderPlaylists(status.playlists, status.playlist_dir);
        renderMixChipCloud();  // #1538: refresh Mix-tab chips from live catalogue
        updateStartButtonState();

        // Check for active game and show appropriate view
        if (status.active_game && status.active_game.phase === 'LOBBY') {
            adminState.currentGame = status.active_game;
            _requestWakeLock(); // #647: keep screen on when reconnecting to active game
            showLobbyView(status.active_game);
            // Issue #477: Reconnect admin WS if we have a token
            if (!isAdminWsOpen()) {
                connectAdminWebSocket();
            }
        } else if (status.active_game && status.active_game.phase !== 'END') {
            adminState.currentGame = status.active_game;
            // Issue #477: Connect WS and render phase directly instead of stub
            if (!isAdminWsOpen()) {
                connectAdminWebSocket();
            }
            // Show correct phase view — WS state update will refine it
            handleAdminStateUpdate(status.active_game);
        } else {
            showSetupView();
        }

        // #1940: the meta line is built from data that only exists after this
        // fetch — the saved settings seeded above, and adminState.mediaPlayers
        // for the speaker's friendly name. BeatifyHome.refresh() previously ran
        // only from enter(), which fires before any of that on a fresh device,
        // so the line stayed on its "—" placeholder. Re-render it here, once
        // the values it describes are actually present.
        try {
            window.BeatifyHome?.refresh?.();
        } catch (e) {
            console.warn('[Beatify] home refresh after status failed:', e);
        }
    } catch (error) {
        console.error('Failed to load status:', error);
        const container = document.getElementById('media-players-list');
        if (container) {
            container.innerHTML = '<span class="status-error">' + escapeHtml(BeatifyI18n.t('admin.statusLoadFailed')) + '</span>';
        }
        // #1868: that container lives in the legacy flat layout, which CSS keeps
        // hidden — so on its own this branch renders an error nobody can see and,
        // worse, leaves the page on neither view. Route into the home view like
        // the success path's else-branch does. The user gets the lobby card and
        // can retry instead of staring at an empty page.
        try {
            showSetupView();
        } catch (e) {
            console.warn('[Beatify] showSetupView failed after status error:', e);
        }
    }
}

/**
 * Setup collapsible section toggles
 */
function setupCollapsibleSections() {
    // Generic collapsible section toggles — handles all .section-header-collapsible
    // buttons including media-players, game-settings, my-requests, Party Lights, etc.
    // Issue #550: Removed duplicate per-ID listeners that caused double-toggle (no-op).
    //
    // Uses event delegation on document.body instead of per-button listeners so
    // sections added to the DOM after page load (or that somehow missed the
    // initial forEach) still get click handling.
    document.body.addEventListener('click', function(ev) {
        const header = ev.target.closest('.section-header-collapsible');
        if (!header) return;
        const section = header.closest('.section-collapsible');
        if (!section) return;
        if (utils.toggleCollapsibleSection) utils.toggleCollapsibleSection(section);
        else section.classList.toggle('collapsed');
        header.setAttribute('aria-expanded', !section.classList.contains('collapsed'));
    });
}

// Game-Settings section (setupGameSettings chip/toggle wiring incl. the
// music-service provider chips, loadSavedSettings/saveGameSettings persistence,
// updateGameSettingsSummary, syncTitleArtistModeUI) moved to
// ./admin/sections/game-settings.js (#1279 step 4b). Imported at top of file.

// Media-Players section (renderMediaPlayers, renderPlayerItem, selection
// handlers, updateProviderOptions/Warning, summary) moved to
// ./admin/sections/media-players.js (#1279 step 4b). Imported at top of file.

// Playlists section (renderPlaylists, handlePlaylistToggle, filter bar,
// selection-summary + start-button validation) moved to
// ./admin/sections/playlists.js (#1279 step 4b). Imported at top of file.

// escapeHtml moved to BeatifyUtils

// ==========================================
// View State Machine (Story 2.3)
// ==========================================

/**
 * Reset admin to no-game state.
 *
 * #1138: this used to "show the setup view" — the legacy flat layout with
 * Media Players, Music Service, Playlists, Game Settings sections. That
 * surface was superseded by the wizard + home-view post-rc15, but the
 * function kept calling `setupSections.forEach(removeClass('hidden'))`,
 * leaving returning users with no `LS_WIZARD_STATE` (the wizard never
 * auto-triggers for them) staring at the old layout instead of the
 * polished home-view. rc11 strips the legacy reveal; the function now
 * only does the cleanup (close WS, stop polling, hide game phases) and
 * the caller is expected to route into wizard or home-view next.
 */
function showSetupView() {
    adminState.currentView = 'setup';
    adminState.currentGame = null;
    _releaseWakeLock(); // #622: allow screen to sleep again

    // Stop lobby polling (Story 16.8)
    stopLobbyPolling();
    adminState.previousLobbyPlayers = [];

    // #1138: do NOT unhide the legacy flat setup sections — let CSS keep
    // them hidden via body.home-mode (set by BeatifyHome.enter() below).
    // The flat layout is dead UI in rc11+; the wizard + home-view replace it.

    // Hide other views
    // Issue #477: Hide game phase views
    document.getElementById('admin-playing-section')?.classList.add('hidden');
    document.getElementById('admin-reveal-section')?.classList.add('hidden');
    document.getElementById('admin-end-section')?.classList.add('hidden');

    clearBanner(INGAME_SPEAKER_BANNER_ID);  // #3236: no game, no in-game banner

    // Issue #477: Close admin WS if switching to setup
    closeAdminWs();
    adminState.isPlaying = false;
    adminState.adminPlayerName = null;

    // #1138: route into the home-view (or its setup-prompt sub-mode if the
    // user isn't configured). The function above is now pure cleanup; this
    // call hands the screen back to BeatifyHome which decides between
    // "configured: QR + Start game" vs "unconfigured: tap to launch wizard".
    if (window.BeatifyHome && typeof window.BeatifyHome.enter === 'function') {
        try { window.BeatifyHome.enter(); } catch (e) {
            console.warn('[Beatify] BeatifyHome.enter failed in showSetupView:', e);
        }
    }
}

/**
 * Show lobby view — pure delegate to BeatifyHome. The legacy #lobby-section
 * render was removed in rc25; home-mode is now guaranteed to be on whenever
 * a LOBBY state arrives (see handleAdminStateUpdate).
 */
function showLobbyView(gameData) {
    adminState.currentView = 'lobby';
    adminState.currentGame = gameData;
    if (window.BeatifyHome) {
        // Reveal the container BEFORE rendering into it. `renderSession` fills
        // `#home-view`, which ships `hidden` (admin.html:206) and is un-hidden
        // only by `BeatifyHome.enter()`. On the boot path that found an existing
        // LOBBY game, `enter()` is deliberately skipped — it would fire a second
        // `startSession()` (#1365) — so nothing ever removed `hidden` and the
        // host got a page with just the logo, three header buttons and the
        // version line. `enter()` is not the fix here: it auto-creates a game.
        // Only the two lines that make the view visible belong on this path.
        document.body.classList.add('home-mode');
        document.getElementById('home-view')?.classList.remove('hidden');
        window.BeatifyHome.renderSession(gameData);
    }
    // WS push is the primary source; fall back to REST polling if WS is down
    // so the home-view chips still update via renderLobbyPlayers → BeatifyHome.renderPlayers.
    if (!isAdminWsOpen()) {
        startLobbyPolling();
    }
}

// QR Modal Functions (tap to enlarge) — extracted to
// ./admin/sections/qr-modal.js (#1589). openQRModal + setupQRModal are imported
// above; closeQRModal is now internal to that module.

/**
 * The host's game options, by the names the server knows them under (#2769).
 *
 * One source for three callers: the start-game body, the update-lobby push
 * right before the phase flip, and the push after the wizard finishes. Before
 * #2769 the derivation below lived inline in the start-game body alone, which
 * is why the wizard's exit path had no way to send the same values — and why a
 * lobby game kept the settings the host had just replaced.
 *
 * Every key here is a field of the server's GameOptions dataclass (#2635).
 * That is what lets `GameOptions.patched` overlay them by name instead of
 * repeating a seventeen-field parse in a second view.
 */
function buildGameOptionsPayload() {
    // #1180: Title & Artist mode replaces the year round, so the year-only
    // bonuses are suppressed here at payload-build time (NOT by mutating the
    // stored flags — that would corrupt the host's saved preferences on the
    // next reload). The in-memory flags remain the host's untouched choices.
    const rawBonusFlags = {
        artist_challenge_enabled: adminState.artistChallengeEnabled,  // Story 20.7
        movie_quiz_enabled: adminState.movieQuizEnabled,  // #947
        intro_mode_enabled: adminState.introModeEnabled,  // Issue #23
        closest_wins_mode: adminState.closestWinsModeEnabled  // Issue #442
    };
    const bonusFlags = (window.BeatifyTitleArtist && typeof window.BeatifyTitleArtist.applyTitleArtistBonusPrecedence === 'function')
        ? window.BeatifyTitleArtist.applyTitleArtistBonusPrecedence(rawBonusFlags, adminState.titleArtistModeEnabled)
        : { ...rawBonusFlags, ...(adminState.titleArtistModeEnabled ? { artist_challenge_enabled: false, closest_wins_mode: false } : {}) };  // #1180: must match YEAR_ROUND_BONUS_KEYS — movie quiz + intro stay ON in TA mode

    // Issue #827 / #1475: Sudden Death and the round count are wizard choices
    // persisted to beatify_game_settings; the admin submodules hydrate no
    // adminState field for either, so both are read straight from localStorage.
    // Defaults are the pre-issue behaviour: no sudden death, all songs.
    var suddenDeathMode = false;
    var maxRounds = 0;
    var sampleDuration = 0;  // #3152: 0 = the song plays for the whole round
    try {
        const raw = localStorage.getItem(STORAGE_GAME_SETTINGS);
        if (raw) {
            const settings = JSON.parse(raw);
            if (settings && typeof settings.suddenDeathMode === 'boolean') {
                suddenDeathMode = settings.suddenDeathMode;
            }
            const mr = settings && settings.maxRounds;
            if (typeof mr === 'number' && Number.isFinite(mr) && mr > 0) {
                maxRounds = Math.floor(mr);
            }
            sampleDuration = settings ? settings.sampleDuration : 0;
        }
    } catch (e) { /* private mode / malformed — keep the defaults */ }

    return {
        round_duration: adminState.selectedDuration,  // Story 13.1
        // #3152: checked against the duration actually being sent. The timer
        // chips in the game-settings section can shorten the round after the
        // wizard stored a sample, and the server rejects a sample that is not
        // shorter than the round.
        sample_duration: normalizeSampleDuration(sampleDuration, adminState.selectedDuration),
        max_rounds: maxRounds,  // Issue #1475
        reveal_auto_advance: adminState.revealAutoAdvance,  // #1012
        difficulty: adminState.selectedDifficulty,  // Story 14.1
        provider: adminState.selectedProvider,  // Story 17.2
        artist_challenge_enabled: bonusFlags.artist_challenge_enabled,  // Story 20.7 (#1180: suppressed in TA mode)
        artist_penalty_enabled: !!adminState.artistPenaltyEnabled,  // #4284 (only counts with the challenge)
        movie_quiz_enabled: bonusFlags.movie_quiz_enabled,  // #947 (#1180: suppressed in TA mode)
        intro_mode_enabled: bonusFlags.intro_mode_enabled,  // Issue #23 (#1180: suppressed in TA mode)
        closest_wins_mode: bonusFlags.closest_wins_mode,  // Issue #442 (#1180: suppressed in TA mode)
        sudden_death_mode: suddenDeathMode,  // Issue #827
        title_artist_mode: adminState.titleArtistModeEnabled,  // #1180
        // #3557: sent explicitly either way, so a lobby patch can switch the
        // race off again; it only counts under Title & Artist.
        title_artist_race_mode: !!(adminState.titleArtistModeEnabled && adminState.titleArtistRaceModeEnabled),
        title_only_mode: !!(adminState.titleArtistModeEnabled && adminState.titleOnlyModeEnabled),  // #4293
        // #4325: tiles and the live race exclude each other.
        title_artist_choice_mode: !!(adminState.titleArtistModeEnabled && adminState.titleArtistChoiceModeEnabled
            && !adminState.titleArtistRaceModeEnabled),
        rampup_order_enabled: adminState.rampupOrderEnabled,  // Issue #1726
        finale_double_enabled: adminState.finaleDoubleEnabled,  // Issue #1725
        finale_tiebreaker_enabled: adminState.finaleTiebreakerEnabled,  // Issue #1725
        comeback_token_enabled: adminState.comebackTokenEnabled,  // Issue #1724
        difficulty_bet_scaling_enabled: adminState.difficultyBetScalingEnabled,  // Issue #1727
        sabotage_enabled: adminState.sabotageEnabled,  // Issue #1665
        sabotage_refill_enabled: adminState.sabotageRefillEnabled,  // #3881
    };
}

/**
 * The host's playlist selection as the paths the server loads (#2888).
 *
 * Read from the stored settings blob, not adminState: the wizard writes its
 * picks there, and hydrateFromStorage only fills adminState.selectedPlaylists
 * while it is empty — so after a wizard run the in-memory list can still hold
 * the previous selection. Returns null when nothing is stored (Crate Digger
 * without saved playlists), which update-lobby treats as "leave the songs".
 */
function buildLobbyPlaylistsPayload() {
    try {
        const raw = localStorage.getItem(STORAGE_GAME_SETTINGS);
        return lobbyPlaylistPaths(raw ? JSON.parse(raw) : null);
    } catch (e) {
        return null;  // private mode / malformed — keep the lobby's songs
    }
}

// ==========================================
// Game Control Functions (Story 2.3)
// ==========================================

/**
 * Persist the host's setup (speaker + game settings) server-side (#1663).
 *
 * The wizard only ever wrote these to localStorage, so a configured instance
 * looked unconfigured on a new device. Mirroring them to the server (verbatim
 * blob) lets any device re-hydrate them via /beatify/api/status. Best-effort:
 * a failed POST never blocks the game — the localStorage copy still works on
 * this device.
 */
async function persistSetupToServer(opts) {
    // #1927: stamp the moment this device changed its own setup. loadStatus()
    // compares it against the age of the /api/status snapshot it holds and
    // skips the reconcile when the local pick is the newer of the two — without
    // it, a status response that was already in flight when the user tapped a
    // speaker would hand the older server value straight back.
    localSetupWriteAt = Date.now();
    try {
        const lastPlayer = localStorage.getItem(STORAGE_LAST_PLAYER);
        const rawSettings = localStorage.getItem(STORAGE_GAME_SETTINGS);
        if (!lastPlayer && !rawSettings) return;  // nothing configured yet
        await BeatifyAuth.fetch('/beatify/api/setup', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                last_player: lastPlayer || null,
                game_settings: rawSettings ? JSON.parse(rawSettings) : null,
            }),
        });
    } catch (e) {
        console.warn('[Beatify] setup persist failed (non-fatal):', e);
    }
    // #2888: the wizard writes its playlist picks to the stored blob only, and
    // hydrateFromStorage fills adminState.selectedPlaylists just once — so
    // after a wizard run the next start-game body still carried the previous
    // selection. Bring the in-memory list in step with the blob the home card
    // renders from.
    const lobbyPlaylists = buildLobbyPlaylistsPayload();
    if (lobbyPlaylists) {
        const current = adminState.selectedPlaylists.map((p) => p.path);
        const same = current.length === lobbyPlaylists.length
            && lobbyPlaylists.every((path) => current.includes(path));
        if (!same) {
            adminState.selectedPlaylists = lobbyPlaylists.map((path) => {
                const meta = (adminState.playlistData || []).find((d) => d.path === path);
                return { path, songCount: (meta && (meta.song_count || meta.songCount)) || 0 };
            });
        }
    }
    // #2769: saved_setup is now current, the open lobby game is not. Pushing
    // here rather than only at start means /beatify/api/status stops
    // contradicting itself the moment the wizard closes — the host must not be
    // able to leave the wizard with a game that disagrees with it. LOBBY-only
    // and no-op otherwise; the server decides that, not this call.
    try {
        await window.BeatifyAuth?.fetch('/beatify/api/game/update-lobby', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                // #4210: only a finished wizard may replace the settings of a
                // lobby that was opened outside this page.
                ...(opts && opts.edited ? { setup_edited: true } : { setup_sync: true }),
                game_options: buildGameOptionsPayload(),
                // #2888: the playlists are part of the same wizard run. Without
                // them the lobby kept the old pool while the home card showed
                // the new selection.
                playlists: lobbyPlaylists,
            }),
        });
    } catch (e) {
        console.warn('[Beatify] lobby option push failed (non-fatal):', e);
    }
}
// Exposed so wizard.js can persist the host's picks the moment setup finishes,
// even before the first game starts.
window.BeatifyPersistSetup = persistSetupToServer;

/**
 * Mark a local setup change that is NOT (yet) published to the server (#1927).
 *
 * wizard.js commits the speaker to localStorage the moment it is tapped but
 * only POSTs the blob when the wizard finishes. Without this stamp a
 * loadStatus() landing in that window would hand the older server value back
 * and move the pick under the user. Stamp-only on purpose: a wizard the host
 * has not finished should not publish its speaker to every other device.
 */
window.BeatifyNoteLocalSetupWrite = function() {
    localSetupWriteAt = Date.now();
};

/**
 * Start a new game
 */
async function startGame() {
    const btn = document.getElementById('start-game');
    const inHomeMode = document.body.classList.contains('home-mode');
    // Bail only if a legacy button exists AND is already disabled, AND we're NOT
    // in home-mode. In home-mode the legacy button is disabled by default (no
    // click-path populates it), so we bypass its state and trust the hydrated
    // module globals (adminState.selectedMediaPlayer / adminState.selectedPlaylists) instead.
    if (btn && btn.disabled && !inHomeMode) return;

    // #1365: in-flight guard. In home-mode the legacy button's disabled state is
    // bypassed above, so it cannot prevent a re-entrant create call. A second
    // startGame() (e.g. duplicate BeatifyHome.enter() on fresh load, or a rapid
    // double-tap of the home Start button while the first POST is pending) would
    // fire a duplicate POST /start-game, 409 with GAME_IN_LOBBY, and the recovery
    // below would race. Reject re-entry until the first call settles.
    if (adminState._startInFlight) return;
    adminState._startInFlight = true;

    // #1396 (same defect class as #1122/#1207): acquire the wake lock
    // SYNCHRONOUSLY here, before the `await BeatifyAuth.fetch('/start-game')`
    // below. The legacy #start-game button (still wired at init) reaches this
    // path directly, and the existing _requestWakeLock() near the end only runs
    // after the await — by which point iOS has consumed the tap's user
    // activation and the Layer 2 NoSleep video.play() silently fails. The later
    // call stays as the idempotent re-affirm (guarded by _noSleepActive).
    acquireWakeLockFirst(_requestWakeLock);

    let originalText;
    if (btn) {
        btn.disabled = true;
        originalText = btn.textContent;
        btn.textContent = BeatifyI18n.t('game.starting');
    }

    try {
        const gameOptions = buildGameOptionsPayload();

        const response = await BeatifyAuth.fetch('/beatify/api/start-game', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                ...gameOptions,
                from_admin_page: true,  // #4210: this lobby follows the saved setup
                playlists: adminState.selectedPlaylists.map(p => p.path),
                media_player: adminState.selectedMediaPlayer?.entityId,
                language: adminState.selectedLanguage,
                party_lights: partyLightsConfig(),  // Issue #331
                tts: ttsConfig(),
                library: (typeof getLibraryConfig === 'function') ? getLibraryConfig() : null,  // Issue #447
            })
        });

        const data = await response.json();

        if (!response.ok) {
            // #935 / #1365: a LOBBY game already exists — this create call raced
            // ahead of state hydration. Recover by reconciling with the server
            // and re-rendering the existing LOBBY (loadStatus → showLobbyView),
            // NOT by auto-starting gameplay. The old unconditional startGameplay()
            // transitioned a brand-new, zero-player LOBBY straight to PLAYING,
            // bypassing the zero-player guard that only lived in the home Start
            // click handler — and fired on any user-driven 409 (rapid double-tap)
            // too. The host stays in the lobby and starts gameplay deliberately
            // via the home Start button (which enforces players.length > 0).
            if (data.code === 'GAME_IN_LOBBY') {
                await loadStatus();
                return;
            }
            // #864: prefer i18n-by-code over the backend's English message.
            // Matches the playlist-request pattern at line ~2964.
            // #1663: pass the whole error body as interpolation params so codes
            // like PROVIDER_NOT_SUPPORTED render concretely ("Speaker X can't
            // play Apple Music") from the {speaker}/{provider} details. If the
            // localized string still has an unfilled {placeholder} (older
            // backend without details), keep the backend's plain message.
            // #2294: the by-code translation is the headline, not the whole
            // truth. This path alone answers twelve different rejections under
            // the single code INVALID_REQUEST — "No playlists selected",
            // "Media player is unavailable", "No valid songs found in selected
            // playlists" — and every one of them rendered as the same generic
            // sentence, which sends the host into their own setup while the
            // cause sits elsewhere. It cost a real evening: Music Assistant had
            // been down for five days, so every speaker was unavailable, and
            // the screen said only "check your setup". _json_error writes no
            // log line either, so the banner is the only witness there is.
            const errText = errorHeadlineAndDetail(
                data,
                window.BeatifyI18n ? BeatifyI18n.t.bind(BeatifyI18n) : null,
                'Failed to start game'
            );
            // #1663 item 1: start rejected (e.g. provider not supported) is a
            // setup/validation error → inline banner above Start, not a toast.
            showSetupError(errText.message, undefined, errText.detail);
            return;
        }

        if (data.warnings && data.warnings.length > 0) {
            console.warn('Game started with warnings:', data.warnings);
        }

        // Issue #386 + #477: Store admin token in localStorage for persistence
        if (data.admin_token) {
            _setAdminToken(data.admin_token, data.game_id);
        }

        showLobbyView(data);
        _requestWakeLock(); // #622: keep screen on during game

        // #1663: a successful start means this instance is fully configured —
        // mirror the picks to the server so a new device recognises it.
        persistSetupToServer();

        // Issue #477: Connect admin WebSocket for real-time updates
        connectAdminWebSocket();

    } catch (err) {
        adminState._createFailure = 'network';  // #3396
        showError(tr('errors.networkRetry', 'Network error. Please try again.'));
        console.error('Start game error:', err);
    } finally {
        adminState._startInFlight = false;  // #1365: release the in-flight guard
        if (btn) {
            btn.disabled = false;
            btn.textContent = originalText;
        }
        updateStartButtonState();
    }
}

/**
 * #949: un-stick the home "Start game" button after a failed start. The WS
 * path of startGameplay() sets it to "⏳ Starting…" and returns; on a start
 * rejection there is otherwise nothing to restore it.
 */
function resetHomeStartButton() {
    var b = document.getElementById('home-start-game');
    if (!b) return;
    b.disabled = false;
    if (_homeStartBtnHTML) b.innerHTML = _homeStartBtnHTML;
}

/**
 * Start gameplay from lobby — transitions LOBBY → PLAYING (Issue #228).
 * Called from the "Spiel starten" button in the lobby view.
 * Preserves admin session: admin can start the game without having to
 * re-join as a player after a rematch.
 */
async function startGameplay() {
    // The legacy #start-gameplay-btn was removed in rc25; the home-view's
    // #home-start-game is now the only entry point. Before rc27 this
    // function looked up the legacy id and returned early when it didn't
    // exist — so Spiel starten did nothing on click.
    const btn = document.getElementById('home-start-game');
    if (btn && btn.disabled) return;

    // #3607: the button is only disabled further down, after the awaited
    // lobby update below, so a second tap or handler arriving in that window
    // sent a second start_game (409 ALREADY_STARTED after a rematch). Guard
    // synchronously, release when this call settles or fails.
    if (adminState._gameplayStartInFlight) return;
    adminState._gameplayStartInFlight = true;
    try {
        await startGameplayInner(btn);
    } finally {
        adminState._gameplayStartInFlight = false;
    }
}

async function startGameplayInner(btn) {
    // Rooms are created at RESET time with the settings of THAT moment; any
    // TTS/lights/device change made afterwards never reached them (songs
    // are covered by the server-side pre-start hook, configs are not — the
    // server has no store of them). Push the CURRENT configs right before
    // the phase flip, awaited so configure_* lands before announcements.
    // #3223: postLobbyUpdate reads the answer, so a refused speaker is put
    // back and reported; it never throws, so the start is never blocked.
    await postLobbyUpdate({
        setup_sync: true,  // #4210: a lobby opened by the API keeps its settings
        media_player: (adminState.selectedMediaPlayer || {}).entityId || null,
        tts: ttsConfig(),
        party_lights: partyLightsConfig(),
        // #2769: the play style, the mode flags and the round count
        // were frozen at room creation too, and nothing pushed them.
        // A wizard run between creation and start replaced them in
        // saved_setup while the lobby kept the old ones.
        game_options: buildGameOptionsPayload(),
        playlists: buildLobbyPlaylistsPayload(),  // #2888
    });

    let originalHTML = null;
    if (btn) {
        btn.disabled = true;
        originalHTML = btn.innerHTML;
        _homeStartBtnHTML = originalHTML;  // #949: so a WS error can restore it
        btn.innerHTML = '<span class="btn-icon" aria-hidden="true">⏳</span> ' + BeatifyI18n.t('game.starting');
    }

    // Issue #477: Prefer WS for game commands
    if (isAdminWsOpen()) {
        sendAdminWs({ type: 'admin', action: 'start_game' });
        // State update will arrive via WS broadcast. handleAdminStateUpdate
        // exits home-mode on LOBBY → PLAYING, so the button is hidden.
        return;
    }

    // Fallback to REST
    try {
        const response = await BeatifyAuth.fetch('/beatify/api/start-gameplay', { method: 'POST' });
        const data = await response.json();

        if (!response.ok) {
            // #3890: the host ended the game while the start was pending —
            // not an error, just show where the game stands now.
            if (data && data.code === 'START_ABORTED') {
                await loadStatus();
                return;
            }
            // #1663 item 1: gameplay-start rejection is a setup/validation error.
            // #3057: code-first — the server's `message` is English.
            showSetupError(errorHeadlineAndDetail(
                data,
                window.BeatifyI18n ? BeatifyI18n.t.bind(BeatifyI18n) : null,
                tr('admin.startGameplayFailed', 'Failed to start gameplay')
            ).message);
            return;
        }

        await loadStatus();

    } catch (err) {
        showError(tr('errors.networkRetry', 'Network error. Please try again.'));
        console.error('Start gameplay error:', err);
    } finally {
        if (btn && originalHTML != null) {
            btn.disabled = false;
            btn.innerHTML = originalHTML;
        }
    }
}

// ==========================================
// #1716: focus management for admin confirmation dialogs
// ==========================================
// The admin aria-modal dialogs (End Game, Rematch, Start New Game) opened with
// classList.remove('hidden') but never moved focus in, trapped Tab, or restored
// focus on close — focus stayed on the trigger behind the backdrop, so the next
// Enter/Tab operated on the obscured page. This mirrors, for admin.js's own
// dialogs, the centralized dialog focus behaviour tracked in #1716 (the shared
// player-utils/registry part is handled separately). Escape-to-close is already
// provided by the consolidated setupModalEscapeHandler() + registerModalClose().

var _modalFocusState = Object.create(null); // modalId -> { prevFocus, keydownHandler }

function _focusablesIn(container) {
    if (!container) return [];
    var sel = 'a[href], button:not([disabled]), textarea:not([disabled]), ' +
        'input:not([disabled]):not([type="hidden"]), select:not([disabled]), ' +
        '[tabindex]:not([tabindex="-1"])';
    return Array.prototype.slice.call(container.querySelectorAll(sel))
        .filter(function (el) {
            // Skip elements that are hidden (no layout box). activeElement is
            // always eligible so an already-focused control isn't dropped.
            return el === document.activeElement || el.offsetParent !== null;
        });
}

/**
 * Move focus into a just-opened modal, trap Tab within its .modal-content, and
 * remember the previously-focused element for restore on close.
 * @param {string} modalId
 * @param {string} [preferredBtnId] control to focus first (usually Cancel)
 */
function activateModalFocus(modalId, preferredBtnId) {
    var modal = document.getElementById(modalId);
    if (!modal || _modalFocusState[modalId]) return;
    var content = modal.querySelector('.modal-content') || modal;
    var state = { prevFocus: document.activeElement, keydownHandler: null };

    var target = preferredBtnId ? document.getElementById(preferredBtnId) : null;
    if (!target || target.disabled) {
        target = _focusablesIn(content)[0] || content;
    }
    if (target && typeof target.focus === 'function') target.focus();

    state.keydownHandler = function (e) {
        if (e.key !== 'Tab') return;
        var focusables = _focusablesIn(content);
        if (focusables.length === 0) { e.preventDefault(); return; }
        var first = focusables[0];
        var last = focusables[focusables.length - 1];
        if (e.shiftKey && document.activeElement === first) {
            e.preventDefault();
            last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
            e.preventDefault();
            first.focus();
        }
    };
    modal.addEventListener('keydown', state.keydownHandler);
    _modalFocusState[modalId] = state;
}

/** Tear down the Tab-trap and restore focus to the pre-open trigger. */
function deactivateModalFocus(modalId) {
    var state = _modalFocusState[modalId];
    if (!state) return;
    var modal = document.getElementById(modalId);
    if (modal && state.keydownHandler) {
        modal.removeEventListener('keydown', state.keydownHandler);
    }
    delete _modalFocusState[modalId];
    if (state.prevFocus && typeof state.prevFocus.focus === 'function' &&
        document.contains(state.prevFocus)) {
        state.prevFocus.focus();
    }
}

/**
 * #1758: styled "Start anyway?" confirmation, replacing window.confirm() on the
 * onboarding gate. Mirrors the #1719 modal pattern (Tab-trap + focus restore
 * via activate/deactivateModalFocus). One-shot listeners so repeated opens
 * don't stack handlers.
 * @param {string} message
 * @param {Function} onConfirm invoked only when the host confirms
 */
function showStartAnywayModal(message, onConfirm) {
    const modal = document.getElementById('start-anyway-modal');
    if (!modal) {
        // Fallback keeps Start working if the markup is somehow absent.
        if (window.confirm(message)) onConfirm();
        return;
    }
    const msgEl = document.getElementById('start-anyway-message');
    if (msgEl) msgEl.textContent = message;
    const confirmBtn = document.getElementById('start-anyway-confirm-btn');
    const cancelBtn = document.getElementById('start-anyway-cancel-btn');
    const backdrop = modal.querySelector('.modal-backdrop');

    function close() {
        modal.classList.add('hidden');
        deactivateModalFocus('start-anyway-modal');
        confirmBtn.removeEventListener('click', onYes);
        cancelBtn.removeEventListener('click', onNo);
        if (backdrop) backdrop.removeEventListener('click', onNo);
    }
    function onYes() { close(); onConfirm(); }
    function onNo() { close(); }

    confirmBtn.addEventListener('click', onYes);
    cancelBtn.addEventListener('click', onNo);
    if (backdrop) backdrop.addEventListener('click', onNo);

    modal.classList.remove('hidden');
    activateModalFocus('start-anyway-modal', 'start-anyway-cancel-btn');
}

/**
 * #2718: confirm-then-remove for an away guest in the host's lobby.
 *
 * The gap this closes: `kick_player` has been registered server-side since
 * #659, but PR #1613 deleted the only UI that ever sent it along with the flat
 * lobby it lived in. Since then a guest who scanned, typed a name and walked
 * off holds a slot against MAX_PLAYERS — and a survivor slot in Sudden Death —
 * with no way for the host to reclaim it short of ending the game.
 *
 * Confirmation is not ceremony here: the host is holding a phone at a party,
 * the tiles are 84px apart, and the action is not undoable from the host's
 * side (the guest has to re-scan). Mirrors the #1758 modal pattern
 * (Tab-trap + focus restore, one-shot listeners, window.confirm() fallback if
 * the markup is missing).
 *
 * @param {string} playerName display name, as rendered on the tile
 */
function confirmKickPlayer(playerName) {
    if (!playerName) return;
    const message = tr('admin.kickPlayerConfirm', 'Remove {name} from the lobby?', { name: playerName });
    const send = () => {
        if (!sendAdminWs({ type: 'admin', action: 'kick_player', player_name: playerName })) {
            showError(tr('admin.home.wsReconnecting', 'Reconnecting to game server — please try again.'));
        }
    };

    const modal = document.getElementById('kick-player-modal');
    if (!modal) {
        if (window.confirm(message)) send();
        return;
    }
    // A previous open that was dismissed by Escape (or by a re-render behind
    // the overlay) still holds its click listeners; tear them down before
    // attaching a second pair, or one confirm would send two kicks.
    if (_kickModalClose) _kickModalClose();
    const msgEl = document.getElementById('kick-player-message');
    if (msgEl) msgEl.textContent = message;
    const confirmBtn = document.getElementById('kick-player-confirm-btn');
    const cancelBtn = document.getElementById('kick-player-cancel-btn');
    const backdrop = modal.querySelector('.modal-backdrop');

    function close() {
        _kickModalClose = null;
        modal.classList.add('hidden');
        deactivateModalFocus('kick-player-modal');
        confirmBtn.removeEventListener('click', onYes);
        cancelBtn.removeEventListener('click', onNo);
        if (backdrop) backdrop.removeEventListener('click', onNo);
    }
    function onYes() { close(); send(); }
    function onNo() { close(); }
    _kickModalClose = close;

    confirmBtn.addEventListener('click', onYes);
    cancelBtn.addEventListener('click', onNo);
    if (backdrop) backdrop.addEventListener('click', onNo);

    modal.classList.remove('hidden');
    // Cancel takes focus, as on every other destructive modal here — the
    // default must never be the one that removes somebody.
    activateModalFocus('kick-player-modal', 'kick-player-cancel-btn');
}

/**
 * #2718: close the remove-player modal from the shared Escape registry. Routes
 * through the open modal's own `close()` so its click listeners are dropped
 * too — Escape must leave nothing armed behind the overlay.
 */
function closeKickPlayerModal() {
    if (_kickModalClose) {
        _kickModalClose();
        return;
    }
    const modal = document.getElementById('kick-player-modal');
    if (!modal) return;
    modal.classList.add('hidden');
    deactivateModalFocus('kick-player-modal');
}

/**
 * Show end game confirmation modal (Story 9.10)
 */
function showEndGameModal() {
    const modal = document.getElementById('end-game-modal');
    if (modal) {
        modal.classList.remove('hidden');
        activateModalFocus('end-game-modal', 'end-game-cancel-btn'); // #1716
    }
}

/**
 * Close end game confirmation modal (Story 9.10)
 */
function closeEndGameModal() {
    const modal = document.getElementById('end-game-modal');
    if (modal) {
        modal.classList.add('hidden');
        deactivateModalFocus('end-game-modal'); // #1716
    }
}

/**
 * End the current game - shows confirmation modal (Story 9.10)
 */
function endGame() {
    showEndGameModal();
}

/**
 * Actually end the game after confirmation
 */
async function confirmEndGame() {
    closeEndGameModal();

    // Issue #477: Prefer WS for admin commands
    if (isAdminWsOpen()) {
        sendAdminWs({ type: 'admin', action: 'end_game' });
        return;
    }

    // Issue #569: Check for valid admin token before REST fallback
    if (!_getAdminToken()) {
        showError(BeatifyI18n.t('admin.sessionExpired'));
        return;
    }

    try {
        const response = await BeatifyAuth.fetch('/beatify/api/end-game', { method: 'POST' });
        if (response.ok) {
            adminState.cachedQRUrl = null;
            showSetupView();
        } else {
            const data = await response.json();
            // #3076: specific message first, errors.<CODE> next, server English last.
            showError(errorHeadlineAndDetail(
                data,
                window.BeatifyI18n ? BeatifyI18n.t.bind(BeatifyI18n) : null,
                'Failed to end game'
            ).message);
        }
    } catch (err) {
        console.error('End game error:', err);
        showError(tr('errors.networkRetry', 'Network error. Please try again.'));
    }
}

/**
 * Setup end game modal event listeners (Story 9.10)
 */
function setupEndGameModal() {
    const confirmBtn = document.getElementById('end-game-confirm-btn');
    const cancelBtn = document.getElementById('end-game-cancel-btn');
    const backdrop = document.querySelector('#end-game-modal .modal-backdrop');

    confirmBtn?.addEventListener('click', confirmEndGame);
    cancelBtn?.addEventListener('click', closeEndGameModal);
    backdrop?.addEventListener('click', closeEndGameModal);

    // ESC key handling added to global handler below
}

// Force-Reset Modal (#777 follow-up) — extracted to
// ./admin/sections/force-reset.js (#1589). setupResetModal is imported above;
// show/close/confirm + the _BEATIFY_LS_KEYS list are now internal to that
// module.

// ==========================================
// Rematch Functions (Issue #108)
// ==========================================

var rematchInProgress = false;  // Debounce flag

/**
 * #3947: start the next game from the end screen — the playlist the picker
 * names, or the same music again when the selection is the one just played
 * (`selectedPlaylists()` returns null then, the historic rematch).
 */
async function startNextGame() {
    if (rematchInProgress) return;  // Debounce
    rematchInProgress = true;

    // #1396 (same defect class as #1122/#1207): acquire the wake lock
    // SYNCHRONOUSLY here, inside the tap's user-activation window. The WS path
    // below just sends `rematch_game` and returns — the lock would otherwise
    // only be re-requested once the LOBBY broadcast arrives in
    // handleAdminStateUpdate(), long after the gesture is consumed, so on iOS
    // the Layer 2 NoSleep video.play() silently fails and the rematch runs with
    // a sleeping host screen. The later handleAdminStateUpdate call stays as the
    // idempotent re-affirm (guarded by _noSleepActive).
    acquireWakeLockFirst(_requestWakeLock);

    var goBtn = document.getElementById('admin-rematch');
    if (goBtn) {
        goBtn.disabled = true;
        goBtn.textContent = '⏳';
    }
    markGoButtonBusy();  // #3117: survive the next END frame's refreshPicker

    // Only a real change puts a `playlists` field on the wire.
    var playlists = selectedPlaylists();
    var body = playlists ? { playlists: playlists } : {};

    // Issue #477: Prefer WS for rematch
    if (isAdminWsOpen()) {
        sendAdminWs(Object.assign({ type: 'admin', action: 'rematch_game' }, body));
        // WS broadcast will trigger lobby view transition; a refusal comes back
        // through onRematchError.
        rematchInProgress = false;
        return;
    }

    try {
        var response = await BeatifyAuth.fetch('/beatify/api/rematch-game', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body)
        });
        if (response.ok) {
            await loadStatus();
        } else {
            var errData = await response.json();
            // #1663 item 1: transient failure → toast (was blocking alert()).
            // #3076: specific message first, errors.<CODE> next, server English last.
            showToast(errorHeadlineAndDetail(
                errData,
                window.BeatifyI18n ? BeatifyI18n.t.bind(BeatifyI18n) : null,
                (window.BeatifyI18n && BeatifyI18n.t('admin.startRematchFailed')) || 'Failed to start rematch'
            ).message);
            resetGoButton();
        }
    } catch (error) {
        console.error('Rematch failed:', error);
        showToast((window.BeatifyI18n && BeatifyI18n.t('admin.startRematchFailed')) || 'Failed to start rematch');
        resetGoButton();
    } finally {
        rematchInProgress = false;
    }
}

/**
 * Show a transient error to the user (#1663 item 1).
 * Was a blocking native alert(); now a non-blocking neon top-toast so the admin
 * can keep interacting. Setup/validation errors that need to stay put use
 * showSetupError() (inline panel-banner) instead.
 * @param {string} message
 */
function showError(message) {
    showToast(message, { type: 'error' });
}

/**
 * Show a persistent setup/validation error docked above the home Start button
 * (#1663 item 1, Variant C inline panel-banner). Used for errors the host must
 * act on before a game can start (no players, provider not supported, …) — it
 * stays in the screen-reader flow and next to the control that failed, unlike
 * the transient toast.
 * @param {string} message
 * @param {{label: string, onClick: function}} [action] - Optional way out
 *   rendered as a button in the banner (#2269).
 */
function showSetupError(message, action, detail, title) {
    // #2365: dock above the footer row, not inside it — see bannerAnchorFor.
    var anchor = bannerAnchorFor(document.getElementById('home-start-game'));
    if (!anchor) {
        // No start button in view (e.g. mid-game) — fall back to a toast. The
        // toast has no second slot, so the detail is appended inline (#2294).
        showToast(detail && detail !== message ? message + ' — ' + detail : message,
            { type: 'error' });
        return;
    }
    showBanner(message, {
        anchor: anchor,
        id: 'home-start-banner',
        title: title || (window.BeatifyI18n && BeatifyI18n.t('errors.startNotPossible')) || 'Cannot start',
        type: 'error',
        detail: detail,
        action: action,
    });
}

/**
 * The server refused a speaker switch in the lobby (#3223, design Variant C).
 *
 * The same banner as a refused start, shown as soon as the switch is refused
 * instead of only at "Start game": the reason from the existing error texts,
 * then which speaker the game stays on, and "Select Speaker" back to wizard
 * step 1. media-players.js has already put the selection back.
 * @param {object} data - the update-lobby rejection body.
 */
function showSpeakerRejected(data, opts) {
    const text = speakerRejectedText(
        data,
        adminState.mediaPlayers,
        window.BeatifyI18n ? BeatifyI18n.t.bind(BeatifyI18n) : null
    );
    window.BeatifyHome?.refresh?.();
    const phase = adminState.currentGame && adminState.currentGame.phase;
    if (SPEAKER_BANNER_GAME_PHASES.includes(phase)) {
        // #3236: the page re-sent the stored speaker by itself (reload). The
        // host did nothing, so the silent revert is all that happens.
        if (opts && opts.auto) return;
        showInGameSpeakerBanner(text);
        return;
    }
    showSetupError(
        text.message,
        {
            label: tr('admin.selectMediaPlayer', 'Select Speaker'),
            onClick: () => openSetupStepOne(window),
        },
        undefined,
        text.title
    );
}

/**
 * A refused speaker switch during PLAYING / REVEAL (#3236, design Variant A).
 *
 * The #3223 banner, docked above the fixed control bar instead of the Start
 * button that does not exist mid-game. It lives inside #admin-control-bar, the
 * one control area both PLAYING and REVEAL show, so it survives the phase
 * change with it. No "Select Speaker" button: the speaker list is only reachable
 * through the setup wizard, which would leave the game screen. Removed by its
 * own ×, a speaker switch that works, or the game leaving PLAYING/REVEAL/PAUSED.
 * @param {{title: string, message: string}} text - from speakerRejectedText.
 */
function showInGameSpeakerBanner(text) {
    var bar = document.getElementById('admin-control-bar');
    if (!bar) {
        showToast(text.message, { type: 'error' });
        return;
    }
    var banner = showBanner(text.message, {
        parent: bar,
        id: INGAME_SPEAKER_BANNER_ID,
        title: text.title,
        type: 'error',
    });
    if (banner) banner.classList.add('beatify-banner--docked');
}

/**
 * Drop the in-game speaker banner once the game is no longer running (#3236).
 * PAUSED keeps it: the control bar is hidden there and comes back with it.
 * @param {string} phase
 */
function syncInGameSpeakerBanner(phase) {
    if (!SPEAKER_BANNER_GAME_PHASES.includes(phase) && phase !== 'PAUSED') {
        clearBanner(INGAME_SPEAKER_BANNER_ID);
    }
}

/** A speaker switch worked: both refusal banners are stale (#3223, #3236). */
function clearSpeakerRejectedBanners() {
    clearBanner('home-start-banner');
    clearBanner(INGAME_SPEAKER_BANNER_ID);
}

/**
 * Start failed because the speaker is gone (#2269 / #2263).
 *
 * This used to be a transient toast: it named the problem, offered nothing, and
 * disappeared. Dock it above the Start button that failed and put the speaker
 * list one tap away: wizard step 1 (#3160 — the legacy #media-players section
 * is hidden in the home view, so it cannot be the target).
 * @param {string} message
 */
function showSpeakerSetupError(message) {
    showSetupError(message, {
        label: (window.BeatifyI18n && BeatifyI18n.t('admin.selectMediaPlayer')) || 'Select Speaker',
        onClick: () => openSetupStepOne(window),
    });
}


// ==========================================
// Admin Join Functions (Story 3.5)
// ==========================================

/**
 * Open admin join modal
 */
function openAdminJoinModal() {
    // Issue #477: If already joined inline, just show a toast
    if (adminState.isPlaying && adminState.adminPlayerName) {
        // #2507: `|| fallback` never fires — t() returns the key itself on a
        // miss, never a falsy value — so tapping Join twice showed the literal
        // "admin.alreadyJoined". The key now exists in all six locales, with
        // the name as a parameter; English is the backstop for a locale that
        // ever lacks it, and test_i18n_keys_exist_2507.py is the guard.
        showError(utils.t('admin.alreadyJoined', { name: adminState.adminPlayerName }));
        return;
    }

    // Fix #228: If admin was already a player (sessionStorage has their name)
    // and no WS available, redirect to player page as fallback.
    if (!isAdminWsOpen()) {
        var adminName = null;
        try { adminName = sessionStorage.getItem('beatify_admin_name'); } catch(e) {}
        if (adminName && adminState.currentGame && adminState.currentGame.game_id) {
            window.location.href = '/beatify/play?game=' + encodeURIComponent(adminState.currentGame.game_id);
            return;
        }
    }

    const modal = document.getElementById('admin-join-modal');
    if (modal) {
        // #1579: always reopen in the idle state. Without this, a button left
        // disabled on "Joining…"/"Connecting…" by a prior attempt (NAME_TAKEN /
        // NAME_INVALID error, or a WS reconnect that closed the modal mid-join)
        // stayed visible on the next open, so the user couldn't retry cleanly.
        resetAdminJoinModalState();
        modal.classList.remove('hidden');
        document.getElementById('admin-name-input')?.focus();
    }
}

/**
 * #1579: Reset the join button + label + inline error back to the idle state.
 * Single source of truth for "idle" so open, close and the error path all agree:
 * label is "Join", and the button is enabled only when the current input holds a
 * valid name (non-empty, ≤20 chars). Does NOT clear the typed name — the caller
 * decides that (close clears it; open/error-retry keeps it so the user can edit).
 */
function resetAdminJoinModalState() {
    const nameInput = document.getElementById('admin-name-input');
    const joinBtn = document.getElementById('admin-join-btn');
    const errorMsg = document.getElementById('admin-name-error');
    if (joinBtn) {
        joinBtn.textContent = BeatifyI18n.t('admin.join');
        const name = nameInput ? nameInput.value.trim() : '';
        joinBtn.disabled = !adminJoinNameValid(name);
    }
    if (errorMsg) {
        errorMsg.classList.add('hidden');
        errorMsg.textContent = '';
    }
}

/**
 * #3391: the server refused the host's name (NAME_TAKEN / NAME_INVALID). The
 * home-mode join closes the modal as soon as it sends, so the refusal arrives
 * after the field is gone. Bring the modal back holding the name, with the
 * server's reason under the field and the field focused and marked, so the host
 * types the fix straight away instead of reading a toast and starting over.
 * @returns {boolean} false when there is no join modal on this page
 */
function showAdminJoinRejected(name, message) {
    const modal = document.getElementById('admin-join-modal');
    const nameInput = document.getElementById('admin-name-input');
    const errorMsg = document.getElementById('admin-name-error');
    if (!modal || !nameInput || !errorMsg) return false;
    cancelJoinWait();
    if (name && !nameInput.value) nameInput.value = name;
    resetAdminJoinModalState();
    errorMsg.textContent = message;
    errorMsg.classList.remove('hidden');
    modal.classList.remove('hidden');
    markNameRejected(nameInput);
    return true;
}

/**
 * Close admin join modal
 */
function closeAdminJoinModal() {
    // #3059: a join still waiting for the socket must not fire after Cancel.
    cancelJoinWait();
    const modal = document.getElementById('admin-join-modal');
    if (modal) {
        modal.classList.add('hidden');
    }
    // Reset form — clear the name, then converge on the shared idle state.
    const nameInput = document.getElementById('admin-name-input');
    if (nameInput) nameInput.value = '';
    clearNameRejected(nameInput);
    resetAdminJoinModalState();
}

/**
 * Setup admin join modal and button handlers
 */
function setupAdminJoin() {
    const cancelBtn = document.getElementById('admin-cancel-btn');
    const joinBtn = document.getElementById('admin-join-btn');
    const nameInput = document.getElementById('admin-name-input');
    const backdrop = document.querySelector('#admin-join-modal .modal-backdrop');

    cancelBtn?.addEventListener('click', closeAdminJoinModal);
    backdrop?.addEventListener('click', closeAdminJoinModal);

    // #2627: the field caps at the same number the server does — set from the
    // shared constant rather than a `maxlength` attribute in admin.html, which
    // no server-side change could have reached.
    if (nameInput) nameInput.maxLength = MAX_NAME_LENGTH;

    nameInput?.addEventListener('input', function() {
        clearNameRejected(this);  // #3391
        joinBtn.disabled = !adminJoinNameValid(this.value.trim());
    });

    nameInput?.addEventListener('keypress', function(e) {
        if (e.key === 'Enter' && !joinBtn.disabled) {
            handleAdminJoin();
        }
    });

    joinBtn?.addEventListener('click', handleAdminJoin);

    // #1402 B7: Escape handled by the consolidated setupModalEscapeHandler().
    // (Story 9.10: end-game-modal kept here too.) Each closes only the topmost
    // visible modal now, so a single Escape no longer fires both close fns.
    registerModalClose('admin-join-modal', closeAdminJoinModal);
    registerModalClose('end-game-modal', closeEndGameModal);
    // #2718: Escape must back out of "Remove player?" like every other modal.
    registerModalClose('kick-player-modal', closeKickPlayerModal);
    // #2646: Escape on the "End round N" card means "let it keep playing" — the
    // one choice of the three that changes nothing.
    registerModalClose('round-end-modal', closeRoundEndChoice);
}

/**
 * Handle admin join button click
 */
function handleAdminJoin() {
    const nameInput = document.getElementById('admin-name-input');
    const joinBtn = document.getElementById('admin-join-btn');
    const name = nameInput?.value.trim();

    if (!name) return;

    cancelJoinWait(); // #3059: never leave an earlier pending wait armed
    joinBtn.disabled = true;
    joinBtn.textContent = BeatifyI18n.t('game.joining');

    const inHomeMode = document.body.classList.contains('home-mode');
    const wsOpen = isAdminWsOpen();

    // Home-view path: keep admin on the new view. adminWs is already
    // authenticated via admin_connect; sending a join on the same socket
    // registers this ws as a player too (handle_join adds it to
    // game_state.players + set_admin). State broadcast then feeds back
    // through handleAdminStateUpdate → showLobbyView → BeatifyHome.renderSession
    // so the admin shows up in the player list without navigating away.
    if (inHomeMode) {
        const sendJoin = async () => {
            try {
                sessionStorage.setItem('beatify_admin_name', name);
                sessionStorage.setItem('beatify_is_admin', 'true');
                adminState.adminPlayerName = name;
                // #998: server validates ha_token before granting the admin
                // claim. Without this field handle_join returns ERR_UNAUTHORIZED
                // ("Home Assistant login required to host") and the host's
                // name never appears in the player list — even with a fresh
                // OAuth login, because admin_connect's ha_token doesn't carry
                // over to subsequent messages on the same socket. Match the
                // pattern player-core.js:459 uses.
                const token = await BeatifyAuth.ensureAuthenticated();
                sendAdminWs({
                    type: 'join',
                    name: name,
                    is_admin: true,
                    ha_token: token,
                });
                closeAdminJoinModal();
            } catch (err) {
                console.error('Admin join (home-mode) failed:', err);
                joinBtn.disabled = false;
                joinBtn.textContent = BeatifyI18n.t('admin.join');
            }
        };
        if (wsOpen) {
            sendJoin();
        } else {
            // WS not yet open — page just loaded, or auto-reconnect is in flight.
            // Do NOT fall through to the legacy /play redirect: that breaks the
            // "admin stays on home-view" promise and surfaces "No active game
            // found" when adminState.currentGame.game_id is stale. Instead, nudge the WS
            // open and send the join once it's ready.
            //
            // #814: bumped timeout from 5s to 20s. After a fresh HA restart
            // the WS server can take ~10s to be ready and 5s was tripping
            // false-positive "Reconnecting to game server" alerts. Also
            // moved the error from a native alert() into an inline message
            // on the modal, so the user can keep their typed name and just
            // click Join again.
            connectAdminWebSocket();
            joinBtn.textContent = (BeatifyI18n.t('admin.connecting') || 'Connecting…');
            const errorEl = document.getElementById('admin-name-error');
            if (errorEl) {
                errorEl.classList.add('hidden');
                errorEl.textContent = '';
            }
            // #3059: the wait is owned by join-wait.js so closeAdminJoinModal()
            // can cancel it; it also stops on its own once the modal is hidden.
            startJoinWait({
                isOpen: isAdminWsOpen,
                isModalVisible: () => {
                    const m = document.getElementById('admin-join-modal');
                    return !!m && !m.classList.contains('hidden');
                },
                onReady: sendJoin,
                onTimeout: () => {
                    joinBtn.disabled = false;
                    joinBtn.textContent = BeatifyI18n.t('admin.join') || 'Join';
                    if (errorEl) {
                        errorEl.textContent = BeatifyI18n.t('admin.home.wsReconnecting') ||
                            'Reconnecting to game server — please try again.';
                        errorEl.classList.remove('hidden');
                    } else {
                        // No error element on this modal — fall back to alert.
                        showError(BeatifyI18n.t('admin.home.wsReconnecting') ||
                            'Reconnecting to game server — please try again.');
                    }
                }
            });
        }
        return;
    }

    // Legacy path (#653): redirect to the player page for the full game
    // experience — used when home-mode is off (e.g. rematch flow that
    // bypasses home-view) or the admin WS isn't ready.
    try {
        sessionStorage.setItem('beatify_admin_name', name);
        sessionStorage.setItem('beatify_is_admin', 'true');

        const gameId = adminState.currentGame?.game_id;
        if (gameId) {
            window.location.href = '/beatify/play?game=' + encodeURIComponent(gameId);
        } else {
            showError(BeatifyI18n.t('admin.noActiveGame'));
            joinBtn.disabled = false;
            joinBtn.textContent = BeatifyI18n.t('admin.join');
        }
    } catch (err) {
        console.error('Admin join failed:', err);
        joinBtn.disabled = false;
        joinBtn.textContent = BeatifyI18n.t('admin.join');
    }
}

// #1867/#2583: the flat-admin language, difficulty and artist-challenge
// controls lived here — `setupLanguageSelector`, `setLanguage`,
// `updateLanguageButtons`, `setupDifficultySelector`, `setDifficulty`,
// `updateDifficultyButtons`, `updateLobbyDifficultyBadge` and
// `setupArtistChallengeToggle`, together with the timer selector removed
// in #1867. They bound to `.lang-btn`, `.timer-btn` and `.difficulty-btn`,
// none of which appear in any template: admin.html uses `.chip[data-lang]`
// / `.chip[data-difficulty]`, wired in admin/sections/game-settings.js,
// and the artist-challenge checkbox is bound there too. Not one of them
// had a caller, and esbuild already dropped them from admin.min.js — so
// nothing shipped changes here. The matching `.lang-btn*`,
// `.timer-btn*` and `.difficulty-btn*` rules in styles.css go with them.

// ==========================================
// Lobby Player List Functions (Story 16.8)
// ==========================================

// t() moved to BeatifyUtils

/**
 * Render player list in admin lobby (analytics grid layout)
 * @param {Array} players - Array of player objects from game state
 */
function renderLobbyPlayers(players) {
    players = players || [];

    // Mirror live player updates into the home-view pill row. If BeatifyHome
    // is active, this keeps the Variant A landing in sync with the real lobby.
    if (window.BeatifyHome && typeof window.BeatifyHome.renderPlayers === 'function') {
        window.BeatifyHome.renderPlayers(players);
    }
}

// #3390: when did the poll last get an answer, and the line that says so.
const lobbyFreshness = createLobbyFreshness({ thresholdMs: 10000 });

function setLobbyStaleLine(seconds) {
    const el = typeof document !== 'undefined' && typeof document.getElementById === 'function'
        ? document.getElementById('home-players-stale') : null;
    if (!el || !el.classList) return;
    if (seconds == null) {
        el.classList.add('hidden');
        return;
    }
    el.textContent = '⚠️ ' + tr(
        'admin.home.playersStale',
        "Player list last updated {seconds} s ago. Home Assistant isn't answering; the list catches up on its own.",
        { seconds }
    );
    el.classList.remove('hidden');
}

/**
 * Start polling for lobby state updates
 */
function startLobbyPolling() {
    // Clear any existing interval
    stopLobbyPolling();
    lobbyFreshness.reset();

    // Poll every 3 seconds (balanced between responsiveness and server load)
    lobbyPollingInterval = setInterval(async function() {
        if (adminState.currentView !== 'lobby') {
            stopLobbyPolling();
            return;
        }

        try {
            var response = await BeatifyAuth.fetch('/beatify/api/status');
            if (!response.ok) throw new Error('HTTP ' + response.status);

            var status = await response.json();
            lobbyFreshness.ok();
            setLobbyStaleLine(null);
            if (status.active_game && status.active_game.players) {
                renderLobbyPlayers(status.active_game.players);
            }
        } catch (err) {
            // #3390: say that the list is old instead of freezing silently.
            console.error('Lobby polling error:', err);
            setLobbyStaleLine(lobbyFreshness.fail());
        }
    }, 3000);
}

/**
 * Stop polling for lobby state updates
 */
function stopLobbyPolling() {
    if (lobbyPollingInterval) {
        clearInterval(lobbyPollingInterval);
        lobbyPollingInterval = null;
    }
    setLobbyStaleLine(null);
}

// ============================================
// Playlist Requests (Story 44)
// ============================================

/**
 * Setup event handlers for playlist request modal
 */
function setupPlaylistRequests() {
    const requestModal = document.getElementById('request-modal');
    const successModal = document.getElementById('request-success-modal');
    const urlInput = document.getElementById('spotify-url-input');
    const urlError = document.getElementById('spotify-url-error');
    const submitBtn = document.getElementById('request-submit-btn');

    // #1138 cleanup: the #request-playlist-btn open-modal listener was removed
    // along with the legacy flat #my-requests section that hosted the button.
    // The Request Custom Playlist modal is opened by the live wizard
    // (#wiz-request-playlist) and the Playlist Hub (onRequestClick) instead.

    // Close request modal
    document.getElementById('request-cancel-btn')?.addEventListener('click', () => {
        closeRequestModal();
    });

    // Close on backdrop click
    requestModal?.querySelector('.modal-backdrop')?.addEventListener('click', () => {
        closeRequestModal();
    });

    // #1402 B7: request modal previously had no Escape support — register it
    // (closeRequestModal is a hoisted fn declaration further down this scope).
    registerModalClose('request-modal', closeRequestModal);

    // URL input validation
    urlInput?.addEventListener('input', () => {
        const url = urlInput.value.trim();
        const isValid = window.PlaylistRequests?.isValidSpotifyUrl(url);

        if (url && !isValid) {
            urlInput.classList.add('input-error');
            urlError?.classList.remove('hidden');
        } else {
            urlInput.classList.remove('input-error');
            urlError?.classList.add('hidden');
        }

        if (submitBtn) {
            submitBtn.disabled = !isValid;
        }
    });

    // Submit request
    submitBtn?.addEventListener('click', async () => {
        const url = urlInput?.value.trim();
        if (!url || !window.PlaylistRequests?.isValidSpotifyUrl(url)) return;

        // Show loading state
        submitBtn.classList.add('btn--loading');
        submitBtn.disabled = true;

        try {
            const result = await window.PlaylistRequests.submitRequest(url);

            // Close request modal
            closeRequestModal();

            // Show success modal
            const successName = document.getElementById('request-success-name');
            if (successName) {
                successName.textContent = result.playlist_name;
            }
            successModal?.classList.remove('hidden');

            // Refresh the requests list
            await renderRequestsList();

        } catch (error) {
            console.error('Failed to submit request:', error);
            urlInput?.classList.add('input-error');
            if (urlError) {
                // Map worker error.code (e.g. "github_error") to a localized hint
                // via BeatifyI18n. Worker uses lower_snake codes; i18n keys are
                // UPPER_SNAKE under errors.* (#835 follow-up).
                let hint = null;
                if (error.code && window.BeatifyI18n) {
                    const key = 'errors.' + String(error.code).toUpperCase();
                    const translated = BeatifyI18n.t(key);
                    if (translated && translated !== key) hint = translated;
                }
                urlError.textContent = hint || error.message || 'Failed to submit request';
                urlError.classList.remove('hidden');
            }
        } finally {
            submitBtn.classList.remove('btn--loading');
            // Re-enable based on input validity
            const isValid = window.PlaylistRequests?.isValidSpotifyUrl(urlInput?.value.trim() || '');
            submitBtn.disabled = !isValid;
        }
    });

    // Close success modal
    document.getElementById('request-success-close-btn')?.addEventListener('click', () => {
        successModal?.classList.add('hidden');
    });

    successModal?.querySelector('.modal-backdrop')?.addEventListener('click', () => {
        successModal?.classList.add('hidden');
    });

    function closeRequestModal() {
        requestModal?.classList.add('hidden');
        if (urlInput) {
            urlInput.value = '';
            urlInput.classList.remove('input-error');
        }
        urlError?.classList.add('hidden');
        if (submitBtn) {
            submitBtn.disabled = true;
            submitBtn.classList.remove('btn--loading');
        }
    }
}

/**
 * Initialize playlist requests display.
 *
 * #939: previously also polled GitHub for issue-status updates, but that
 * fetch ran from the browser straight to api.github.com — unauthenticated,
 * rate-limited, and 403-spamming the console. Removed; the request list
 * still loads from the Beatify backend.
 */
async function initPlaylistRequests() {
    // Render existing requests (loads from backend)
    await renderRequestsList();
}

// REQUEST_STATUS_LABELS + buildRequestRowHtml moved to ./admin/util.js (#1279 step 2)

/**
 * Render the list of playlist requests
 */
async function renderRequestsList() {
    if (!window.PlaylistRequests) return;

    // #1589 dead-selector cleanup: the legacy flat #my-requests section
    // (list / empty-state / summary) was removed from admin.html; the home-view
    // request modal is now the sole surface. The backend load is kept for its
    // refresh side-effect; all DOM rendering below the old null guard was dead.
    // #3390: a failed load now rejects instead of pretending the list is
    // empty. Nothing on this page draws the list, so a failure only logs.
    try {
        await window.PlaylistRequests.getRequestsForDisplayAsync();
    } catch (e) {
        console.warn('[Beatify] playlist requests did not load:', e);
    }
}

// ============================================
// PWA Install Button (#226)
// ============================================

/**
 * Explicit PWA install prompt — shows the 📲 item in the header ⋯ menu (#3800).
 * Android: captures beforeinstallprompt → native install dialog.
 * iOS Safari: shows manual "Add to Home Screen" hint.
 * Hidden when already installed (standalone mode).
 */
(function initPwaInstall() {
    const btn = document.getElementById('pwa-install-btn');
    const iosHint = document.getElementById('pwa-ios-hint');
    const iosClose = document.getElementById('pwa-ios-hint-close');
    if (!btn) return;

    // Already installed — stay hidden
    if (window.matchMedia('(display-mode: standalone)').matches ||
        window.navigator.standalone === true) {
        return;
    }

    let deferredPrompt = null;

    // Android / Chrome: capture the install prompt
    window.addEventListener('beforeinstallprompt', (e) => {
        e.preventDefault();
        deferredPrompt = e;
        btn.classList.remove('hidden');
    });

    // Hide after successful install
    window.addEventListener('appinstalled', () => {
        btn.classList.add('hidden');
        deferredPrompt = null;
        if (iosHint) iosHint.classList.add('hidden');
    });

    // iOS Safari detection — show button for manual instructions
    const isIos = /iphone|ipad|ipod/i.test(navigator.userAgent);
    const isSafari = /safari/i.test(navigator.userAgent) && !/chrome|crios|fxios/i.test(navigator.userAgent);
    if (isIos && isSafari) {
        btn.classList.remove('hidden');
    }

    btn.addEventListener('click', async () => {
        if (deferredPrompt) {
            deferredPrompt.prompt();
            const { outcome } = await deferredPrompt.userChoice;
            debug('[PWA] Install outcome:', outcome);
            deferredPrompt = null;
            if (outcome === 'accepted') {
                btn.classList.add('hidden');
            }
        } else if (isIos && iosHint) {
            iosHint.classList.remove('hidden');
        }
    });

    // Close iOS hint
    if (iosClose && iosHint) {
        iosClose.addEventListener('click', () => {
            iosHint.classList.add('hidden');
        });
    }
})();

// ============================================
// Issue #477: Admin Game Phase Views
// ============================================
// (#1279 step 3: connectAdminWebSocket + handleAdminWsMessage moved to
// ./admin/api.js. They call back into admin.js via the initAdminApi() deps —
// notably handleAdminStateUpdate below.)
/**
 * Handle game state update from WebSocket — route to correct phase view.
 *
 * #1584: this rebuilds leaderboard + result cards + reveal in one shot, so a
 * burst of `state` broadcasts (many players / fast rounds) used to repaint the
 * whole view on every frame and janked weak hosts. The public entry point is
 * now the thin `handleAdminStateUpdate` wrapper below — it coalesces a burst
 * onto the next animation frame (rendering only the LATEST payload, so the
 * final state is never dropped) and skips the repaint when the payload is
 * byte-identical to what's already on screen. The heavy render itself is
 * unchanged.
 */
function renderAdminState(data) {
    // #1765: re-attach the per-player fields (score/connected/eliminated/…) the
    // server no longer duplicates into every slim in-round leaderboard entry,
    // joining from data.players by name so every admin leaderboard render is
    // unchanged. Hydrate into a shallow copy (non-destructive → the END final
    // leaderboard passes through) and store that as the current game.
    if (data && data.leaderboard) {
        data = Object.assign({}, data, {
            leaderboard: utils.hydrateLeaderboard(data.leaderboard, data.players)
        });
    }
    adminState.currentGame = data;

    // #3370: read before any view draws, like the phone and the TV.
    if (_adminMotionGate && data && data.phase) _adminMotionGate.enter(data.phase, data.round);
    if (!data || data.phase !== 'REVEAL') clearAdminYearHold();

    // Restore adminState.isPlaying state from player list (survives page reload)
    if (data.players && !adminState.isPlaying) {
        var adminInList = data.players.find(function(p) { return p.is_admin; });
        if (adminInList) {
            adminState.isPlaying = true;
            adminState.adminPlayerName = adminState.adminPlayerName || adminInList.name;
            try { sessionStorage.setItem('beatify_admin_name', adminInList.name); } catch(e) {}
        }
    }

    // #660: Update playing mode banner
    updatePlayingModeBanner();

    // #647: Wake lock for all active game phases
    if (['LOBBY', 'PLAYING', 'REVEAL', 'PAUSED'].includes(data.phase)) {
        _requestWakeLock();
    } else {
        _releaseWakeLock();
    }

    // Hide all phase sections first
    var sections = ['setup-container',
                    'admin-playing-section', 'admin-reveal-section', 'admin-end-section',
                    'admin-control-bar'];
    sections.forEach(function(id) {
        var el = document.getElementById(id);
        if (el) el.classList.add('hidden');
    });

    // #1048: leaving REVEAL — make sure the auto-advance countdown is torn
    // down so the sticky Next button restores its icon for other phases.
    if (data.phase !== 'REVEAL') {
        _stopRevealAdvanceCountdown();
        closeRoundSettings();  // #2586
        renderAdminCloseCalls(null);  // #3947: hide the close calls, stop the ring
    }
    // #3947: the next end screen asks for fresh tiles — by then the playlist
    // just played is a different one.
    if (data.phase !== 'END') invalidateNextPlaylists();

    // Also hide setup sections
    setupSections.forEach(function(id) {
        var el = document.getElementById(id);
        if (el) el.classList.add('hidden');
    });

    // #651: Hide start button and validation messages (outside setupSections)
    document.getElementById('start-game')?.classList.add('hidden');
    document.getElementById('playlist-validation-msg')?.classList.add('hidden');
    document.getElementById('media-player-validation-msg')?.classList.add('hidden');

    // Home-view is the LOBBY landing. Once the game advances to PLAYING /
    // REVEAL / PAUSED / END, exit home-mode so the admin-playing-section
    // and admin-control-bar render cleanly instead of overlapping the QR.
    if (data.phase && data.phase !== 'LOBBY' && window.BeatifyHome) {
        window.BeatifyHome.exit();
    }
    // Symmetric re-entry: rematch creates a new LOBBY after END. home-mode
    // was exited on LOBBY → PLAYING, so if we're coming back to LOBBY (e.g.
    // Revanche), restore it so the admin lands back on the home-view (QR +
    // player chips) instead of the legacy #lobby-section.
    if (data.phase === 'LOBBY' && window.BeatifyHome &&
        !document.body.classList.contains('home-mode')) {
        window.BeatifyHome.enter();
    }

    // #3236: a refused mid-game speaker stays until the game ends.
    syncInGameSpeakerBanner(data.phase);

    // #2645: the Pause key's label follows the phase, and the PLAYING branch
    // below can return early (handing over to the player view), so it is set
    // before the switch rather than inside it.
    _renderPauseControl(data);

    switch (data.phase) {
        case 'LOBBY':
            showLobbyView(data);
            break;
        case 'PLAYING':
            // If the admin has joined as a player, flip them to the player UI
            // automatically instead of staying on the admin-playing view. The
            // player page carries its own slim admin-control-bar, so control
            // isn't lost — and the "Admin View" exit is available on /play.
            // Require adminState.adminSessionId so /play can reconnect via session_id
            // rather than a racey fresh join (ERR_NAME_TAKEN otherwise).
            if (adminState.adminPlayerName && adminState.adminSessionId && adminState.currentGame && adminState.currentGame.game_id) {
                handleSwitchToPlayerView();
                return;
            }
            showAdminPlayingView(data);
            break;
        case 'REVEAL':
            showAdminRevealView(data);
            break;
        case 'END':
            showAdminEndView(data);
            break;
        case 'PAUSED':
            showAdminPausedView(data);
            break;
        default:
            showSetupView();
    }
}

// #1584: coalesce bursts of state broadcasts into one render/frame, latest
// payload wins (final state always rendered), and skip when nothing changed.
// #1659: the dirty-check is `adminStateEqual` (admin/util.js) — it strips the
// volatile timestamp keys before comparing, so a broadcast that differs only
// by a re-stamped `deadline` / `reveal_started_at` still skips the repaint.
const _scheduleAdminRender = createRenderCoalescer(renderAdminState, {
    isEqual: adminStateEqual,
});

/**
 * Public entry point for a game-state update (WS `state` broadcast or a
 * programmatic refresh). Coalesces the heavy `renderAdminState` — see its
 * doc-comment for the #1584 rationale.
 */
function handleAdminStateUpdate(data) {
    // Keep the live game-state pointer fresh synchronously (other async code
    // reads adminState.currentGame between broadcasts); only the heavy DOM
    // render is deferred and coalesced. renderAdminState re-assigns the same
    // value when it flushes — idempotent.
    adminState.currentGame = data;
    // #2646: re-anchor "how much of the round is left" on every broadcast, in
    // every phase. It decides whether Next asks first, and a non-PLAYING
    // payload clears the anchor so the reveal's Next never does.
    noteRoundState(data);
    // #2621: keep the join URL alive past the lobby. It used to be captured only
    // by the home-view renderer, so a host who reloaded mid-game had a cache of
    // null and the invite modal opened onto nothing. The serializer sends
    // join_url in LOBBY, PLAYING and REVEAL (game/serializers.py), so take it
    // from the state frame itself.
    if (data && data.join_url) adminState.cachedQRUrl = data.join_url;
    // #1715: a fresh state broadcast means the last in-game control command was
    // processed — release the in-flight guard so Next/Stop/Volume are live again.
    releaseAllAdminControls();
    // #3796: the release above re-enables Next; keep it off while a song start
    // is pending and mirror a stopped song on the Stop key.
    _songNotice.sync(data);
    _scheduleAdminRender(data);
}

// ---- #660: Playing mode banner + switch button ----

/**
 * Show/hide the "You're playing as {name}" banner on admin page.
 */
function updatePlayingModeBanner() {
    var bannerIds = ['admin-playing-banner', 'admin-reveal-playing-banner'];
    var nameIds = ['admin-playing-name', 'admin-reveal-playing-name'];

    bannerIds.forEach(function(id, i) {
        var banner = document.getElementById(id);
        if (!banner) return;
        if (adminState.isPlaying && adminState.adminPlayerName) {
            var nameEl = document.getElementById(nameIds[i]);
            if (nameEl) nameEl.textContent = adminState.adminPlayerName;
            banner.classList.remove('hidden');
        } else {
            banner.classList.add('hidden');
        }
    });
}

/**
 * Handle switch-to-player-view button click (#660).
 */
function handleSwitchToPlayerView() {
    var gameId = adminState.currentGame && adminState.currentGame.game_id;
    if (gameId && adminState.adminPlayerName) {
        try {
            sessionStorage.setItem('beatify_admin_name', adminState.adminPlayerName);
            sessionStorage.setItem('beatify_is_admin', 'true');
            if (adminState.adminSessionId) {
                sessionStorage.setItem('beatify_session', adminState.adminSessionId);
            }
        } catch(e) {}
        // Pass session_id in the URL so /play can reconnect via
        // {type:'reconnect'} — avoids the name-collision race where the
        // old admin WS hasn't disconnected yet and the fresh join gets
        // ERR_NAME_TAKEN from player_registry.add_player.
        var url = '/beatify/play?game=' + encodeURIComponent(gameId);
        if (adminState.adminSessionId) {
            url += '&session=' + encodeURIComponent(adminState.adminSessionId);
        }
        window.location.href = url;
    }
}

// Wire up switch buttons
document.getElementById('switch-to-player-view')?.addEventListener('click', handleSwitchToPlayerView);
document.getElementById('switch-to-player-view-reveal')?.addEventListener('click', handleSwitchToPlayerView);

// ---- PLAYING phase view (#653: mirrors player layout) ----

function showAdminPlayingView(data) {
    var section = document.getElementById('admin-playing-section');
    if (!section) return;
    section.classList.remove('hidden');

    // #805: clear any pause-recovery banner left over from a prior PAUSED phase.
    _hidePauseRecoveryBanner();
    // #2645: and the host-pause announcement, for the same reason — both live
    // inside this section and would otherwise survive into the next round.
    _hideHostPausePanel();

    // Show fixed control bar (matches player admin-control-bar)
    var controlBar = document.getElementById('admin-control-bar');
    if (controlBar) controlBar.classList.remove('hidden');

    // #2621: invite button in the round header — only once a join URL is known.
    syncInviteTriggers();

    // #3947: the party-lights line above the round (only when configured).
    renderAdminPartyLights(data);

    // Round info (player-style separate spans)
    var roundEl = document.getElementById('admin-current-round');
    var totalEl = document.getElementById('admin-total-rounds');
    if (roundEl) roundEl.textContent = data.round || '?';
    if (totalEl) totalEl.textContent = data.total_rounds || '?';
    // #2958: no round cap → "Round 7" without the song-pool size.
    if (roundEl && window.BeatifyUtils && window.BeatifyUtils.applyRoundTotal) {
        window.BeatifyUtils.applyRoundTotal(roundEl.parentElement, data);
    }

    // Difficulty badge
    var diffBadge = document.getElementById('admin-game-difficulty-badge');
    if (diffBadge && data.difficulty) {
        diffBadge.textContent = data.difficulty.charAt(0).toUpperCase() + data.difficulty.slice(1);
    }

    // Album cover (large centered)
    var artEl = document.getElementById('admin-album-art');
    if (artEl && data.song && data.song.album_art) artEl.src = data.song.album_art;

    // Admin-only song details (year, fun fact) — only for spectator admin (#660).
    // Fair-play guard: hide if the admin is a participant. We OR three signals
    // so a reconnect race can't open a spoiler leak (#882):
    //   - adminState.isPlaying            — runtime flag, but resets to false on reconnect
    //                            until the player list is re-processed
    //   - sessionStorage name  — set the moment the admin joins as a player;
    //                            survives reload/reconnect, the durable signal
    //   - players[].is_admin   — the incoming list, may briefly lag
    // If ANY says "participant", spoilers stay hidden. A genuine spectator
    // never sets beatify_admin_name, so this can't wrongly hide from them.
    var yearEl = document.getElementById('admin-song-year');
    var factEl = document.getElementById('admin-song-funfact');
    var adminJoinedAsPlayer = false;
    try { adminJoinedAsPlayer = !!sessionStorage.getItem('beatify_admin_name'); } catch (e) { /* ignore */ }
    var adminIsParticipant = adminState.isPlaying
        || adminJoinedAsPlayer
        || (data.players || []).some(function(p) { return p.is_admin; });
    if (data.song) {
        data_song_cache = data.song;
        // The reveal payload flags library songs without carrying a URI, so
        // the host can correct the year from the spectator view too.
        if (data.song.is_library) {
            _renderLibraryFixButton(
                { uri_ma_library: null, is_library: true, year: data.song.year },
                document.getElementById('admin-song-year')
            );
        }
    }
    if (data.admin_song && !adminIsParticipant) {
        if (yearEl) {
            if (data.admin_song.year) {
                yearEl.textContent = '📅 ' + data.admin_song.year;
                yearEl.classList.remove('hidden');
            } else { yearEl.classList.add('hidden'); }
        }
        // Crate Digger: this song came from the host's OWN library, so a
        // wrong year is theirs to fix rather than to report to whoever
        // published a playlist. Offer the correction right where the year is
        // shown — the moment they notice it, with the song still playing.
        _renderLibraryFixButton(data.admin_song, yearEl);
        if (factEl) {
            var lang = BeatifyI18n.getLanguage();
            var fact = (lang !== 'en' && data.admin_song['fun_fact_' + lang])
                ? data.admin_song['fun_fact_' + lang] : data.admin_song.fun_fact;
            if (fact) {
                factEl.textContent = '💡 ' + fact;
                factEl.classList.remove('hidden');
            } else { factEl.classList.add('hidden'); }
        }
    } else {
        // Hide spoilers when admin is playing (fair play) (#660)
        if (yearEl) yearEl.classList.add('hidden');
        if (factEl) factEl.classList.add('hidden');
    }

    // Countdown timer (big centered, player style)
    // #3199: a pending intro splash holds it, as on the TV (#3027) — the
    // deadline in the frame is only a placeholder until the host confirms.
    if (data.song_timer === true) {
        // #4299: the "♪ Song" timer has no countdown to show.
        holdAdminCountdown(null);
        var songTimerEl = document.getElementById('admin-timer');
        if (songTimerEl) songTimerEl.textContent = '♪';
    } else if (data.intro_splash_pending) {
        holdAdminCountdown(data.round_duration);
    } else {
        startAdminCountdown(data.deadline, data.server_now_ms);
    }

    // Submission tracker (player dot format)
    renderAdminSubmissionDots(data.players);

    // Banners
    var lastBanner = document.getElementById('admin-last-round');
    if (lastBanner) lastBanner.classList.toggle('hidden', !data.last_round);
    var introBadge = document.getElementById('admin-intro-badge');
    if (introBadge) introBadge.classList.toggle('hidden', !data.is_intro_round);
    var closestBadge = document.getElementById('admin-closest-wins-badge');
    if (closestBadge) closestBadge.classList.toggle('hidden', !data.closest_wins_mode);

    // Intro splash overlay with confirm button
    var introSplash = document.getElementById('admin-intro-splash');
    if (introSplash) introSplash.classList.toggle('hidden', !data.intro_splash_pending);

    // Leaderboard (player-style entries)
    // #2746: true = render the host's per-row control. The END screen
    // below deliberately passes nothing — a finished game has nobody to
    // take out.
    adminState.lastLeaderboard = data.leaderboard || [];
    renderAdminLeaderboard(data.leaderboard, null, true);

    // #3717: read-only artist / movie challenge options for the spectator view.
    // The sections were rendered by renderAdminChallengeOptions until its call
    // was dropped; the payload carries `options` during PLAYING (answer hidden).
    [['artist_challenge', 'admin-artist-challenge', 'admin-artist-options'],
     ['movie_challenge', 'admin-movie-challenge', 'admin-movie-options']].forEach(function(c) {
        var sec = document.getElementById(c[1]);
        var ch = data[c[0]];
        var has = !!(ch && Array.isArray(ch.options) && ch.options.length);
        if (has) renderAdminChallengeOptions(c[2], ch.options);
        if (sec) sec.classList.toggle('hidden', !has);
    });
}

/**
 * The one line the reveal says about a guest who came back (#2746).
 *
 * Only the transition, never the state: someone who played the whole round is
 * not announced. Without it the room watches a name reappear on the
 * leaderboard and reads it as a scoring bug.
 */
function renderReturnedBanner(data) {
    const box = document.getElementById('admin-reveal-returned');
    if (!box) return;
    const names = (data && data.returned_players) || [];
    box.classList.toggle('hidden', names.length === 0);
    if (!names.length) return;
    const text = document.getElementById('admin-reveal-returned-text');
    if (text) {
        text.textContent = BeatifyI18n.t('game.returnedLine', { name: names.join(', ') })
            || (names.join(', ') + ' is back in');
    }
}

/**
 * Take a guest out of the running game, or bring them back (#2746).
 *
 * The design gate picked option B: every guest row is removable, connected or
 * not, in the lobby and in a running game. Both server-side refusals are gone,
 * so the confirm card below is the only guard there is — which is why it names
 * the consequence instead of asking a yes/no, and why it says the score stays.
 * A misplaced tap in a dark room is then recoverable: the guest taps "I'm
 * back" and keeps their points.
 *
 * Delegated from the leaderboard container rather than bound per row, because
 * the rows are re-rendered on every state broadcast.
 */
var _sitOutTarget = null;

function setupSitOutControls() {
    ['admin-playing-leaderboard-list', 'admin-reveal-leaderboard'].forEach(function(id) {
        const list = document.getElementById(id);
        if (!list) return;
        list.addEventListener('click', function(e) {
            const btn = e.target.closest ? e.target.closest('.entry-host-action') : null;
            if (!btn) return;
            const name = btn.getAttribute('data-player');
            if (!name) return;
            if (btn.getAttribute('data-action') === 'reinstate') {
                // No confirmation: letting someone back in is not the tap that
                // needs a guard.
                sendAdminCommand({ type: 'admin', action: 'reinstate_player', player_name: name });
                return;
            }
            openSitOutModal(name);
        });
    });
    document.getElementById('sit-out-cancel-btn')?.addEventListener('click', closeSitOutModal);
    document.getElementById('sit-out-confirm-btn')?.addEventListener('click', function() {
        if (_sitOutTarget) {
            sendAdminCommand({ type: 'admin', action: 'kick_player', player_name: _sitOutTarget });
        }
        closeSitOutModal();
    });
}

function openSitOutModal(name) {
    _sitOutTarget = name;
    const modal = document.getElementById('sit-out-modal');
    const msg = document.getElementById('sit-out-message');
    if (msg) {
        // The score comes from the row the host is looking at, so the card
        // states the actual number rather than a generic promise.
        const entry = (adminState.lastLeaderboard || []).find(function(p) { return p.name === name; });
        msg.textContent = BeatifyI18n.t('admin.sitOutBody', {
            name: name,
            score: entry ? entry.score : 0,
        });
    }
    if (modal) modal.classList.remove('hidden');
}

function closeSitOutModal() {
    _sitOutTarget = null;
    document.getElementById('sit-out-modal')?.classList.add('hidden');
}

/**
 * The encore offer on the reveal before the last round (#2503).
 *
 * Four options were drawn; the chosen one asks a round EARLY rather than on
 * the final reveal, so the last round stays the last one. The window belongs
 * to this reveal and closes when the next round starts — the server owns that
 * rule (`encore_available`), this only renders its verdict.
 *
 * The button names the number and the hint names the consequence, because the
 * promise "scores stay" belongs inside the control rather than in a
 * confirmation dialog after the tap.
 */
function renderEncoreOffer(data) {
    const box = document.getElementById('admin-encore');
    if (!box) return;
    const available = !!(data && data.encore_available);
    box.classList.toggle('hidden', !available);
    if (!available) return;

    const count = (data.encore_rounds || 5);
    const label = document.getElementById('admin-encore-label');
    const hint = document.getElementById('admin-encore-hint');
    if (label) {
        label.textContent = BeatifyI18n.t('admin.encoreButton', { count: count })
            || ('Make it ' + count + ' more');
    }
    if (hint) {
        // The finish line the host would move TO. Computed from the live
        // total, so a game already extended once says 30 rather than
        // repeating 25 — the drawn option annotates exactly that case.
        const total = (data.total_rounds || 0) + count;
        hint.textContent = BeatifyI18n.t('admin.encoreHint', { total: total })
            || ('Moves the finish line to ' + total + '. Scores stay.');
    }
}

/**
 * Render player-style submission dots (matches player-game.js renderSubmissionTracker).
 */
// renderAdminSubmissionDots moved to ./admin/sections/render-helpers.js (#1279 step 4)

/**
 * Show a "Fix this song" affordance beside the revealed year for Crate Digger
 * games. No-op for every other provider (no library URI in the payload).
 */
function _renderLibraryFixButton(adminSong, yearEl) {
    var existing = document.getElementById('admin-song-fix');
    var uri = adminSong && adminSong.uri_ma_library;
    // #3058: gate on the library flag/URI, not on having a title — every
    // provider's PLAYING frame carries a title, so that offered a fix dialog
    // (and a 404 "Lookup failed") in Spotify/Apple Music/Alexa games.
    if (!isLibrarySong(adminSong) || !yearEl || !yearEl.parentNode) {
        if (existing) existing.remove();
        return;
    }
    var btn = existing;
    if (!btn) {
        btn = document.createElement('button');
        btn.type = 'button';
        btn.id = 'admin-song-fix';
        btn.className = 'lib-btn lib-btn--ghost admin-song-fix';
        yearEl.parentNode.insertBefore(btn, yearEl.nextSibling);
    }
    btn.textContent = (window.BeatifyI18n && BeatifyI18n.t('admin.library.fixBtn'))
        || '🎯 Wrong year? Fix it';
    btn.classList.remove('hidden');
    btn.onclick = function() {
        if (window.BeatifyCrateDiggerFix) {
            window.BeatifyCrateDiggerFix.open({
                uri: uri || undefined,
                title: (data_song_cache && data_song_cache.title) || '',
                artist: (data_song_cache && data_song_cache.artist) || '',
                year: adminSong.year || null,
            });
        }
    };
}

// Last revealed song title/artist, so the fix dialog opens pre-filled.
var data_song_cache = null;

// #3199: show the admin timer at rest (full round length, no warning colour)
// without a running countdown. Mirrors the TV's showRestingTimer (#3027).
function holdAdminCountdown(roundDuration) {
    if (countdownInterval) {
        clearInterval(countdownInterval);
        countdownInterval = null;
    }
    var timerEl = document.getElementById('admin-timer');
    if (!timerEl) return;
    timerEl.classList.remove('timer--warning', 'timer--critical');
    if (typeof roundDuration === 'number' && roundDuration > 0) {
        timerEl.textContent = roundDuration;
    }
}

function startAdminCountdown(deadline, serverNowMs) {
    // Correct for client clock skew: without this, a device clock ~20s off
    // shows ~20s "remaining" at the exact moment the server (correctly)
    // declares time-up. Skew is computed once per state receive.
    var clockSkewMs = (typeof serverNowMs === 'number' && serverNowMs > 0)
        ? (serverNowMs - Date.now())
        : 0;
    if (countdownInterval) clearInterval(countdownInterval);

    var timerEl = document.getElementById('admin-timer');
    if (!timerEl || !deadline) return;

    function tick() {
        var now = Date.now();
        var remaining = Math.max(0, Math.ceil((deadline - (now + clockSkewMs)) / 1000));
        timerEl.textContent = remaining;
        // Use player CSS classes for timer states
        timerEl.classList.toggle('timer--warning', remaining <= 10);
        timerEl.classList.toggle('timer--critical', remaining <= 5);
        if (remaining <= 0) {
            clearInterval(countdownInterval);
            countdownInterval = null;
        }
    }

    tick();
    countdownInterval = setInterval(tick, 1000);
}

// ---- REVEAL phase view (#653: mirrors player layout) ----

// #3370: the host's page holds the answer back until the TV's reel stops, like
// the player phones, with the same gate. It has no reel of its own: the year
// simply appears. Hoisted through `var`: initAdminApi above only reads this at
// runtime, once a socket has closed.
var _adminMotionGate = utils.createMotionGate
    ? utils.createMotionGate({
        reduced: function() {
            return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
        }
    })
    : null;
var _adminYearHold = null;

function clearAdminYearHold() {
    if (!_adminYearHold) return;
    clearTimeout(_adminYearHold.timer);
    _adminYearHold = null;
    var section = document.getElementById('admin-reveal-section');
    if (section) section.classList.remove('reveal-year-hold');
}

/**
 * Start or end the hold for this frame.
 * @param {Object} data - REVEAL state payload
 * @returns {boolean} true while the year must stay off the screen
 */
function syncAdminYearHold(data) {
    var stopAt = utils.tvYearReelStopMs ? utils.tvYearReelStopMs(data) : 0;
    var year = data.song ? String(data.song.year) : '';
    if (_adminYearHold && (!_adminMotionGate.isLive() || !stopAt || _adminYearHold.year !== year)) {
        clearAdminYearHold();
    }
    if (!_adminYearHold && stopAt && _adminMotionGate && _adminMotionGate.once('year-hold')) {
        var section = document.getElementById('admin-reveal-section');
        if (section) section.classList.add('reveal-year-hold');
        _adminYearHold = {
            year: year,
            timer: setTimeout(function() {
                clearAdminYearHold();
                var yearEl = document.getElementById('admin-reveal-correct-year');
                if (yearEl) yearEl.textContent = year;
            }, stopAt)
        };
    }
    return !!_adminYearHold;
}

function showAdminRevealView(data) {
    var section = document.getElementById('admin-reveal-section');
    if (!section) return;
    section.classList.remove('hidden');

    // #805: clear any pause-recovery banner left over from a prior PAUSED phase.
    _hidePauseRecoveryBanner();
    // #2645: and the host-pause announcement, for the same reason — both live
    // inside this section and would otherwise survive into the next round.
    _hideHostPausePanel();

    // #1012 follow-up: idle-halt notice — the round ended with zero guesses,
    // playback has stopped, and the game is holding here until "Next round".
    var idleHalt = document.getElementById('admin-reveal-idle-halt');
    if (idleHalt) {
        idleHalt.classList.toggle('hidden', !data.idle_halt);
        // #4098: on the final round the button to tap is "Final Results".
        var idleHaltText = idleHalt.querySelector('[data-i18n]');
        if (idleHaltText) {
            var idleHaltKey = data.last_round
                ? 'reveal.idleHaltBannerFinal'
                : 'reveal.idleHaltBanner';
            idleHaltText.setAttribute('data-i18n', idleHaltKey);
            idleHaltText.textContent = BeatifyI18n.t(idleHaltKey);
        }
    }

    // #2646: the host dropped this round instead of scoring it.
    renderVoidedBanner(document, 'admin-reveal-voided', data);
    renderReturnedBanner(data);

    // Show control bar during reveal too (admin can skip, end game)
    var controlBar = document.getElementById('admin-control-bar');
    if (controlBar) controlBar.classList.remove('hidden');

    // #1048: replace the Next button icon with a 1-Hz auto-advance countdown
    // when one is running. Idle-halt and Off both keep the plain icon.
    _updateRevealAdvanceCountdown(data);

    // #2621: invite button in the reveal header — only once a join URL is known.
    syncInviteTriggers();

    // Emotion display (summary for spectator admin)
    var emotionEl = document.getElementById('admin-reveal-emotion');
    if (emotionEl && data.players) {
        var players = data.players || [];
        var exactCount = players.filter(function(p) { return p.years_off === 0 && !p.missed_round; }).length;
        var avgOff = 0;
        var guessers = players.filter(function(p) { return !p.missed_round && p.years_off != null; });
        if (guessers.length > 0) {
            avgOff = Math.round(guessers.reduce(function(s, p) { return s + (p.years_off || 0); }, 0) / guessers.length);
        }
        // Ohne Anfangswert: die Kette darunter hat ein `else`, jeder Zweig
        // setzt beide. Ein Anfangswert waere tot und wird seit eslint 10 als
        // `no-useless-assignment` gemeldet.
        var emotionText, emotionClass;
        if (guessers.length === 0) {
            // #3266: nobody guessed, so no banner (avgOff would stay 0 -> "So close!").
            emotionEl.classList.add('hidden');
            emotionEl.innerHTML = '';
            emotionText = null;
        } else if (exactCount > 0) {
            emotionText = '🎯 ' + exactCount + 'x ' + (BeatifyI18n.t('reveal.exact') || 'Exact!');
            emotionClass = 'reveal-emotion--exact';
        } else if (avgOff <= 3) {
            emotionText = '🔥 ' + (BeatifyI18n.t('reveal.soClose') || 'So close!');
            emotionClass = 'reveal-emotion--close';
        } else if (avgOff <= 10) {
            emotionText = '👀 Ø ' + (BeatifyI18n.t('reveal.yearsOff', { years: avgOff }) || avgOff + ' years off');
            emotionClass = 'reveal-emotion--wrong';
        } else {
            emotionText = '😅 Ø ' + (BeatifyI18n.t('reveal.yearsOff', { years: avgOff }) || avgOff + ' years off');
            emotionClass = 'reveal-emotion--wrong';
        }
        if (emotionText !== null) {
            emotionEl.className = 'reveal-emotion-inline ' + emotionClass;
            emotionEl.innerHTML = '<span class="reveal-emotion-text">' + emotionText + '</span>';
            emotionEl.classList.remove('hidden');
        }
    }

    // Round info
    var roundEl = document.getElementById('admin-reveal-round');
    var totalEl = document.getElementById('admin-reveal-total');
    if (roundEl) roundEl.textContent = data.round || '?';
    if (totalEl) totalEl.textContent = data.total_rounds || '?';
    if (roundEl && window.BeatifyUtils && window.BeatifyUtils.applyRoundTotal) {
        window.BeatifyUtils.applyRoundTotal(roundEl.parentElement, data);
    }

    // Encore offer (#2503) — only on the reveal BEFORE the last round.
    // encore_available is admin-only in the serializer, so a guest socket
    // never carries it and this block simply stays hidden there.
    renderEncoreOffer(data);
    renderRoundSettings(data, true);

    // #3268: on the last reveal this button ends the game (the server runs
    // finalize_and_end when `last_round` is set), so it must not promise a
    // next round. Same label the host's phone already shows there
    // (player-reveal.js). The data-i18n key moves too, so a language switch
    // re-translates the right string instead of restoring "Next Round".
    var nextRoundBtn = document.getElementById('admin-next-round');
    if (nextRoundBtn) {
        var nextKey = data.last_round ? 'leaderboard.finalResults' : 'admin.nextRound';
        nextRoundBtn.setAttribute('data-i18n', nextKey);
        nextRoundBtn.textContent = BeatifyI18n.t(nextKey);
    }

    // Song hero
    if (data.song) {
        var titleEl = document.getElementById('admin-reveal-song-title');
        var artistEl = document.getElementById('admin-reveal-song-artist');
        var yearEl = document.getElementById('admin-reveal-correct-year');
        var artEl = document.getElementById('admin-reveal-album-art');
        if (titleEl) titleEl.textContent = data.song.title || '';
        if (artistEl) artistEl.textContent = data.song.artist || '';
        var yearHeld = syncAdminYearHold(data);
        if (yearEl) yearEl.textContent = yearHeld ? '????' : (data.song.year || '');
        if (artEl && data.song.album_art) artEl.src = data.song.album_art;
    }

    // Difficulty badge
    var diffBadge = document.getElementById('admin-reveal-difficulty-badge');
    if (diffBadge && data.difficulty) {
        diffBadge.textContent = data.difficulty.charAt(0).toUpperCase() + data.difficulty.slice(1);
    }

    // Fun fact
    var funFactContainer = document.getElementById('admin-fun-fact-container');
    var funFactText = document.getElementById('admin-fun-fact-text');
    if (funFactContainer && data.song) {
        var lang = BeatifyI18n.getLanguage();
        var fact = (lang !== 'en' && data.song['fun_fact_' + lang])
            ? data.song['fun_fact_' + lang] : data.song.fun_fact;
        if (fact) {
            funFactText.textContent = fact;
            funFactContainer.classList.remove('hidden');
        } else {
            funFactContainer.classList.add('hidden');
        }
    }

    // Artist challenge reveal
    var artistReveal = document.getElementById('admin-artist-reveal-section');
    if (artistReveal) {
        if (data.artist_challenge && data.artist_challenge.correct_artist) {
            document.getElementById('admin-artist-reveal-name').textContent = data.artist_challenge.correct_artist;
            artistReveal.classList.remove('hidden');
        } else {
            artistReveal.classList.add('hidden');
        }
    }

    // Movie challenge reveal
    var movieReveal = document.getElementById('admin-movie-reveal-section');
    if (movieReveal) {
        if (data.movie_challenge && data.movie_challenge.correct_movie) {
            document.getElementById('admin-movie-reveal-name').textContent = data.movie_challenge.correct_movie;
            movieReveal.classList.remove('hidden');
        } else {
            movieReveal.classList.add('hidden');
        }
    }

    // #660: Personal result when admin is playing
    var personalEl = document.getElementById('admin-reveal-personal');
    if (personalEl) {
        if (adminState.isPlaying && adminState.adminPlayerName && data.players) {
            var adminPlayer = data.players.find(function(p) { return p.is_admin; });
            if (adminPlayer) {
                var guessEl = document.getElementById('admin-reveal-my-guess');
                var accuracyEl = document.getElementById('admin-reveal-my-accuracy');
                var scoreEl = document.getElementById('admin-reveal-my-score');

                if (adminPlayer.missed_round) {
                    if (guessEl) guessEl.textContent = '—';
                    if (accuracyEl) accuracyEl.textContent = BeatifyI18n.t('reveal.noGuessShort') || 'Missed';
                } else {
                    if (guessEl) {
                        // #3605: Title & Artist shows the submitted title/artist.
                        guessEl.textContent = data.title_artist_mode
                            ? (taGuessText(data.title_artist_challenge, adminPlayer.name) ||
                                BeatifyI18n.t('reveal.noGuessShort') || 'No guess')
                            : (adminPlayer.guess || '—');
                    }
                    if (accuracyEl) {
                        accuracyEl.textContent = adminMyAccuracyText(adminPlayer,
                            data.title_artist_mode ? data.title_artist_challenge : null);
                    }
                }
                if (scoreEl) {
                    var myTotal = utils.computeTotalPoints(adminPlayer);
                    scoreEl.textContent = (myTotal < 0 ? '' : '+') + myTotal;
                    scoreEl.classList.toggle('is-negative', myTotal < 0);
                    scoreEl.classList.toggle('is-zero', myTotal === 0);
                }
                personalEl.classList.remove('hidden');
            } else {
                personalEl.classList.add('hidden');
            }
        } else {
            personalEl.classList.add('hidden');
        }
    }

    // Issue #827: Sudden Death — live toggle on the control bar (S7-A) +
    // elimination/final highlight chips in the reveal header (S4-B / S5-B).
    // Guarded so non-Sudden-Death games are wholly unaffected.
    _renderSuddenDeathLiveToggle(data);
    _renderSuddenDeathRevealChips(data);

    // #3947: Title & Artist close calls, decided on the card. A host who also
    // plays sees their own card without a vote, and still decides it.
    renderAdminCloseCalls(data, {
        myName: adminState.isPlaying ? adminState.adminPlayerName : null
    });

    // All guesses grid (player-style result cards)
    renderAdminResultCards(data.players, data.closest_wins_mode, data.song ? data.song.year : null,
        data.title_artist_mode ? data.title_artist_challenge : null);

    // Leaderboard (player-style entries)
    // #2746: true = render the host's per-row control. The END screen
    // below deliberately passes nothing — a finished game has nobody to
    // take out.
    adminState.lastLeaderboard = data.leaderboard || [];
    renderAdminLeaderboard(data.leaderboard, null, true);
}

/**
 * Issue #827: Sudden Death live toggle (design S7-A) on the REVEAL control bar.
 * Lets the host arm/disarm Sudden Death between rounds. POSTs to the live
 * endpoint via the authed BeatifyAuth.fetch helper (same as Start/End game),
 * then lets the WS broadcast drive the UI — no optimistic desync. Disabled
 * when fewer than 3 non-eliminated players remain (arming is pointless there).
 */
function _renderSuddenDeathLiveToggle(data) {
    var controlBar = document.getElementById('admin-control-bar');
    if (!controlBar) return;

    var existing = document.getElementById('admin-sudden-death-toggle');

    if (!data) {
        if (existing) existing.remove();
        return;
    }

    // S7-A is a *live* control: the host arms or disarms Sudden Death between
    // rounds, so the toggle is always present on the reveal control bar. Its
    // .is-on state mirrors the top-level WS flag `sudden_death_mode`.
    var players = data.players || [];
    var remaining = players.filter(function(p) { return !p.eliminated; }).length;
    var isOn = !!data.sudden_death_mode;
    var label = (BeatifyI18n.t && BeatifyI18n.t('admin.suddenDeathLive')) || 'Sudden Death';

    var btn = existing;
    if (!btn) {
        btn = document.createElement('button');
        btn.id = 'admin-sudden-death-toggle';
        btn.type = 'button';
        btn.className = 'sd-live-toggle';
        // POST the inverse of the *current server* state, then wait for the WS
        // broadcast to repaint. We snapshot on click to avoid stale-closure bugs.
        btn.addEventListener('click', function() {
            if (btn.disabled) return;
            var enable = !(btn.classList.contains('is-on'));
            btn.disabled = true;  // debounce until the broadcast lands
            BeatifyAuth.fetch('/beatify/api/sudden-death', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ enabled: enable })
            }).catch(function(err) {
                console.warn('[Admin] Sudden Death toggle failed:', err);
                btn.disabled = false;  // re-enable so the host can retry
            });
        });
        controlBar.appendChild(btn);
    }

    btn.innerHTML = '💀 <span class="control-label">' + escapeHtml(label) +
        '</span><span class="sd-live-toggle__switch"></span>';
    btn.classList.toggle('is-on', isOn);
    // Arming below 3 survivors is pointless (2 left = final already / 1 = winner).
    btn.disabled = remaining < 3;
}

/**
 * Issue #827: Reveal-header highlight chips for Sudden Death.
 *  - S4-B: red elimination chip when players were eliminated THIS round.
 *  - S5-B: pink FINAL chip when exactly 2 survivors remain.
 * Both live in a dynamically-created `.arc-chip-row` inside the reveal header.
 */
function _renderSuddenDeathRevealChips(data) {
    var section = document.getElementById('admin-reveal-section');
    if (!section) return;

    var row = document.getElementById('admin-reveal-arc-chip-row');

    // Non-Sudden-Death game → no chips; clear any stale row.
    if (!data || !data.sudden_death_mode) {
        if (row) row.remove();
        return;
    }

    if (!row) {
        row = document.createElement('div');
        row.id = 'admin-reveal-arc-chip-row';
        row.className = 'arc-chip-row';
        // Place it just under the reveal header so chips read as round context.
        var header = section.querySelector('.reveal-header-compact');
        if (header && header.parentNode) {
            header.parentNode.insertBefore(row, header.nextSibling);
        } else {
            section.appendChild(row);
        }
    }

    var chips = '';

    // S4-B: elimination chip (prepended). eliminated_this_round is only present
    // in REVEAL state and only when sudden_death_mode is on.
    var elim = data.eliminated_this_round || [];
    if (elim.length > 0) {
        chips += '<span class="arc-chip arc-chip--elim">💀 ' +
            escapeHtml(utils.t('game.eliminated', 'Eliminated')) + ': ' +
            escapeHtml(elim.join(', ')) + '</span>';
    }

    // S5-B: final chip when exactly 2 players are still in it.
    var players = data.players || [];
    var remaining = players.filter(function(p) { return !p.eliminated; }).length;
    if (remaining === 2) {
        var finalLabel = (BeatifyI18n.t && BeatifyI18n.t('game.finalShowdown')) || 'FINAL — SUDDEN DEATH';
        chips += '<span class="arc-chip arc-chip--final">🔥 ' + escapeHtml(finalLabel) + '</span>';
    }

    row.innerHTML = chips;
    row.classList.toggle('hidden', chips === '');
}

/**
 * #1048: 1-Hz countdown on the sticky Next button while REVEAL auto-advance
 * runs. Replaces the ⏭️ icon with the remaining seconds; falls back to the
 * icon when auto-advance is Off, idle-halt is active, or the deadline is
 * missing from the state payload.
 */
function _stopRevealAdvanceCountdown() {
    if (revealAdvanceInterval) {
        clearInterval(revealAdvanceInterval);
        revealAdvanceInterval = null;
    }
    var iconEl = document.querySelector('#admin-skip-round .control-icon');
    if (iconEl) {
        iconEl.classList.remove('is-countdown');
        if (revealAdvanceOrigIcon !== null) {
            iconEl.textContent = revealAdvanceOrigIcon;
        }
    }
}

function _updateRevealAdvanceCountdown(data) {
    var iconEl = document.querySelector('#admin-skip-round .control-icon');
    if (!iconEl) return;

    var advance = data.reveal_auto_advance || 0;
    var startedAt = data.reveal_started_at;
    if (advance <= 0 || data.idle_halt || !startedAt) {
        _stopRevealAdvanceCountdown();
        return;
    }

    if (revealAdvanceOrigIcon === null) {
        revealAdvanceOrigIcon = iconEl.textContent;
    }

    // #3904: client-local deadline (skew-immune), not the server's wall clock.
    var deadline = utils.revealDeadline ? utils.revealDeadline(data) : null;
    if (deadline === null) deadline = startedAt + advance * 1000;

    function tick() {
        var remainingMs = deadline - Date.now();
        var remaining = Math.max(0, Math.ceil(remainingMs / 1000));
        iconEl.textContent = String(remaining);
        iconEl.classList.add('is-countdown');
        if (remaining <= 0 && revealAdvanceInterval) {
            // Stop ticking; the server will broadcast PLAYING shortly and
            // showAdminPlayingView's setup tears the countdown down.
            clearInterval(revealAdvanceInterval);
            revealAdvanceInterval = null;
        }
    }

    if (revealAdvanceInterval) clearInterval(revealAdvanceInterval);
    tick();
    revealAdvanceInterval = setInterval(tick, 1000);
}

// renderAdminLeaderboard, renderAdminResultCards, renderAdminChallengeOptions moved to ./admin/sections/render-helpers.js (#1279 step 4)

// ---- END phase view ----

/**
 * #4144: the host's copy of the phone's extra podium cards (#4135). Everyone
 * ranked 1-3 who is not on one of the three stands gets one more card of the
 * same kind, so the host and the phones agree on who is on the podium.
 * @param {Array} rest - ranked players not on one of the three stands
 * @param {Object} ties - utils.podiumTies over the whole leaderboard
 */
function renderAdminTiedPodiumCards(rest, ties) {
    var podiumEl = document.getElementById('admin-podium');
    if (!podiumEl) return;
    // A repeated END frame redraws the extra cards rather than adding to them.
    podiumEl.querySelectorAll('.podium-extra').forEach(function(card) { card.remove(); });
    var html = rest.filter(function(p) { return p.rank <= 3; }).map(function(p) {
        var tied = ties[p.rank].count > 1;
        return '<div class="podium-place podium-3 podium-extra' +
            (p.rank === 1 ? ' podium-place--first' : '') +
            (p.rank === 2 ? ' podium-place--second' : '') +
            (tied ? ' podium-place--tied' : '') + '">' +
            '<div class="podium-medal">' + utils.podiumMedal(p.rank) + '</div>' +
            '<div class="podium-name" style="--name-len: ' +
                (tied ? ties[p.rank].nameLen : Array.from(String(p.name)).length) + '">' +
                escapeHtml(p.name) + '</div>' +
            '<div class="podium-score">' + p.score + '</div>' +
            '<div class="podium-stand">' + p.rank + '</div>' +
        '</div>';
    }).join('');
    if (html) podiumEl.insertAdjacentHTML('beforeend', html);
}

function showAdminEndView(data) {
    var section = document.getElementById('admin-end-section');
    if (!section) return;
    section.classList.remove('hidden');

    // Podium (top 3 from leaderboard)
    if (data.leaderboard) {
        // #2835: filled by position, not by rank value — a tie for first used
        // to leave stand 2 empty and drop the second winner.
        var podium = utils.podiumStands(data.leaderboard);
        // #4163: players sharing a rank share one name size, as on the phone.
        var ties = utils.podiumTies(data.leaderboard);
        for (var i = 1; i <= 3; i++) {
            var entry = podium.stands[i - 1];
            var nameEl = document.getElementById('admin-podium-' + i + '-name');
            var scoreEl = document.getElementById('admin-podium-' + i + '-score');
            if (nameEl) {
                nameEl.textContent = entry ? entry.name : '---';
                // #4125: the runner-up card sizes its font by name length.
                nameEl.style.setProperty('--name-len', entry && ties[entry.rank].count > 1
                    ? ties[entry.rank].nameLen : Array.from(nameEl.textContent).length);
            }
            if (scoreEl) scoreEl.textContent = entry ? entry.score : '0';

            // #2534: hide a stand nobody is on. player-end.js and dashboard.js
            // have done this since #2130; the host's own screen was the one
            // view that kept showing "---" and 0 on an empty plinth.
            //
            // This uses `hidden` and not dashboard.js's `podium-place--empty`
            // on purpose: that class's only rule lives in dashboard.css, which
            // admin.html does not load. Copying the class here would look like
            // a fix and change nothing on screen. `hidden` is what player-end.js
            // uses, and it works on both pages because styles.css — the sheet
            // admin.html does load — declares `.hidden { display: none
            // !important }`, which beats .podium-place's display:flex.
            var placeEl = (nameEl || scoreEl);
            placeEl = placeEl && placeEl.closest ? placeEl.closest('.podium-place') : null;
            if (placeEl) placeEl.classList.toggle('hidden', !entry);
            // #4144: joint winners get the winner card, as on the phone (#3888).
            if (placeEl) placeEl.classList.toggle('podium-place--first', !!entry && entry.rank === 1);
            // #4163: the teal frame means second place, whichever card holds it.
            if (placeEl) placeEl.classList.toggle('podium-place--second', !!entry && entry.rank === 2);
            if (placeEl) placeEl.classList.toggle('podium-place--tied', !!entry && ties[entry.rank].count > 1);
            // #2835: label and medal follow the rank of whoever stands there.
            var standEl = placeEl && placeEl.querySelector ? placeEl.querySelector('.podium-stand') : null;
            if (standEl) standEl.textContent = entry ? entry.rank : i;
            var medalEl = placeEl && placeEl.querySelector ? placeEl.querySelector('.podium-medal') : null;
            if (medalEl) medalEl.textContent = utils.podiumMedal(entry ? entry.rank : i);
        }
        renderAdminTiedPodiumCards(podium.rest, ties);
    }

    // Final leaderboard (player-style entries)
    if (data.leaderboard) {
        renderAdminLeaderboard(data.leaderboard, 'admin-end-leaderboard');
    }

    // #3947: "What's next?" — the phone's picker. Loads once per end screen;
    // later END frames only repaint it, so a picked tile is kept.
    bindSearchInput();
    loadNextPlaylists();

    // GitHub star hint: from the third finished game on this device, counted
    // once per game_id, until the host dismisses it (admin/star-hint.js).
    updateStarHint(data);

    // Clean up game state for admin
    adminState.isPlaying = false;
    adminState.adminPlayerName = null;
    if (countdownInterval) {
        clearInterval(countdownInterval);
        countdownInterval = null;
    }
}

// ---- PAUSED phase view ----

/**
 * #805: Show/hide the recovery banner based on pause_reason.
 *
 * Only error-driven pauses (media_player_error, no_songs_available) get the
 * recovery UI. Admin-disconnect pauses resume automatically on rejoin and
 * don't need a button.
 */
// _providerDisplayName moved to ./admin/sections/render-helpers.js (#1279 step 4)

function _renderPauseRecoveryBanner(data) {
    var banner = document.getElementById('admin-pause-recovery');
    if (!banner) return;
    var reason = data && data.pause_reason ? data.pause_reason : '';
    var detail = data && data.last_error_detail ? data.last_error_detail : '';
    var providerKey = data && data.provider ? data.provider : '';

    var isErrorPause = reason === 'media_player_error' || reason === 'no_songs_available';
    if (!isErrorPause) {
        banner.classList.add('hidden');
        return;
    }

    var msgEl = document.getElementById('admin-pause-recovery-message');
    if (msgEl) {
        var providerName = _providerDisplayName(providerKey);
        var msg;
        if (reason === 'no_songs_available') {
            msg = BeatifyI18n.t('admin.pauseRecovery.noSongsAvailable') ||
                'No playable songs left for this provider. Resume to retry, or end the game.';
        } else if (providerName && data.last_error_kind === 'provider_unavailable') {
            // #3339: the cause is known (Music Assistant does not have this
            // provider at all), so say only that. The two-cause text below
            // offers rate limiting, and a host who reads that waits.
            msg = BeatifyI18n.t('admin.pauseRecovery.mediaPlayerErrorProviderUnavailable') ||
                '{provider} is not available in Music Assistant. Reconnect it there (Settings → Music Assistant → {provider} → Reconnect), then hit Resume.';
            msg = msg.replace(/\{provider\}/g, providerName);
        } else if (providerName && data.last_error_kind === 'rate_limited') {
            // #3674: the failures were classified as provider throttling, so
            // the speaker and the login are fine. Say that and do not send
            // the host to re-authenticate.
            msg = BeatifyI18n.t('admin.pauseRecovery.mediaPlayerErrorRateLimited') ||
                '{provider} is rate-limiting playback right now. Nothing to fix: wait a minute, then hit Resume.';
            msg = msg.replace(/\{provider\}/g, providerName);
        } else if (providerName) {
            // #808 follow-up: name the actual provider so the user knows
            // which one to re-authenticate in Music Assistant.
            var template = BeatifyI18n.t('admin.pauseRecovery.mediaPlayerError') ||
                'Playback did not start — the speaker is not responding. This often means {provider} in Music Assistant needs re-authentication — open Settings → Music Assistant → {provider} → Reconnect, then click Resume.';
            msg = template.replace(/\{provider\}/g, providerName);
        } else {
            msg = BeatifyI18n.t('admin.pauseRecovery.mediaPlayerErrorGeneric') ||
                'Playback did not start — the speaker is not responding. This often means your music provider in Music Assistant needs re-authentication — open Settings → Music Assistant → your provider → Reconnect, then click Resume.';
        }
        msgEl.textContent = msg;
    }

    // #1927: name the speaker the game was playing on. The banner already said
    // WHAT failed and WHICH provider to re-authenticate, but never WHERE — and
    // a game started on the wrong speaker fails in exactly this way.
    var speakerEl = document.getElementById('admin-pause-recovery-speaker');
    if (speakerEl) {
        var speakerId = data && data.media_player ? data.media_player : '';
        if (speakerId) {
            speakerEl.textContent = speakerLabelFor(speakerId, adminState.mediaPlayers, tr);
            speakerEl.classList.remove('hidden');
        } else {
            speakerEl.textContent = '';
            speakerEl.classList.add('hidden');
        }
    }

    var detailEl = document.getElementById('admin-pause-recovery-detail');
    if (detailEl) {
        if (detail) {
            detailEl.textContent = detail;
            detailEl.classList.remove('hidden');
        } else {
            detailEl.textContent = '';
            detailEl.classList.add('hidden');
        }
    }

    banner.classList.remove('hidden');
}

function _hidePauseRecoveryBanner() {
    var banner = document.getElementById('admin-pause-recovery');
    if (banner) banner.classList.add('hidden');
}

function showAdminPausedView(data) {
    // Reuse the playing section but show pause overlay
    var section = document.getElementById('admin-playing-section');
    if (!section) return;
    section.classList.remove('hidden');
    // Show control bar during pause
    var controlBar = document.getElementById('admin-control-bar');
    if (controlBar) controlBar.classList.remove('hidden');

    var timerEl = document.getElementById('admin-timer');
    if (timerEl) timerEl.textContent = '⏸ ' + (BeatifyI18n.t('game.paused') || 'Paused');
    if (countdownInterval) {
        clearInterval(countdownInterval);
        countdownInterval = null;
    }

    // #805: surface the recovery banner if the pause was caused by a
    // playback error. Admin-disconnect pauses leave the banner hidden.
    _renderPauseRecoveryBanner(data);

    // #2645: a pause the host set gets the announcement instead — and the
    // timer's "⏸ Paused" above is replaced by the reason, because on this
    // screen too the question is "why", not "whether".
    var announce = hostPauseAnnouncement(data && data.pause_reason, function (key) {
        return BeatifyI18n.t(key);
    });
    if (announce && timerEl) {
        timerEl.textContent = announce.emoji + ' ' + announce.headline;
    }
    _renderHostPausePanel(data);
    _renderPauseControl(data);
}

// ---- Admin game controls (sent via WS) ----
// (#1279 step 3: sendAdminCommand moved to ./admin/api.js — imported above.)

// #1715: in-flight guard shared by all in-game controls. next_round/stop_song
// have no client-side ack that resets the button, so a laggy double-tap of Next
// sent the command twice and skipped a round. Disable the tapped control on
// send; re-enable it on the next WS state broadcast (releaseAll() in
// handleAdminStateUpdate) or a safety timeout — mirroring the start
// (_startInFlight) / rematch (rematchInProgress) guards.
// #3811: a pending song start keeps Next/Skip disabled through the 4 s release.
const _controlGuard = createControlGuard({
    isHeld: function (id) { return _songNotice.isHeld(id); },
});
// #3796: the host's song-start / stopped notice (reuses the TV/phone strings).
const _songNotice = createSongNotice({
    t: function (key) {
        var fallbacks = {
            'game.songLoading': 'Next song is loading…',
            'game.songStartFailed': "That song didn't start. Trying another one…",
            'game.stopped': 'Stopped',
            'admin.stopSong': 'Stop Song',
        };
        return tr(key, fallbacks[key] || key);
    },
});
var ADMIN_CONTROL_GUARD_MS = 4000; // Next/Stop: cleared far sooner by the WS state broadcast
var ADMIN_VOLUME_GUARD_MS = 300;   // Volume: short debounce so repeat presses still ramp

// Exposed so unit tests / re-render code can reset a stuck guard if needed.
function releaseAllAdminControls() {
    _controlGuard.releaseAll();
}

/**
 * Next — score the round and move on, or, while a round is still running, ask
 * first (#2646).
 *
 * The host who taps Next in the middle of round 5 is almost always looking at
 * a broken song, and until #2646 that tap scored the round on the spot: every
 * non-answerer marked wrong, their streaks reset, and in Sudden Death one of
 * them eliminated. The card names those consequences with the server's real
 * numbers and offers the two other exits. Once the timer has expired nothing
 * is asked — the round is over either way.
 */
function adminNextRound(e) {
    if (shouldAskBeforeEnding()) {
        askBeforeEndingRound(e && e.currentTarget);
        return;
    }
    _controlGuard.run('next_round', ['admin-next-round', 'admin-skip-round'],
        function () { return sendAdminCommand({ type: 'admin', action: 'next_round' }); },
        ADMIN_CONTROL_GUARD_MS);
}

/** Show the #2646 card and act on the host's choice. */
function askBeforeEndingRound(opener) {
    var guarded = function (command) {
        _controlGuard.run('next_round', ['admin-next-round', 'admin-skip-round'],
            function () { return sendAdminCommand(command); },
            ADMIN_CONTROL_GUARD_MS);
    };
    askRoundEnd({
        doc: document,
        t: _tRoundEnd,
        returnFocus: opener,
        on: {
            score: function () { guarded({ type: 'admin', action: 'next_round' }); },
            // #3261: same round, different song.
            swap: function () { guarded({ type: 'admin', action: 'skip_song' }); },
            void: function (reason) {
                guarded({ type: 'admin', action: 'void_round', reason: reason || null });
            },
        },
    });
    // 'keep' sends nothing, and the control guard was never armed, so Next stays live.
}

/** `t(key, fallback, params)` over BeatifyI18n, for round-end-choice.js. */
var _tRoundEnd = makeRoundEndT(function (key, params) {
    return (window.BeatifyI18n && BeatifyI18n.t) ? BeatifyI18n.t(key, params) : null;
});

function adminStopSong() {
    _controlGuard.run('stop_song', ['admin-stop-song'],
        function () { return sendAdminCommand({ type: 'admin', action: 'stop_song' }); },
        ADMIN_CONTROL_GUARD_MS);
}

/**
 * #2645: Pause / Resume on the control bar.
 *
 * Reads the live phase rather than a local flag: the game can be paused from
 * the host's phone, and a second copy of "am I paused" on this page would be
 * the wrong one within a second of that happening.
 */
function adminTogglePause() {
    var game = adminState.currentGame;
    var paused = !!(game && game.phase === 'PAUSED');
    _controlGuard.run('pause_game', ['admin-pause-game'],
        function () {
            return sendAdminCommand(paused
                ? { type: 'admin', action: 'resume_game' }
                : { type: 'admin', action: 'pause_game', reason: HOST_PAUSE_GENERIC });
        },
        ADMIN_CONTROL_GUARD_MS);
}

/** Send a re-label of the standing host pause (#2645). */
function adminSetPauseReason(reason) {
    _controlGuard.run('pause_game', ['admin-pause-game'],
        function () {
            return sendAdminCommand({ type: 'admin', action: 'pause_game', reason: reason });
        },
        ADMIN_CONTROL_GUARD_MS);
}

/**
 * Swap a host pause for the plain Stop it was maybe meant to be (#2645).
 *
 * The server lifts the pause and silences the song in one action, so the round
 * keeps running — which is the whole difference the fourth tile advertises.
 */
function adminMusicOffInstead() {
    _controlGuard.run('stop_song', ['admin-stop-song'],
        function () { return sendAdminCommand({ type: 'admin', action: 'stop_song' }); },
        ADMIN_CONTROL_GUARD_MS);
}

/**
 * The control bar's Pause key, relabelled for the phase it is looking at
 * (#2645).
 *
 * A pause the *server* set is not the host's to undo from here — the recovery
 * banner owns that, with the explanation of what broke next to its button. So
 * the key goes quiet rather than offering a Resume that would drop the host
 * back into the same dead speaker.
 */
function _renderPauseControl(data) {
    var btn = document.getElementById('admin-pause-game');
    if (!btn) return;
    var phase = data && data.phase;
    var paused = phase === 'PAUSED';
    var hostPause = paused && isHostPause(data && data.pause_reason);

    var icon = btn.querySelector('.control-icon');
    var label = btn.querySelector('.control-label');
    if (icon) icon.textContent = paused ? '▶️' : '⏸️';
    if (label) {
        label.textContent = paused
            ? (BeatifyI18n.t('admin.resume') || 'Resume')
            : (BeatifyI18n.t('admin.pauseGame') || 'Pause');
    }

    var usable = hostPause || phase === 'PLAYING' || phase === 'REVEAL';
    btn.disabled = !usable;
    btn.classList.toggle('is-disabled', !usable);
}

/**
 * The announcement panel on the admin page (#2645) — the same four tiles the
 * host's phone shows, on the screen the host is standing at.
 */
function _renderHostPausePanel(data) {
    var panel = document.getElementById('admin-host-pause');
    var list = document.getElementById('admin-pause-reason-tiles');
    if (!panel || !list) return;

    var announce = hostPauseAnnouncement(data && data.pause_reason, function (key) {
        return BeatifyI18n.t(key);
    });
    if (!announce) {
        panel.classList.add('hidden');
        list.innerHTML = '';
        return;
    }
    panel.classList.remove('hidden');

    var emojiEl = document.getElementById('admin-host-pause-emoji');
    if (emojiEl) emojiEl.textContent = announce.emoji;
    var titleEl = document.getElementById('admin-host-pause-title');
    if (titleEl) titleEl.textContent = announce.headline;

    var tiles = HOST_PAUSE_TILES.map(function (tile) {
        return {
            code: tile.code,
            emoji: tile.emoji,
            title: BeatifyI18n.t(tile.titleKey),
            sub: BeatifyI18n.t('game.pauseReasonSub'),
            warn: false,
            active: data.pause_reason === tile.code,
        };
    });
    // Same rule as the phone: the swap into a plain Stop is only offered while
    // there is a round left to run on. Out of a pause taken in the reveal,
    // "the clock keeps running" would be a promise about a stopped clock.
    if (data.paused_from === 'PLAYING') {
        tiles.push({
            code: 'music_off',
            emoji: '🔇',
            title: BeatifyI18n.t('game.pauseMusicOff'),
            sub: BeatifyI18n.t('game.pauseMusicOffSub'),
            warn: true,
            active: false,
        });
    }

    list.innerHTML = tiles.map(function (tile) {
        return '<button type="button" class="pause-reason' +
            (tile.active ? ' is-on' : '') +
            (tile.warn ? ' pause-reason--warn' : '') +
            '" data-code="' + escapeHtml(tile.code) + '"' +
            ' aria-pressed="' + (tile.active ? 'true' : 'false') + '">' +
            '<span class="pause-reason__emoji" aria-hidden="true">' + tile.emoji + '</span>' +
            '<span class="pause-reason__text">' +
                '<span class="pause-reason__title">' + escapeHtml(tile.title) + '</span>' +
                '<span class="pause-reason__sub">' + escapeHtml(tile.sub) + '</span>' +
            '</span>' +
        '</button>';
    }).join('');

    if (list.dataset.wired === '1') return;
    list.dataset.wired = '1';
    list.addEventListener('click', function (ev) {
        var btn = ev.target && ev.target.closest ? ev.target.closest('.pause-reason') : null;
        if (!btn) return;
        var code = btn.getAttribute('data-code');
        if (code === 'music_off') adminMusicOffInstead();
        else adminSetPauseReason(code);
    });
}

function _hideHostPausePanel() {
    var panel = document.getElementById('admin-host-pause');
    if (panel) panel.classList.add('hidden');
}

function adminVolumeUp() {
    _controlGuard.run('vol_up', ['admin-vol-up'],
        function () { return sendAdminCommand({ type: 'admin', action: 'set_volume', direction: 'up' }); },
        ADMIN_VOLUME_GUARD_MS);
}

function adminVolumeDown() {
    _controlGuard.run('vol_down', ['admin-vol-down'],
        function () { return sendAdminCommand({ type: 'admin', action: 'set_volume', direction: 'down' }); },
        ADMIN_VOLUME_GUARD_MS);
}

// #1719: "Start New Game" (adminDismissGame) destructively wipes the saved
// speaker/playlists/settings and relaunches the wizard — yet it sat next to
// Rematch on the end screen with NO confirmation, while both End Game and
// Rematch are gated by confirm modals. One stray tap silently forgot the host's
// whole setup. Gate the wipe behind the same confirm-modal pattern; the actual
// clearing now lives in confirmDismissGame().

/** Show the "Start New Game" confirmation modal (#1719). */
function showNewGameModal() {
    var modal = document.getElementById('new-game-modal');
    if (modal) {
        modal.classList.remove('hidden');
        activateModalFocus('new-game-modal', 'new-game-cancel-btn'); // #1716
    }
}

/** Close the "Start New Game" confirmation modal (#1719). */
function closeNewGameModal() {
    var modal = document.getElementById('new-game-modal');
    if (modal) {
        modal.classList.add('hidden');
        deactivateModalFocus('new-game-modal'); // #1716
    }
}

/** Entry point wired to the "Start New Game" button — asks first (#1719). */
function adminDismissGame() {
    showNewGameModal();
}

/** Wire the new-game confirmation modal (#1719). */
function setupNewGameModal() {
    var confirmBtn = document.getElementById('new-game-confirm-btn');
    var cancelBtn = document.getElementById('new-game-cancel-btn');
    var backdrop = document.querySelector('#new-game-modal .modal-backdrop');

    confirmBtn?.addEventListener('click', function () {
        closeNewGameModal();
        confirmDismissGame();
    });
    cancelBtn?.addEventListener('click', closeNewGameModal);
    backdrop?.addEventListener('click', closeNewGameModal);

    registerModalClose('new-game-modal', closeNewGameModal);
}

/** Actually forget speaker/playlists/settings + relaunch the wizard (#1719). */
function confirmDismissGame() {
    if (isAdminWsOpen()) {
        sendAdminWs({ type: 'admin', action: 'dismiss_game' });
    }
    adminState.cachedQRUrl = null;
    adminState.isPlaying = false;
    adminState.adminPlayerName = null;
    // #1080: "Start New Game" gives Restart semantics — a fresh wizard with
    // no pre-selected speaker or playlists. The Rematch button is the
    // keep-state path (same players, same setup, back to lobby); this is
    // the fresh path. Without clearing the wizard re-hydrates speaker +
    // playlists from localStorage and the user sees their old picks
    // pre-selected, which reads as "the reset didn't work."
    try {
        localStorage.removeItem(STORAGE_LAST_PLAYER);
        localStorage.removeItem(STORAGE_GAME_SETTINGS);
        localStorage.removeItem('beatify_wizard_state');
    } catch (e) { /* private mode */ }
    if (window.BeatifyHome) window.BeatifyHome.exit();
    if (window.BeatifyWizard && typeof window.BeatifyWizard.show === 'function') {
        window.BeatifyWizard.show(1);
    } else {
        showSetupView(); // fallback if wizard module failed to load
    }
}


// Service Worker Registration (Story 18.5)
// ============================================

/**
 * Register service worker for asset caching
 */
if ('serviceWorker' in navigator) {
    window.addEventListener('load', function() {
        navigator.serviceWorker.register('/beatify/sw.js', {
            scope: '/beatify/'
        }).then(function(registration) {
            debug('[Admin] SW registered:', registration.scope);
        }).catch(function(error) {
            console.warn('[Admin] SW registration failed:', error);
        });
    });
}
