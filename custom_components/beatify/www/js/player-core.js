/**
 * Beatify Player - Core Module (Entry Point)
 * WebSocket connection, session management, state routing, reconnect logic, view switching
 */

// Crate Digger correction dialog: inert for players (the reveal button
// only opens it for the host), but it must be in this bundle because the
// reveal screen lives here.
import './admin/sections/library-fix.js';
import {
    state, showView, showConfirmModal,
    AnimationQueue, AnimationUtils,
    cleanupVirtualPlayerList,
    setEnergyLevel, triggerConfetti, stopConfetti,
    setupLobbyCollapsible,
    requestWakeLock, releaseWakeLock,
    isJoinRejection, joinRejectionMessage, specificErrorText, validateName,
    prefersReducedMotion
} from './player-utils.js';
import { markNameRejected, clearNameRejected, rememberLastName } from './name-field.js';  // #3391

import {
    renderPlayerList, renderDifficultyBadge, renderLobbyBriefLine, renderQRCode,
    setupQRModal, setupInviteModal, closeInviteModal,
    updateAdminControls, setupAdminControls,
    showWelcomeBackToast, showEarlyRevealToast, handleStartFailure
} from './player-lobby.js';

import {
    startCountdown, stopCountdown,
    updateGameView, handleMetadataUpdate, playRoundStartMotion,
    resetLeaderboardSummary,
    initYearSelector, handleSubmitAck, handleSubmitError,
    resetSubmissionState, cancelPendingPowerup,
    softenConnectionLostError, clearConnectionLostError,
    handleArtistGuessAck, handleMovieGuessAck, handleTitleArtistGuessAck,
    handleTitleArtistRaceGuessAck,
    handleStealAck, handleStealTargets,
    handleSabotageAck, handleSabotageTargets, handleSabotaged,
    showAdminControlBar, hideAdminControlBar,
    showReactionBar, hideReactionBar, setupReactionBar,
    showFloatingReaction, handleReactionAck,
    updateControlBarState, renderHostDrawer, renderPartyLightsLine, handleSongStopped, handleVolumeChanged,
    handleNextRound, resetNextRoundPending, setupAdminControlBar, setupRevealControls,
    resetSongStoppedState,
    renderPausedAdminActions, syncVolumeFromState,
    showIntroSplashModal, hideIntroSplashModal
} from './player-game.js';
import { applyArtistPenaltySetting } from './player-game/artist-challenge.js';  // #4284

import { closeRoundSettings } from './round-settings.js';
import { updateRevealView, setupRevealSheets, setupRevealReportBtn, setupTitleArtistVoting, stopRevealCountdown, startRevealStaging, setSongStartHint } from './player-reveal.js';

import { updateEndView, updatePausedView, handleNewGame, renderEndPlayerMessage } from './player-end.js';
// #2648: the end screen's playlist picker owns the primary button's label.
import {
    invalidateNextPlaylists, releaseGoButtonOnError, resetGoButton
} from './player-next-playlist.js';

// #2585: the guest's phone speaks the guest's language. `guestLanguage()` is
// the stored chip tap, else the browser's own preference; null means "no
// language of its own", which is the only case that follows the host.
import {
    guestLanguage, resolveStateLanguage, setupGuestLanguage, renderGuestLanguage
} from './player-language.js';

// #1706/#1707: coalesce REVEAL/PLAYING re-renders. REVEAL broadcasts fire for
// every reaction/vote/override and PLAYING for every submission; without this a
// single socket frame re-ran the whole render pipeline (full leaderboard
// innerHTML rebuild + album backdrop decode) on every phone. The shared,
// unit-tested coalescer collapses a burst into ONE render per animation frame,
// rendering only the latest payload.
import { createRenderCoalescer } from './admin/util.js';

import {
    shouldShowTour, startTour, replayTour, forceExit as exitTour, applyTourInputMode,
    setupTour, isActive as isTourActive, updateReadyCount
} from './player-tour.js';

// #1663 item 1: non-blocking toast replaces the blocking alert() (host-cannot-leave).
import { showToast } from './notify.js';
// #2646: the round-time anchor behind the host's "End round N" card.
import { noteRoundState } from './round-end-choice.js';

// #1664 item 2: retry game-status on transient errors before showing not-found.
import { fetchGameStatusWithRetry, fetchGameStatusResult, statusFailureView } from './player-game-status.js';

var utils = window.BeatifyUtils || {};
var debug = utils.debug || function() {};

// #1706/#1707: one coalesced render per phase. push(data) renders the latest
// payload of a burst on the next animation frame; .cancel() drops a pending
// render so a stale REVEAL frame can't flush into the PLAYING view after a
// phase flip (and vice-versa).
var pushRevealRender = createRenderCoalescer(updateRevealView);

// #3365: shared with player-reveal.js through state, like the rest of the session.
if (utils.createMotionGate) state.motionGate = utils.createMotionGate({ reduced: function() { return prefersReducedMotion(); } });
var pushGameRender = createRenderCoalescer(updateGameView);

// ============================================
// Constants
// ============================================

var MAX_RECONNECT_ATTEMPTS = 7;
var MAX_RECONNECT_DELAY_MS = 30000;
var RECONNECT_OVERLAY_DELAY_MS = 1000;   // #3367
var FIRST_RECONNECT_DELAY_MS = 250;      // #3367
// #1663: how long a guest may sit on "Joining…" before we surface a retry.
// The join WS has no server-side ack timeout, so a dead/slow socket would
// otherwise hang the spinner forever.
var JOIN_TIMEOUT_MS = 10000;
var STORAGE_KEY_NAME = 'beatify_player_name';
var STORAGE_KEY_GAME_ID = 'beatify_game_id';
var STORAGE_KEY_LANGUAGE = 'beatify_language';

// ============================================
// Game ID Validation
// ============================================

/**
 * Validate game ID format
 * @param {string} id - Game ID to validate
 * @returns {boolean} - True if valid format
 */
function isValidGameIdFormat(id) {
    if (!id || typeof id !== 'string') {
        return false;
    }
    return /^[a-zA-Z0-9_-]{8,16}$/.test(id);
}

// ============================================
// Session Cookie Management (Story 11.1)
// ============================================

var SESSION_COOKIE_NAME = 'beatify_session';

function setSessionCookie(sessionId) {
    var secureFlag = location.protocol === 'https:' ? '; Secure' : '';
    document.cookie = SESSION_COOKIE_NAME + '=' + sessionId +
        '; path=/beatify; SameSite=Strict; max-age=86400' + secureFlag;
}

function getSessionCookie() {
    var cookies = document.cookie.split(';');
    for (var i = 0; i < cookies.length; i++) {
        var cookie = cookies[i].trim();
        if (cookie.indexOf(SESSION_COOKIE_NAME + '=') === 0) {
            return cookie.substring(SESSION_COOKIE_NAME.length + 1);
        }
    }
    return null;
}

function clearSessionCookie() {
    document.cookie = SESSION_COOKIE_NAME + '=; path=/beatify; max-age=0';
}

// ============================================
// localStorage Helpers (Story 7-3)
// ============================================

function getStoredPlayerName() {
    try {
        var storedGameId = localStorage.getItem(STORAGE_KEY_GAME_ID);
        var storedName = localStorage.getItem(STORAGE_KEY_NAME);
        debug('[Beatify] Checking localStorage - storedGameId:', storedGameId, 'currentGameId:', state.gameId, 'storedName:', storedName);

        if (storedGameId && storedGameId === state.gameId) {
            debug('[Beatify] Game ID match, returning stored name:', storedName);
            return storedName;
        }

        if (storedGameId && storedGameId !== state.gameId) {
            debug('[Beatify] Different game ID, clearing stored data');
            localStorage.removeItem(STORAGE_KEY_NAME);
            localStorage.removeItem(STORAGE_KEY_GAME_ID);
        }
    } catch (e) {
        console.error('[Beatify] localStorage error:', e);
    }
    return null;
}

function storePlayerName(name) {
    try {
        localStorage.setItem(STORAGE_KEY_NAME, name);
        localStorage.setItem(STORAGE_KEY_GAME_ID, state.gameId);
        debug('[Beatify] Stored player name:', name, 'for game:', state.gameId);
    } catch (e) {
        console.error('[Beatify] Failed to store player name:', e);
    }
    rememberLastName(name);  // #3391
}

function clearStoredPlayerName() {
    try {
        localStorage.removeItem(STORAGE_KEY_NAME);
        localStorage.removeItem(STORAGE_KEY_GAME_ID);
    } catch (e) {
        // localStorage unavailable
    }
}

function storeGameLanguage(lang) {
    try {
        localStorage.setItem(STORAGE_KEY_LANGUAGE, lang);
    } catch (e) {
        // localStorage unavailable
    }
}

function getStoredLanguage() {
    try {
        return localStorage.getItem(STORAGE_KEY_LANGUAGE);
    } catch (e) {
        return null;
    }
}

// ============================================
// Reconnection UI (Story 7-3)
// ============================================

function getReconnectDelay() {
    // #1662: unified capped-exponential backoff shared with the spectator
    // dashboard via BeatifyUtils.reconnectBackoffDelay, so the reconnect policy
    // lives in ONE place instead of a bespoke linear ramp here (was #646:
    // 500ms x3 then linear) and an exponential curve on the dashboard.
    // state.reconnectAttempts is 1-based here (it is incremented in the onclose
    // handler BEFORE this is called); the helper never overflows for large
    // attempt counts, so the delay simply saturates at the 30s cap.
    // #3367: the first retry has to be able to finish inside the overlay's wait,
    // or a one-second first retry would show the overlay for every tiny dropout.
    if (utils.reconnectBackoffDelay) {
        return utils.reconnectBackoffDelay(state.reconnectAttempts, {
            maxDelay: MAX_RECONNECT_DELAY_MS,
            firstDelay: FIRST_RECONNECT_DELAY_MS
        });
    }
    // Fallback if utils failed to load: same capped exponential, 1-based attempt.
    return Math.min(1000 * Math.pow(2, state.reconnectAttempts - 1), MAX_RECONNECT_DELAY_MS);
}

/**
 * Build the shared WebSocket onclose handler (#1662).
 *
 * Both WS setups (connectWithSession / connectWebSocket) previously carried a
 * near-identical onclose block that diverged only in how it rescheduled the
 * reconnect. They now share the single, unit-tested orchestration in
 * BeatifyUtils.createWsCloseHandler; only the reconnect target differs and is
 * passed in as `scheduleReconnect`, so the guard/UI/backoff side effects stay
 * identical across both sockets.
 *
 * @param {Function} scheduleReconnect - performs the actual reconnect call.
 * @returns {Function} a WebSocket onclose handler.
 */
function makeSocketCloseHandler(scheduleReconnect) {
    var deps = {
        state: state,
        maxAttempts: MAX_RECONNECT_ATTEMPTS,
        getDelay: getReconnectDelay,
        scheduleReconnect: scheduleReconnect,
        stopHeartbeat: stopHeartbeat,
        onReconnecting: function(attempt, delay) {
            // #3365: a phone back from a dropped socket gets the final picture.
            if (state.motionGate) state.motionGate.reset();
            showReconnectingOverlay();
            updateReconnectStatus(attempt);
            softenConnectionLostError();  // #4071
            debug('WebSocket closed. Reconnecting in ' + delay + 'ms... (attempt ' + attempt + ')');
        },
        onGiveUp: function() {
            reconnectOverlay.stop();
            showConnectionLostView();
        }
    };
    if (utils.createWsCloseHandler) {
        return utils.createWsCloseHandler(deps);
    }
    // Fallback if utils failed to load: inline the same contract so a missing
    // shared helper degrades to (not diverges from) the canonical behaviour.
    return function() {
        deps.stopHeartbeat();
        if (state.intentionalLeave) {
            state.intentionalLeave = false;
            return;
        }
        if (state.playerName && state.reconnectAttempts < MAX_RECONNECT_ATTEMPTS) {
            state.isReconnecting = true;
            state.reconnectAttempts++;
            var delay = getReconnectDelay();
            deps.onReconnecting(state.reconnectAttempts, delay);
            setTimeout(scheduleReconnect, delay);
        } else if (state.reconnectAttempts >= MAX_RECONNECT_ATTEMPTS) {
            state.isReconnecting = false;
            deps.onGiveUp();
        }
    };
}

function showConnectionIndicator() {
    var el = document.getElementById('connection-indicator');
    if (el) {
        el.classList.remove('connection-indicator--connected');
        el.classList.add('connection-indicator--disconnected');
        el.setAttribute('aria-label', 'Disconnected');
        el.title = 'Disconnected';
    }
}

function hideConnectionIndicator() {
    var el = document.getElementById('connection-indicator');
    if (el) {
        el.classList.remove('connection-indicator--disconnected');
        el.classList.add('connection-indicator--connected');
        el.setAttribute('aria-label', 'Connected');
        el.title = 'Connected';
    }
}

function putOverlayOnScreen() {
    showConnectionIndicator();
    var overlay = document.getElementById('reconnecting-overlay');
    if (overlay) {
        overlay.classList.remove('hidden');
        if (overlay.animate && !prefersReducedMotion()) {
            overlay.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 200, easing: 'ease-out' });
        }
    }
}

function takeOverlayOffScreen() {
    var overlay = document.getElementById('reconnecting-overlay');
    if (overlay) {
        overlay.classList.add('hidden');
        overlay.classList.remove('is-back');
        if (overlay._backFade) overlay._backFade.cancel();
        overlay._backFade = null;
    }
}

/** #3367: the ring turns green, then the page clears. Taps go through already. */
function signalOverlayBack() {
    var overlay = document.getElementById('reconnecting-overlay');
    if (!overlay) return 0;
    overlay.classList.add('is-back');
    if (overlay.animate) {
        overlay._backFade = overlay.animate([{ opacity: 1 }, { opacity: 0 }], {
            delay: 260, duration: 180, easing: 'ease-in', fill: 'forwards'
        });
    }
    return 440;
}

function cancelOverlayBack() {
    var overlay = document.getElementById('reconnecting-overlay');
    if (!overlay) return;
    overlay.classList.remove('is-back');
    if (overlay._backFade) overlay._backFade.cancel();
    overlay._backFade = null;
}

// #3367: decides when the overlay shows. The fallback for a failed utils load
// behaves as before: on at once, off at once.
var reconnectOverlay = utils.createReconnectOverlay
    ? utils.createReconnectOverlay({
        delay: RECONNECT_OVERLAY_DELAY_MS,
        show: putOverlayOnScreen,
        hide: takeOverlayOffScreen,
        signal: signalOverlayBack,
        unsignal: cancelOverlayBack,
        reduced: function() { return prefersReducedMotion(); }
    })
    : { lost: putOverlayOnScreen, now: putOverlayOnScreen, back: takeOverlayOffScreen, stop: takeOverlayOffScreen };

function showReconnectingOverlay() {
    reconnectOverlay.lost();
}

function hideReconnectingOverlay() {
    reconnectOverlay.back();
}

function updateReconnectStatus(attempt) {
    var statusEl = document.getElementById('reconnect-status');
    if (statusEl) {
        statusEl.textContent = utils.t('join.reconnecting', {attempt: attempt, max: MAX_RECONNECT_ATTEMPTS});
    }
}

function showConnectionLostView() {
    showView('connection-lost-view');
}

// ============================================
// Slow / unreachable join states (#3390)
// ============================================

// The second line under "Connecting…" appears after this long.
export var SLOW_STATUS_HINT_MS = 5000;
var slowStatusHintTimer = null;

function setSlowStatusHint(visible) {
    var el = document.getElementById('loading-slow-hint');
    if (el && el.classList) el.classList.toggle('hidden', !visible);
}

function startSlowStatusHint() {
    stopSlowStatusHint();
    slowStatusHintTimer = setTimeout(function() {
        slowStatusHintTimer = null;
        setSlowStatusHint(true);
    }, SLOW_STATUS_HINT_MS);
}

function stopSlowStatusHint() {
    if (slowStatusHintTimer !== null) {
        clearTimeout(slowStatusHintTimer);
        slowStatusHintTimer = null;
    }
    setSlowStatusHint(false);
}

// The two "could not get through" screens. A guest who fixes the Wi-Fi in the
// settings app comes back to the page — that is the moment to try again.
var UNREACHABLE_VIEWS = ['offline-view', 'ha-error-view'];

function isUnreachableViewShowing() {
    return UNREACHABLE_VIEWS.some(function(id) {
        var el = document.getElementById(id);
        return !!(el && el.classList && !el.classList.contains('hidden'));
    });
}

/** Re-run the status check from an unreachable screen (#3390). */
export function recheckGameStatus() {
    showView('loading-view');
    return checkGameStatus();
}

/**
 * "Join again" on the game-stopped screen (#3794). The game this phone played
 * has a new id after a restart, so ask for the game that is open now and
 * follow it, instead of re-asking for the dead id (-> "Game Not Found").
 */
export function rejoinOpenGame() {
    showView('loading-view');
    return checkGameStatus({ rejoin: true });
}

function recheckIfUnreachable() {
    if (isUnreachableViewShowing()) recheckGameStatus();
}

// ============================================
// Game Status Check
// ============================================

/**
 * Check game status with the server.
 * Exported for #1664 retry coverage in __tests__/player-check-game-status.test.js.
 */
export async function checkGameStatus(opts) {
    if (!state.gameId) {
        showView('not-found-view');
        return;
    }

    if (!isValidGameIdFormat(state.gameId)) {
        showView('not-found-view');
        return;
    }

    // #1664 item 2: silently retry transport/server errors (network blip, 5xx,
    // JSON-parse failure, #3390 timeout) a few times. During the retries the
    // current (loading) view stays put — no flash.
    // #3390: after SLOW_STATUS_HINT_MS the loading view adds a second line, so
    // a slow Wi-Fi does not look like a hang.
    startSlowStatusHint();
    var result;
    try {
        result = await fetchGameStatusResult(state.gameId, { rejoin: !!(opts && opts.rejoin) });
    } finally {
        stopSlowStatusHint();
    }

    if (!result.ok) {
        // #3390: every attempt failed. That is "could not get through", never
        // "the game does not exist" — the guest's QR code is fine. Offline and
        // a Home Assistant error get their own screens.
        console.error('Failed to check game status after retries:', result.reason);
        showView(statusFailureView(result.reason));
        return;
    }
    var data = result.data;

    // A successful HTTP-200 {exists:false} is a legitimate "game does not exist"
    // answer from the server — show not-found immediately, no retry involved.
    if (!data.exists) {
        showView('not-found-view');
        return;
    }

    // #2947: the game this link points at was replaced by a rematch — the
    // server answers for the new game and names it. Follow it, so the join
    // and the stored name belong to the game that is actually running.
    if (data.game_id && data.game_id !== state.gameId) {
        adoptGameId(data.game_id);
    }

    if (data.phase === 'END') {
        // #2947: a reload on the podium. The session survives END (the
        // server keeps every player for the rematch), so reconnect with it:
        // the guest gets the real end view with the standings, and the
        // rematch_started broadcast reaches this phone like every other.
        if (getSessionCookie()) {
            reconnectingOnPodium = true;
            connectWithSession();
            return;
        }
        // No session — a guest who scanned the QR code during the podium.
        // Nothing to reconnect; wait on the status until the rematch lobby
        // opens, then hand them the join form.
        showView('ended-view');
        startEndedViewPoll();
        return;
    }

    var adminName = sessionStorage.getItem('beatify_admin_name');
    if (adminName) {
        return;
    }

    var sessionCookie = getSessionCookie();
    if (sessionCookie) {
        connectWithSession();
        return;
    }

    if (data.can_join) {
        showView('join-view');
    } else {
        showView('in-progress-view');
    }
}

// ============================================
// Game stopped under the guest (#3390)
// ============================================

/**
 * The game this phone played is gone from the server (GAME_NOT_STARTED).
 * Close the socket for good and say so. The phone does NOT follow into a new
 * game on its own: after a restart the new game has a new id, and joining it
 * is the guest's call (button on the view → a fresh status check).
 * #3842: `reason === 'host'` (the host ended the lobby) swaps the hint for a
 * line that does not blame a restart; any other call keeps the restart wording.
 * Exported for the #3390 tests.
 */
export function handleGameStopped(reason) {
    stopEndedViewPoll();
    state.isReconnecting = false;
    state.joinPending = false;
    reconnectOverlay.stop();
    stopHeartbeat();
    // The session belongs to the game that is gone.
    clearSessionCookie();
    // No name → the foreground/visibility handler stops reconnecting.
    state.playerName = null;
    if (state.ws) {
        state.intentionalLeave = true;
        try { state.ws.close(); } catch (e) { /* already closed */ }
        state.ws = null;
    }
    const hint = document.getElementById('game-stopped-hint');
    if (hint) {
        const key = reason === 'host' ? 'errors.gameStoppedHintHost' : 'errors.gameStoppedHint';
        hint.setAttribute('data-i18n', key);
        if (utils.t) hint.textContent = utils.t(key);
    }
    showView('game-stopped-view');
}

/**
 * The host removed this guest from the lobby (#3795). The server sends this
 * frame to the removed socket and closes it; the guest's session is gone, so
 * stop reconnecting and say so, with a way back in (the join form via a fresh
 * status check). Exported for the #3795 tests.
 */
export function handlePlayerRemoved() {
    stopEndedViewPoll();
    state.isReconnecting = false;
    state.joinPending = false;
    reconnectOverlay.stop();
    stopHeartbeat();
    clearSessionCookie();
    clearStoredPlayerName();
    // No name → the foreground/visibility handler stops reconnecting.
    state.playerName = null;
    if (state.ws) {
        state.intentionalLeave = true;
        try { state.ws.close(); } catch (e) { /* already closed */ }
        state.ws = null;
    }
    showView('removed-view');
}

// ============================================
// Ended-view status poll (#2947)
// ============================================

// How often a guest who arrived during the podium asks whether the rematch
// lobby is open. One light GET per phone; the podium lasts a minute or two.
export var ENDED_VIEW_POLL_MS = 4000;
var endedViewPollTimer = null;
var endedViewPollInFlight = false;
// Set while a podium reload is reconnecting by session, so a session the
// server no longer knows falls back to the ended view instead of a join form
// the END phase would refuse.
var reconnectingOnPodium = false;

// #3608: set when the host's first arrival on the player page reconnects by
// the session admin.js already created. That is a handoff, not a return: the
// host joined seconds ago, so reconnect_ack must not greet them "Welcome back".
var adminHandoffReconnect = false;

function isEndedViewShowing() {
    var el = document.getElementById('ended-view');
    // Without the element (unit tests) there is nothing to leave.
    return !el || !el.classList || !el.classList.contains('hidden');
}

/**
 * Point this tab at the game that replaced the one in its URL (#2947).
 * The URL is rewritten in place so a later reload lands on the same game.
 */
function adoptGameId(gameId) {
    state.gameId = gameId;
    try {
        var url = new URL(window.location.href);
        url.searchParams.set('game', gameId);
        window.history.replaceState(window.history.state, '', url.toString());
    } catch (e) {
        // No location/history (tests, very old browsers): state alone is enough.
    }
}

function stopEndedViewPoll() {
    if (endedViewPollTimer !== null) {
        clearInterval(endedViewPollTimer);
        endedViewPollTimer = null;
    }
}

function startEndedViewPoll() {
    stopEndedViewPoll();
    endedViewPollTimer = setInterval(pollEndedView, ENDED_VIEW_POLL_MS);
}

async function pollEndedView() {
    if (!isEndedViewShowing()) {
        stopEndedViewPoll();
        return;
    }
    if (endedViewPollInFlight) return;
    if (document.visibilityState === 'hidden') return;
    endedViewPollInFlight = true;
    try {
        // One attempt per tick: the next tick is the retry.
        var data = await fetchGameStatusWithRetry(state.gameId, { maxAttempts: 1 });
        // The view may have changed (or the poll stopped) while we waited.
        if (!data || endedViewPollTimer === null || !isEndedViewShowing()) return;
        if (!data.exists) {
            // The host closed the game instead of starting a rematch.
            stopEndedViewPoll();
            showView('not-found-view');
            return;
        }
        if (data.game_id && data.game_id !== state.gameId) {
            adoptGameId(data.game_id);
        }
        if (data.can_join) {
            stopEndedViewPoll();
            showView('join-view');
        }
    } finally {
        endedViewPollInFlight = false;
    }
}

// #3903: a guest on the podium whose game was ended by the host ("New game").
// Polls the status with rejoin so the answer names whatever game is open now,
// and joins its lobby under the same name. Stops when the podium is left.
var podiumFollowTimer = null;
var podiumFollowInFlight = false;

function stopPodiumFollowPoll() {
    if (podiumFollowTimer !== null) {
        clearInterval(podiumFollowTimer);
        podiumFollowTimer = null;
    }
}

function isPodiumShowing() {
    var el = document.getElementById('end-view');
    return !!el && !!el.classList && !el.classList.contains('hidden');
}

function startPodiumFollowPoll(name, oldGameId) {
    stopPodiumFollowPoll();
    podiumFollowTimer = setInterval(function() {
        pollPodiumFollow(name, oldGameId);
    }, ENDED_VIEW_POLL_MS);
}

async function pollPodiumFollow(name, oldGameId) {
    if (!isPodiumShowing()) {
        stopPodiumFollowPoll();
        return;
    }
    if (podiumFollowInFlight) return;
    if (document.visibilityState === 'hidden') return;
    podiumFollowInFlight = true;
    try {
        var data = await fetchGameStatusWithRetry(oldGameId, { maxAttempts: 1, rejoin: true });
        if (!data || podiumFollowTimer === null || !isPodiumShowing()) return;
        // Not open yet (host still picking) or still the old game: keep waiting.
        if (!data.exists || !data.game_id || data.game_id === oldGameId) return;
        if (data.phase !== 'LOBBY') return;
        stopPodiumFollowPoll();
        adoptGameId(data.game_id);
        state.intentionalLeave = false;
        connectWebSocket(name);
        startJoinTimeout();
    } finally {
        podiumFollowInFlight = false;
    }
}

// ============================================
// Admin Status (Story 3.5)
// ============================================

/**
 * True when ``name`` is the name this tab's host joined under (#2887).
 * admin.js writes beatify_admin_name when the host joins as a player; a plain
 * guest never has it.
 */
function isStoredHostName(name) {
    var adminName = null;
    try { adminName = sessionStorage.getItem('beatify_admin_name'); } catch (e) { /* private mode */ }
    return !!adminName && !!name && adminName.toLowerCase() === name.toLowerCase();
}

function checkAdminStatus() {
    var storedAdmin = sessionStorage.getItem('beatify_is_admin');
    var storedName = sessionStorage.getItem('beatify_admin_name');

    if (storedAdmin === 'true' && storedName) {
        state.isAdmin = true;
        state.playerName = storedName;
        sessionStorage.removeItem('beatify_is_admin');
    }
    return state.isAdmin;
}

// ============================================
// WebSocket Client (Story 3.2)
// ============================================

// Connection heartbeat (#967).
// The server pings the client (aiohttp heartbeat), but nothing on the client
// notices server *silence*. On a half-open socket the browser never fires
// onclose, so the player never reconnects and freezes on the last view while
// the game moves on. This client-side heartbeat sends an app-level ping on an
// interval; if no message arrives from the server for HEARTBEAT_TIMEOUT_MS,
// the socket is treated as dead and force-closed to trigger the reconnect
// path — which pulls fresh state and unsticks the player.
var HEARTBEAT_INTERVAL_MS = 15000;
var HEARTBEAT_TIMEOUT_MS = 40000;
var heartbeatTimer = null;

function startHeartbeat() {
    stopHeartbeat();
    state.lastServerActivity = Date.now();
    heartbeatTimer = setInterval(function() {
        if (!state.ws || state.ws.readyState !== WebSocket.OPEN) {
            return;
        }
        if (Date.now() - state.lastServerActivity > HEARTBEAT_TIMEOUT_MS) {
            console.warn('[Beatify] No server activity for '
                + HEARTBEAT_TIMEOUT_MS + 'ms — socket appears dead, forcing reconnect');
            try { state.ws.close(); } catch (e) { /* onclose drives reconnect */ }
            return;
        }
        try {
            state.ws.send(JSON.stringify({ type: 'ping' }));
        } catch (e) { /* next tick detects the dead socket via the timeout */ }
    }, HEARTBEAT_INTERVAL_MS);
}

function stopHeartbeat() {
    if (heartbeatTimer) {
        clearInterval(heartbeatTimer);
        heartbeatTimer = null;
    }
}

/**
 * Connect with session cookie (Story 11.2)
 */
function connectWithSession() {
    var sessionCookie = getSessionCookie();
    if (!sessionCookie) return;

    // Guard: don't open a second WebSocket if one is already connecting/open
    if (state.ws && (state.ws.readyState === WebSocket.CONNECTING || state.ws.readyState === WebSocket.OPEN)) {
        return;
    }

    // #1701: stamp the attempt so the visibilitychange foreground reconnect can
    // throttle bursts instead of hammering the server's per-IP WS rate limit.
    state.lastConnectStartedAt = Date.now();

    // #1700: the INITIAL session reconnect (before any reconnect_ack has set
    // state.playerName) had no failure path. The onclose ladder is gated on
    // state.playerName, so a first WS that fails to open retried nothing and
    // left the player on the loading spinner forever. Arm the join watchdog
    // around this initial connect: any server frame (reconnect_ack / state)
    // clears it via handleServerMessage → clearJoinTimeout, and if the socket
    // stalls the watchdog surfaces a retry instead of an infinite spinner.
    // Reconnects (playerName already known) keep relying on the onclose ladder.
    if (!state.playerName) {
        startJoinTimeout();
    }

    var wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    var wsUrl = wsProtocol + '//' + window.location.host + '/beatify/ws';

    state.ws = new WebSocket(wsUrl);

    state.ws.onopen = function() {
        state.reconnectAttempts = 0;
        state.isReconnecting = false;
        hideReconnectingOverlay();
        hideConnectionIndicator();
        clearConnectionLostError();  // #4071
        startHeartbeat();

        state.ws.send(JSON.stringify({
            type: 'reconnect',
            session_id: sessionCookie
        }));
    };

    state.ws.onmessage = function(event) {
        try {
            var data = JSON.parse(event.data);
            handleServerMessage(data);
        } catch (e) {
            console.error('Failed to parse WebSocket message:', e);
        }
    };

    // #1662: shared onclose orchestration. This socket prefers the session
    // reconnect while the cookie exists, else falls back to a name-based join.
    state.ws.onclose = makeSocketCloseHandler(function() {
        if (getSessionCookie()) {
            connectWithSession();
        } else {
            connectWebSocket(state.playerName);
        }
    });

    state.ws.onerror = function(err) {
        console.error('WebSocket error:', err);
    };
}

/**
 * Connect to WebSocket and send join message
 * @param {string} name - Player name
 */
function connectWebSocket(name) {
    // Already connected under the same name? No-op, keep the existing socket.
    var wsLive = state.ws && (state.ws.readyState === WebSocket.CONNECTING || state.ws.readyState === WebSocket.OPEN);
    if (wsLive && state.playerName === name) {
        return;
    }

    // Already connected under a DIFFERENT name? Close the old socket cleanly
    // and rejoin. Without this, the guard below silently returns and the
    // server keeps the player under the old identity while the client thinks
    // it changed. Regression guard: this path is hit when the user leaves &
    // rejoins in the same tab, or when an admin handoff reuses a live socket.
    if (wsLive) {
        if (!state.isAdmin) {
            try {
                state.ws.send(JSON.stringify({ type: 'leave' }));
            } catch (e) { /* CONNECTING state — server-side disconnect will clean up */ }
        }
        state.intentionalLeave = true;
        try { state.ws.close(); } catch (e) { /* ignore */ }
        state.ws = null;
        // Session cookie is tied to the old player; drop it so the new join
        // starts a fresh server session under the new name.
        clearSessionCookie();
    }

    state.playerName = name;
    storePlayerName(name);
    // #2499: playerName is set optimistically here, before the server has
    // acknowledged anything, so it cannot tell a refused join from a mid-game
    // error. This flag can: it is raised on every connect attempt and lowered
    // by join_ack / reconnect_ack.
    state.joinPending = true;

    // #1701: stamp the attempt for the foreground-reconnect throttle.
    state.lastConnectStartedAt = Date.now();

    var wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    var wsUrl = wsProtocol + '//' + window.location.host + '/beatify/ws';

    state.ws = new WebSocket(wsUrl);

    state.ws.onopen = async function() {
        state.reconnectAttempts = 0;
        state.isReconnecting = false;
        hideReconnectingOverlay();
        hideConnectionIndicator();
        clearConnectionLostError();  // #4071
        startHeartbeat();

        var joinMsg = { type: 'join', name: name };
        if (state.isAdmin) {
            // #998: claiming the host role on the player page requires a
            // logged-in HA user. ensureAuthenticated() returns the token, or
            // redirects to HA login (this tab navigates away). The server
            // validates ha_token before granting the admin claim.
            joinMsg.is_admin = true;
            joinMsg.ha_token = await BeatifyAuth.ensureAuthenticated();
        }
        state.ws.send(JSON.stringify(joinMsg));
    };

    state.ws.onmessage = function(event) {
        try {
            var data = JSON.parse(event.data);
            handleServerMessage(data);
        } catch (e) {
            console.error('Failed to parse WebSocket message:', e);
        }
    };

    // #1662: shared onclose orchestration. The name-based join reconnects by
    // rejoining under the same name (its original, unchanged behaviour).
    state.ws.onclose = makeSocketCloseHandler(function() {
        connectWebSocket(state.playerName);
    });

    state.ws.onerror = function(err) {
        console.error('WebSocket error:', err);
    };
}

// Set on state so end module can call without circular dep
state.connectWithSession = connectWithSession;
state.connectWebSocket = connectWebSocket;

// #3941: host taps (Start Game, volume) go through here. A closed socket shows
// the reconnect overlay at once instead of swallowing the tap; a silent dropout
// without a tap keeps the one-second wait from #3367.
function reconnectPending() {
    if (state.isReconnecting) return true;
    var ws = state.ws;
    return !!ws && (ws.readyState === WebSocket.CONNECTING || ws.readyState === WebSocket.CLOSING);
}

function reconnectAfterTap() {
    // The onclose ladder only retries with a name. Without one there is nothing
    // to retry: the existing connection-lost view with its retry button.
    if (!state.playerName) {
        reconnectOverlay.stop();
        showConnectionLostView();
        return;
    }
    state.isReconnecting = true;
    if (getSessionCookie()) {
        connectWithSession();
    } else {
        connectWebSocket(state.playerName);
    }
}

var tapDeps = {
    getWs: function() { return state.ws; },
    showNow: function() { reconnectOverlay.now(); },
    reconnectPending: reconnectPending,
    reconnect: reconnectAfterTap
};

state.sendOrReconnect = function(msg) {
    if (utils.sendOrReconnect) return utils.sendOrReconnect(msg, tapDeps);
    // Fallback if utils failed to load: the same contract, inline.
    if (state.ws && state.ws.readyState === WebSocket.OPEN) {
        state.ws.send(JSON.stringify(msg));
        return true;
    }
    tapDeps.showNow();
    if (!reconnectPending()) reconnectAfterTap();
    return false;
};

// ============================================
// Server Message Handler
// ============================================

/**
 * Handle messages from server
 * @param {Object} data - Parsed message data
 */
function handleServerMessage(data) {
    // Heartbeat: any inbound message proves the socket is alive (#967).
    state.lastServerActivity = Date.now();
    if (data.type === 'pong') {
        return;
    }

    // #1663: the server answered, so the initial join isn't hanging — cancel the
    // join watchdog before it can wrongly reset a join that actually succeeded.
    clearJoinTimeout();

    // #1287: cold-start bridge. The admin pressed start; the server fires this
    // the moment it begins connecting the Music Assistant speaker + loading
    // round 1 (~10-15s of otherwise-empty wait). Show the animated vinyl-disc
    // loader; the subsequent PLAYING `state` broadcast replaces it. Only players
    // already past the join screen (i.e. who saw the lobby) should see it — a
    // visitor still on the join form keeps their form.
    if (data.type === 'game_starting') {
        // #3797: the game is starting, so the tour is over. Its 4 s auto-advance
        // would otherwise reach "waiting for host" on top of the starting view.
        if (isTourActive()) exitTour();
        state.gameStartingAt = Date.now();
        var loadingEl = document.getElementById('loading-view');
        var lobbyEl = document.getElementById('lobby-view');
        var joinEl = document.getElementById('join-view');
        var lobbyActive = lobbyEl && !lobbyEl.classList.contains('hidden');
        var loadingActive = loadingEl && !loadingEl.classList.contains('hidden');
        var joinActive = joinEl && !joinEl.classList.contains('hidden');
        if (lobbyActive || loadingActive || !joinActive) {
            showView('starting-view');
        }
        return;
    }

    // #3604: a round 2+ start is waiting on the music service, or its song
    // failed and the next one is tried. A pill on the reveal, no toast.
    if (data.type === 'song_starting' || data.type === 'song_start_failed') {
        setSongStartHint(data.type === 'song_start_failed' ? 'failed' : 'loading');
        return;
    }

    var joinBtn = document.getElementById('join-btn');
    var nameInput = document.getElementById('name-input');

    if (data.type === 'state') {
        // #3365: did this phone live through what it is about to animate?
        if (state.motionGate) state.motionGate.enter(data.phase, data.round);
        // #2586: the sheet does not outlive its reveal.
        if (data.phase !== 'REVEAL') closeRoundSettings();
        // #1765: the server sends a slim in-round leaderboard ({rank, name,
        // rank_change}). Re-attach each player's score/streak/connected/… from
        // data.players by name once, here (into a shallow copy), so every
        // downstream consumer (standings, previous-state snapshot, cached
        // lastLeaderboard, steal modal) sees full entries with no per-callsite
        // change.
        if (data.leaderboard) {
            data = Object.assign({}, data, {
                leaderboard: utils.hydrateLeaderboard(data.leaderboard, data.players)
            });
        }
        var players = data.players || [];
        var currentPlayer = players.find(function(p) { return p.name === state.playerName; });
        if (currentPlayer) {
            state.isAdmin = currentPlayer.is_admin === true;
        }

        // #2562: `player_reaction` frames arrive outside the phase switch below,
        // and what the phone does with one now depends on the phase — bubbles
        // at the reveal, TV only during the round. Remember it here, where every
        // state frame passes, rather than making each consumer guess.
        state.currentPhase = data.phase;
        applyArtistPenaltySetting(data);  // #4284

        // Apply language from game state (Story 12.4, 16.3)
        if (data.language) {
            storeGameLanguage(data.language);
            // #2585: the host's pick is the room's default, not a command. A
            // phone that has a supported language of its own — tapped or
            // detected — keeps it, and re-asserts it here in case a frame
            // arrived before the join screen had settled. Only a phone with no
            // supported language of its own follows the host.
            var targetLanguage = resolveStateLanguage(guestLanguage(), data.language);
            if (typeof BeatifyI18n !== 'undefined' && targetLanguage !== BeatifyI18n.getLanguage()) {
                BeatifyI18n.setLanguage(targetLanguage).then(function() {
                    BeatifyI18n.initPageTranslations();
                    // The join screen's language line names the language in
                    // force, so it has to be redrawn when the host's pick lands
                    // on a phone that follows it.
                    renderGuestLanguage();
                    renderPlayerList(players);
                    if (data.difficulty) {
                        renderDifficultyBadge(data.difficulty, data.title_artist_mode);
                    }
                    // #2647: the brief is generated prose — it has to be rebuilt
                    // when the locale lands, not just re-labelled in place.
                    if (data.phase === 'LOBBY') {
                        renderLobbyBriefLine(data);
                    }
                    if (data.phase === 'REVEAL') {
                        pushRevealRender(data);
                    }
                    // Re-apply control bar labels after language load (#300)
                    // updateControlBarState() uses utils.t() which needs i18n ready
                    if (data.phase === 'PLAYING' || data.phase === 'REVEAL') {
                        updateControlBarState(data.phase, data);
                        // #2723: the drawer's subtitle is a sentence, not a
                        // label — it has to be rebuilt when the locale lands,
                        // same reason as the lobby brief above.
                        renderHostDrawer(data);
                        renderPartyLightsLine(data);   // #2649
                    }
                    // #2645: the pause screen is an announcement plus four
                    // sentences — generated prose, not labels, and the
                    // headline carries no data-i18n at all, so a locale
                    // arriving late has to rebuild it rather than swap it.
                    if (data.phase === 'PAUSED') {
                        updatePausedView(data);
                        renderPausedAdminActions(data);
                    }
                });
            }
        }

        // #2646: re-anchor "how much of the round is left" on every broadcast,
        // in every phase. It decides whether the host's Next asks first, and a
        // non-PLAYING payload clears the anchor so the reveal's own Next never
        // does.
        noteRoundState(data);

        // #1009: capture the join URL from any phase, so the in-game
        // "Invite players" button works even when this client never saw
        // the lobby (e.g. the admin joins as a player mid-game).
        if (data.join_url) {
            renderQRCode(data.join_url);
        }

        if (data.phase === 'LOBBY') {
            stopCountdown();
            stopRevealCountdown();
            pushGameRender.cancel();     // #1707: drop any pending coalesced render
            pushRevealRender.cancel();   // #1706
            hideAdminControlBar();
            hideReactionBar();
            state.currentRoundNumber = 0;
            setEnergyLevel('warmup');
            var startBtn = document.getElementById('start-game-btn');
            if (startBtn) {
                startBtn.disabled = false;
                startBtn.innerHTML = '<span class="btn-icon" aria-hidden="true">🎉</span><span data-i18n="lobby.startGame">' + utils.t('lobby.startGame') + '</span>';
            }

            // Cache lobby meta for the ready screen's waiting-count line
            state.lastPlayerCount = players.length;
            state.lastDifficulty = data.difficulty
                ? (utils.t ? utils.t('game.difficulty' + data.difficulty.charAt(0).toUpperCase() + data.difficulty.slice(1)) : data.difficulty)
                : '';

            applyTourInputMode(data);  // #4355: also covers a later replay

            // Onboarding v2 gate: first-time players land on the tour, not the lobby.
            // Returning players (localStorage flag) and onboarded server-side players
            // fall straight through to lobby-view. Admin always skips the tour.
            if (!isTourActive() && shouldShowTour(currentPlayer)) {
                startTour();
            } else {
                // Show lobby unless the ready screen is mid-hold (brief dwell after tour)
                var readyView = document.getElementById('ready-view');
                var readyVisible = readyView && !readyView.classList.contains('hidden');
                // #3825: a LOBBY frame right behind game_starting (the guest's
                // forced tour exit sends player_onboarded, the server answers
                // with one) must not pull the phone off the starting view.
                var startingEl = document.getElementById('starting-view');
                var startingUp = startingEl && !startingEl.classList.contains('hidden')
                    && state.gameStartingAt && (Date.now() - state.gameStartingAt) < 5000;
                if (!readyVisible && !isTourActive() && !startingUp) {
                    showView('lobby-view');
                }
                // Keep the ready count line fresh while the ready screen is up
                if (readyVisible) {
                    updateReadyCount(players, state.lastDifficulty);
                }
            }

            renderPlayerList(players);
            if (data.difficulty) {
                renderDifficultyBadge(data.difficulty, data.title_artist_mode);
            }
            renderLobbyBriefLine(data);  // #2647
            updateAdminControls(players);
        } else if (data.phase === 'PLAYING') {
            // If game started while player was on tour, dump them into the game.
            if (isTourActive()) {
                exitTour();
            }
            stopConfetti();
            stopRevealCountdown();  // leaving REVEAL for the next round
            requestWakeLock(); // #622: keep screen on during gameplay
            var newRound = data.round || 1;
            if (newRound !== state.currentRoundNumber) {
                state.currentRoundNumber = newRound;
                resetSubmissionState();
            }
            resetNextRoundPending();
            setEnergyLevel('party');
            showView('game-view');
            closeInviteModal();
            pushRevealRender.cancel();   // #1706: leaving REVEAL — drop stale render
            pushGameRender(data);        // #1707: coalesced PLAYING render
            if (data.intro_splash_pending) {
                showIntroSplashModal(state.isAdmin);
            } else {
                hideIntroSplashModal();
            }
            if (data.difficulty) {
                renderDifficultyBadge(data.difficulty, data.title_artist_mode);
            }
            if (data.deadline) {
                // #1662: pass the server's relative seconds_remaining so the
                // countdown anchors to the client's own clock (skew-immune).
                // #4299: the "♪ Song" timer shows ♪ instead of seconds.
                startCountdown(data.deadline, data.seconds_remaining, { song: data.song_timer === true });
            }
            initYearSelector();
            // #3367: once per round this phone saw begin, never on a repeat frame.
            if (state.motionGate && state.motionGate.takeRoundStart()) playRoundStartMotion(data);
            showAdminControlBar();
            updateControlBarState('PLAYING', data);
            renderHostDrawer(data);     // #2723
            renderPartyLightsLine(data);  // #2649
            syncVolumeFromState(data);  // #2557
            // #2562: the reaction bar during PLAYING belongs to whoever is done
            // with the round, which this switch cannot see. syncInRoundReactionBar()
            // inside the coalesced game render owns it. Hiding it here as well
            // would flip it off and on again on every state broadcast.
        } else if (data.phase === 'REVEAL') {
            if (isTourActive()) exitTour();  // #3797: a game phase ends the tour
            stopCountdown();
            cancelPendingPowerup();  // #3391: an unsent steal/sabotage dies with the round
            hideIntroSplashModal();  // #3093: the splash can only live in PLAYING
            if (data.early_reveal) {
                showEarlyRevealToast();
            }
            setEnergyLevel('party');
            // #2702: arm the reveal's three beats BEFORE the view is shown.
            // pushRevealRender defers to the next frame, so starting the beats
            // inside the renderer would paint the whole reveal once and then
            // collapse it back to beat one — a flash instead of a build-up.
            // #3365: a phone that did not watch the round come to an end gets
            // the final picture straight away (no gate: keep the beats).
            if (!state.motionGate || state.motionGate.isLive()) startRevealStaging(data);
            showView('reveal-view');
            pushGameRender.cancel();     // #1707: leaving PLAYING — drop stale render
            pushRevealRender(data);      // #1706: coalesced REVEAL render
            showAdminControlBar();
            updateControlBarState('REVEAL');
            renderHostDrawer(data);     // #2723
            renderPartyLightsLine(data);  // #2649
            syncVolumeFromState(data);  // #2557
            // #2562: nothing to reset on REVEAL entry any more. The
            // one-per-reveal budget (#1757) is gone; the brake is a time
            // throttle that deliberately keeps running across the phase
            // boundary, and the bar re-arms itself when the cooldown expires.
            // Re-enabling the buttons here would hand the player a tap the
            // server is still going to swallow.
            showReactionBar();
        } else if (data.phase === 'PAUSED') {
            if (isTourActive()) exitTour();  // #3797: a game phase ends the tour
            stopCountdown();
            cancelPendingPowerup();  // #3391
            // #3093: a pause during a pending splash keeps the flag on the server,
            // and the PLAYING frame after resume re-opens the modal above.
            hideIntroSplashModal();
            stopRevealCountdown();
            pushGameRender.cancel();
            pushRevealRender.cancel();
            hideAdminControlBar();
            hideReactionBar();
            setEnergyLevel('warmup');
            showView('paused-view');
            updatePausedView(data);
            // #2551: the control bar is hidden in PAUSED, so the host needs
            // their own resume/end inside the paused view itself.
            // #2645: and, for a pause the host set, the announcement list.
            renderPausedAdminActions(data);
        } else if (data.phase === 'END' && data.game_stats && data.game_stats.total_rounds === 0) {
            // #3816: the host ended a lobby that never played a round. There is
            // no podium to show (only "---" and "#?"), so say the game ended
            // via the existing game-stopped view (#3390) with its "Join again".
            if (isTourActive()) exitTour();
            releaseWakeLock();
            handleGameStopped('host');
        } else if (data.phase === 'END') {
            if (isTourActive()) exitTour();  // #3797: a game phase ends the tour
            stopCountdown();
            cancelPendingPowerup();  // #3391
            stopRevealCountdown();
            hideIntroSplashModal();  // #3093
            pushGameRender.cancel();
            pushRevealRender.cancel();
            hideAdminControlBar();
            hideReactionBar();
            releaseWakeLock(); // #622: allow screen to sleep again
            state.currentRoundNumber = 0;
            setEnergyLevel('warmup');
            showView('end-view');
            updateEndView(data);
            clearStoredPlayerName();
        }
    } else if (data.type === 'join_ack') {
        state.joinPending = false;  // #2499
        // #646: Request wake lock early — not just during PLAYING
        requestWakeLock();
        if (data.session_id) {
            setSessionCookie(data.session_id);
        }
        try {
            sessionStorage.removeItem('beatify_admin_name');
            sessionStorage.removeItem('beatify_is_admin');
        } catch (e) {
            // Ignore storage errors
        }
    } else if (data.type === 'reconnect_ack') {
        state.joinPending = false;  // #2499
        reconnectingOnPodium = false;  // #2947
        var wasAdminHandoff = adminHandoffReconnect;  // #3608
        adminHandoffReconnect = false;
        if (data.success && data.name) {
            state.playerName = data.name;
            storePlayerName(data.name);
            if (!wasAdminHandoff) {
                showWelcomeBackToast(data.name);
            }
        } else {
            clearSessionCookie();
            clearStoredPlayerName();
            state.playerName = null;
            showView('join-view');
        }
    } else if (data.type === 'submit_ack') {
        handleSubmitAck();
    } else if (data.type === 'metadata_update') {
        handleMetadataUpdate(data.song);
    } else if (data.type === 'error') {
        releaseGoButtonOnError();  // #3117: a rejected rematch must not strand the spinner
        if (data.code === 'ROUND_EXPIRED' || data.code === 'ALREADY_SUBMITTED') {
            handleSubmitError(data);
            return;
        }
        // #2499: a rejected join, handled before the in-game branches. The
        // joinPending flag is what distinguishes "the join failed" from
        // "something went wrong mid-game" — GAME_ENDED reaches both paths and
        // means different things in each.
        if (isJoinRejection(data.code, state.joinPending)) {
            // #2532: look the code up instead of echoing the server's English.
            failJoin(joinRejectionMessage(data.code, data.message, utils.t, data));
            return;
        }
        if (data.code === 'PLAYER_REMOVED') {
            handlePlayerRemoved();  // #3795
            return;
        }
        if (data.code === 'GAME_ENDED') {
            showView('end-view');
            return;
        }
        if (data.code === 'GAME_NOT_STARTED') {
            // #3390: the server has no game at all — after a Home Assistant
            // restart or a reset the reconnect lands here. onopen already
            // dropped the overlay and the dot says "Connected", so without
            // this branch the guest froze on the last view with no text.
            handleGameStopped();
            return;
        }
        if (data.code === 'NOT_ADMIN') {
            state.isAdmin = false;
            hideAdminControlBar();
            console.warn('Admin action rejected: not admin');
            return;
        }
        if (data.code === 'SESSION_TAKEOVER') {
            // #1718: NOT a network failure — the player reopened the game on
            // another device/tab. Show dedicated copy (no "check your network"
            // hint, no blind Try-Again that would just race the takeover); the
            // rejoin button starts a fresh join instead.
            state.isReconnecting = false;
            reconnectOverlay.stop();
            state.playerName = null;
            showView('session-takeover-view');
            console.warn('Session taken over by another tab');
            return;
        }
        if (data.code === 'SESSION_NOT_FOUND') {
            // #646: Don't clear session cookie during reconnect — may be transient
            if (state.isReconnecting) {
                console.warn('SESSION_NOT_FOUND during reconnect, will retry with session');
                return;
            }
            clearSessionCookie();
            state.intentionalLeave = true;
            if (state.ws) {
                state.ws.close();
            }
            // #2947: a podium reload whose session is gone cannot join an
            // ended game — wait for the rematch lobby like a fresh arrival.
            if (reconnectingOnPodium) {
                reconnectingOnPodium = false;
                showView('ended-view');
                startEndedViewPoll();
                return;
            }
            showView('join-view');
            return;
        }
        if (data.code === 'ADMIN_CANNOT_LEAVE') {
            state.intentionalLeave = false;
            // #1663 item 1: non-blocking toast (was blocking alert()).
            // #2582: erst den uebersetzten Code, dann erst den Servertext.
            // #2532 und #2553 haben die uebrigen Fehlerpfade auf diese
            // Reihenfolge gebracht; dieser Zweig blieb auf `data.message ||`
            // stehen und las `errors.ADMIN_CANNOT_LEAVE` deshalb nie — obwohl
            // der Schluessel in allen sechs Sprachen existiert.
            // #3076: der spezifische Satz zuerst, das generische errors.<CODE> danach.
            var admLeave = specificErrorText(data, utils.t)
                || (typeof utils.t === 'function'
                    ? utils.t('errors.ADMIN_CANNOT_LEAVE') : '');
            if (!admLeave || String(admLeave).indexOf('errors.') === 0) {
                admLeave = data.message || 'Host cannot leave. End the game instead.';
            }
            showToast(admLeave);
            return;
        }
        if (data.code === 'INVALID_ACTION' && data.message === 'No song playing') {
            resetSongStoppedState();
            console.warn('[Beatify] Stop song failed: No song playing');
            return;
        }
        // #2338: everything that reaches this point stays in the game.
        //
        // This used to be the other way round — a handful of codes were
        // listed as benign and anything else fell through to the join screen
        // below, wiping the stored session with it. The server sends 17 error
        // codes to players and this file recognised 8. Seven of the unlisted
        // ones are reachable in normal play: FROZEN, ELIMINATED, NOT_IN_GAME,
        // NO_SABOTAGE_AVAILABLE and the three NO_*_CHALLENGE codes.
        //
        // What that looked like in a living room: a sabotaged player taps
        // Submit while their local freeze window and the server's disagree by
        // a few hundred milliseconds, the server answers FROZEN — and instead
        // of "you are frozen" they get the join form, with their name gone,
        // mid-round, in front of everyone.
        //
        // #934 fixed exactly this for INVALID_ACTION and left the shape
        // intact, so the next unlisted code brought it straight back. The
        // list above now names only the codes that genuinely end a session
        // (SESSION_TAKEOVER, SESSION_NOT_FOUND, GAME_ENDED) and each returns
        // on its own. Anything else is surfaced inline, which means a new
        // server-side code can no longer throw anyone out.
        console.warn('[Beatify] Action rejected:', data.code, data.message);
        // #2551: in the lobby this is a failed START, not a failed guess.
        // handleSubmitError writes onto the hidden in-game submit button, so
        // the host was left staring at "Starting…" with the reason invisible.
        if (handleStartFailure(data)) return;
        handleSubmitError(data);
    } else if (data.type === 'song_stopped') {
        handleSongStopped();
    } else if (data.type === 'song_skipped') {
        // #3261: the host swapped the song. The round number stays the same,
        // so the PLAYING handler's round-change reset never runs — reset the
        // guess and the stop state here, then say what happened.
        resetSubmissionState();
        resetSongStoppedState();
        showToast(utils.t('game.songSkippedToast', { n: data.round }), { type: 'info' });
    } else if (data.type === 'volume_changed') {
        handleVolumeChanged(data.level);
    } else if (data.type === 'game_ended') {
        if (state.currentPhase === 'LOBBY') {
            // #3823: the host ended or reset a lobby over REST (end-game /
            // force-reset) — no END state frame comes, only game_ended. No
            // round was played, so there is no podium: same game-stopped view
            // as the #3816 END frame with total_rounds 0.
            if (isTourActive()) exitTour();
            releaseWakeLock();
            handleGameStopped('host');
        } else {
            handleGameEnded();
        }
    } else if (data.type === 'rematch_started') {
        debug('[Player] Rematch started - transitioning to lobby');
        AnimationQueue.clear();
        stopConfetti();
        resetLeaderboardSummary();  // #1663: drop the previous game's leader badge
        showView('lobby-view');
        // Reset any rematch button spinner (in case admin triggered this).
        // #2648: the picker owns the label now — it names the playlist the
        // button will start, so a hard-coded '🔁' here would overwrite it with
        // an emoji the host never chose.
        resetGoButton();
        // The next podium is a different game: the playlist just played and
        // the recently-played history will both have moved on by then.
        invalidateNextPlaylists();
        var sessionId = getSessionCookie();
        if (sessionId) {
            if (state.ws && state.ws.readyState === WebSocket.OPEN) {
                // Existing WS still alive — reuse it (avoid creating a second connection)
                state.reconnectAttempts = 0;
                state.ws.send(JSON.stringify({ type: 'reconnect', session_id: sessionId }));
            } else {
                // WS was closed — open a fresh one
                state.reconnectAttempts = 0;
                connectWithSession();
            }
        }
    } else if (data.type === 'left') {
        handleLeftGame();
    } else if (data.type === 'steal_targets') {
        handleStealTargets(data);
    } else if (data.type === 'steal_ack') {
        handleStealAck(data);
    } else if (data.type === 'sabotage_targets') {  // #1665
        handleSabotageTargets(data);
    } else if (data.type === 'sabotage_ack') {  // #1665
        handleSabotageAck(data);
    } else if (data.type === 'sabotaged') {  // #1665 — private hit for the target
        handleSabotaged(data);
    } else if (data.type === 'artist_guess_ack') {
        handleArtistGuessAck(data);
    } else if (data.type === 'movie_guess_ack') {
        handleMovieGuessAck(data);
    } else if (data.type === 'title_artist_guess_ack') {
        handleTitleArtistGuessAck(data);
    } else if (data.type === 'title_artist_race_guess_ack') {
        handleTitleArtistRaceGuessAck(data);  // #3557
    } else if (data.type === 'player_reaction') {
        // #2562: during the round the bubbles fly on the TV only. The phone in
        // a still-thinking player's hand is a working surface — they are
        // dragging a slider on it — and a reaction floating across it is a poke
        // at the one person who can least afford one. The shared screen is
        // where the encouragement belongs. At the reveal nobody is working, so
        // the phones keep showing them exactly as they always have.
        if (state.currentPhase === 'REVEAL') {
            showFloatingReaction(data.player_name, data.emoji);
        }
    } else if (data.type === 'reaction_ack') {
        handleReactionAck(data);
    }
}

// ============================================
// Game Life Cycle Handlers
// ============================================

function handleLeftGame() {
    clearStoredPlayerName();
    clearSessionCookie();

    state.playerName = null;
    state.isAdmin = false;

    showView('join-view');
}

// #2583: `handleLeaveGame` sat here — the confirm-modal flow behind a
// leave button that player.html has never had. `handleLeftGame` above
// still runs: the server can end a player's session, and that path is
// live. Only the client-initiated half was unreachable. The
// `.leave-game-container` rules in styles.css went with it.

function handleGameEnded() {
    var wasAdmin = state.isAdmin;
    var followName = state.playerName;
    var endedGameId = state.gameId;

    clearStoredPlayerName();
    try {
        sessionStorage.removeItem('beatify_admin_name');
        sessionStorage.removeItem('beatify_is_admin');
    } catch (e) {
        // Ignore storage errors
    }

    cleanupVirtualPlayerList();

    AnimationQueue.clear();
    stopConfetti();

    state.playerName = null;
    state.isAdmin = false;

    if (state.ws && state.ws.readyState === WebSocket.OPEN) {
        state.ws.close();
    }
    state.ws = null;

    var endView = document.getElementById('end-view');
    if (!endView || !endView.classList.contains('hidden')) {
        // #3714: the podium is already up (host tapped New game from the end
        // screen). Keep it, but the "stay put · no rescanning" promise is now
        // false: the socket is closed and the new game has a new id. Swap in
        // the rescan message and take the host's controls away.
        if (endView) {
            var msgEl = document.getElementById('end-player-message');
            if (msgEl) {
                renderEndPlayerMessage(msgEl);
                msgEl.classList.remove('hidden');
            }
            var ctrlEl = document.getElementById('end-admin-controls');
            if (ctrlEl) ctrlEl.classList.add('hidden');
        }
        // #3903: the new game has a new id and this socket is closed, but the
        // phone must not stay stranded on the podium. Follow the host into the
        // new game's lobby under the same name.
        if (!wasAdmin && followName) startPodiumFollowPoll(followName, endedGameId);
        return;
    }

    // #2618: this block used to be two English literals written straight into
    // innerHTML, in the middle of an otherwise translated page. The rendering
    // moved to player-end.js, where the rest of the end view lives, and now
    // goes through i18n.
    renderEndPlayerMessage(document.getElementById('end-player-message'));

    showView('end-view');
}

// ============================================
// Join Form
// ============================================

function showJoinError(message) {
    var validationMsg = document.getElementById('name-validation-msg');
    if (validationMsg) {
        validationMsg.textContent = message;
        validationMsg.classList.remove('hidden');
    }
}

// #2499: a join the server refused — name taken, name invalid, game full,
// game over. The socket stays open and the join watchdog has already been
// cleared (the server did answer), so without this the join button sits
// disabled on "Joining…" for good and the message lands on the submit button
// of the hidden game view. The stored name is cleared as well, or a reload
// re-joins with the same rejected name and hangs on "Connecting to game…".
// Mirrors handleJoinTimeout() below, which does the same recovery for silence.
// The predicate lives in player-utils.js so it can be tested on its own.
function failJoin(message) {
    clearJoinTimeout();
    state.joinPending = false;
    state.intentionalLeave = true;
    if (state.ws) {
        try { state.ws.close(); } catch (e) { /* ignore */ }
        state.ws = null;
    }
    clearStoredPlayerName();

    // #2506: the button reset moved into showView('join-view') below, so every
    // route back to the join view gets it, not just this one.
    showJoinError(message);
    showView('join-view');
    // After showView: the field has to be on screen to take the focus.
    markNameRejected(document.getElementById('name-input'));
}



function handleJoinClick() {
    var nameInput = document.getElementById('name-input');
    var joinBtn = document.getElementById('join-btn');
    var validationMsg = document.getElementById('name-validation-msg');
    if (!nameInput || !joinBtn) return;

    var result = validateName(nameInput.value);
    if (!result.valid) return;

    joinBtn.disabled = true;
    joinBtn.textContent = utils.t('game.joining');

    if (validationMsg) {
        validationMsg.classList.add('hidden');
    }

    connectWebSocket(result.name);
    startJoinTimeout();
}

// #1663: guard the initial guest join. connectWebSocket() opens a WS but the
// join only "succeeds" once the server answers (join_ack / first state frame).
// If the socket stalls, the join button stays a disabled "Joining…" spinner
// forever. Arm a timer on join; clearJoinTimeout() cancels it the moment any
// server message arrives (see handleServerMessage).
function startJoinTimeout() {
    clearJoinTimeout();
    state.joinTimeoutId = setTimeout(handleJoinTimeout, JOIN_TIMEOUT_MS);
}

function clearJoinTimeout() {
    if (state.joinTimeoutId) {
        clearTimeout(state.joinTimeoutId);
        state.joinTimeoutId = null;
    }
}

function handleJoinTimeout() {
    state.joinTimeoutId = null;

    // Tear the stalled socket down so "Try again" starts from a clean slate
    // (and the onclose reconnect ladder doesn't fire behind our back).
    if (state.ws) {
        state.intentionalLeave = true;
        try { state.ws.close(); } catch (e) { /* ignore */ }
        state.ws = null;
    }

    // Surface the retry affordance. #2506: the button reset that used to sit
    // here is now done by showView('join-view') for every route, not just this
    // one — this path was the only one that ever had it.
    showJoinError(utils.t('errors.joinTimeout') || "Couldn't connect. Please try again.");
    showView('join-view');
}

function setupJoinForm() {
    var nameInput = document.getElementById('name-input');
    var joinBtn = document.getElementById('join-btn');
    var validationMsg = document.getElementById('name-validation-msg');
    if (!nameInput || !joinBtn) return;

    nameInput.addEventListener('input', function() {
        clearNameRejected(this);
        var result = validateName(this.value);
        joinBtn.disabled = !result.valid;
        if (validationMsg) {
            validationMsg.textContent = (!result.valid && this.value) ? result.error : '';
            validationMsg.classList.toggle('hidden', result.valid || !this.value);
        }
    });

    joinBtn.addEventListener('click', handleJoinClick);
    nameInput.addEventListener('keypress', function(e) {
        if (e.key === 'Enter' && !joinBtn.disabled) {
            handleJoinClick();
        }
    });
}

// ============================================
// Retry Connection (Story 7-4)
// ============================================

function setupRetryConnection() {
    var retryBtn = document.getElementById('retry-connection-btn');
    if (retryBtn) {
        retryBtn.addEventListener('click', function() {
            if (state.playerName) {
                state.reconnectAttempts = 0;
                showView('loading-view');
                connectWebSocket(state.playerName);
            } else {
                checkGameStatus();
            }
        });
    }

    // #1718: session-takeover rejoin — this tab lost the session to another
    // device/tab, so drop our (now-orphaned) session cookie and re-run the
    // status check to land on a fresh join, rather than racing the takeover.
    var rejoinBtn = document.getElementById('session-rejoin-btn');
    if (rejoinBtn) {
        rejoinBtn.addEventListener('click', function() {
            clearSessionCookie();
            clearStoredPlayerName();
            state.playerName = null;
            state.reconnectAttempts = 0;
            showView('loading-view');
            checkGameStatus();
        });
    }
}

// ============================================
// Initialization
// ============================================

// #2508: resolves once the bootstrap checkGameStatus() below has settled — and
// therefore once its session-cookie branch has had its chance to open a socket.
// Declared here rather than at the bootstrap call because the connection
// decision reads it, and `await null` on an early call is harmless.
var gameStatusReady = null;

/**
 * Decide how — or whether — this page load connects.
 *
 * #2508: a mid-game reload starts two independent connection paths, and
 * nothing used to coordinate them. ``checkGameStatus`` finds the session
 * cookie and opens a socket that sends ``reconnect``; ``initAll`` finds the
 * stored name and calls ``connectWebSocket``. If the second arrived while the
 * first was open but still waiting for ``reconnect_ack``, ``state.playerName``
 * was null, so ``connectWebSocket`` read a live socket under a *different*
 * name, sent ``leave`` — which removes the player on the server — and rejoined
 * from scratch. Mid-game that means a fresh player on the room average: reload
 * in round five holding 300 points, come back at the bottom of the board.
 *
 * The fix gives the connection one owner. This runs after the status check has
 * settled, and stands down entirely if that path already holds a socket.
 *
 * Exported for the #2508 tests.
 */
export async function resolveInitialConnection() {
    // checkGameStatus handles its own transport failures and never rejects,
    // but an unexpected throw must not take the connection decision with it.
    try { await gameStatusReady; } catch (e) { /* already surfaced as not-found */ }

    // The session path owns the socket. Never open a second one behind it.
    if (state.ws && (state.ws.readyState === WebSocket.CONNECTING || state.ws.readyState === WebSocket.OPEN)) {
        return;
    }

    if (checkAdminStatus() && state.playerName) {
        // Cookie set by the handoff above (or already by admin.js join_ack) —
        // prefer connectWithSession so we reconnect as the same player.
        if (getSessionCookie()) {
            adminHandoffReconnect = true;  // #3608
            connectWithSession();
        } else {
            connectWebSocket(state.playerName);
        }
        return;
    }

    var storedName = getStoredPlayerName();
    if (storedName && state.gameId) {
        // #2887: the session cookie is the authoritative identity, so a live
        // one wins over the name. checkGameStatus normally takes this path
        // itself, but it stands down for a host who joined as a player
        // (beatify_admin_name is still set on reload). A name-only join is
        // then refused for the host session (#2501), leaving the host on
        // "Connecting…" with a paused game nobody can resume.
        if (getSessionCookie()) {
            debug('[Beatify] Auto-reconnecting by session as:', storedName);
            connectWithSession();
            return;
        }
        // No cookie left: a host rejoining by name has to prove the HA login,
        // exactly like the admin handoff above (connectWebSocket sends
        // is_admin + ha_token when state.isAdmin is set).
        if (isStoredHostName(storedName)) {
            state.isAdmin = true;
        }
        debug('[Beatify] Auto-reconnecting as:', storedName);
        connectWebSocket(storedName);
        return;
    }

    if (storedName) {
        var nameInput = document.getElementById('name-input');
        var joinBtn = document.getElementById('join-btn');
        if (nameInput) {
            nameInput.value = storedName;
            if (joinBtn) {
                var result = validateName(storedName);
                joinBtn.disabled = !result.valid;
            }
        }
    }
}

async function initAll() {
    // #998: consume any pending HA login redirect (?code=). Normal players
    // never authenticate — requireAuth:false means this only exchanges a
    // code if the host claimed the admin role and came back from HA login.
    try { await BeatifyAuth.init({ requireAuth: false }); } catch (e) { /* non-fatal */ }

    var deviceTier = AnimationUtils.getDeviceTier();
    document.body.classList.add('device-tier-' + deviceTier);

    var i18nAvailable = await utils.waitForI18n();
    if (!i18nAvailable) {
        console.error('[Player] BeatifyI18n module failed to load - UI will use fallback text');
    } else {
        // #2585: the guest's own language outranks the language the last game
        // on this device ran in. getStoredLanguage() is a cache of the *host's*
        // pick; it only decides the first paint when this phone has no
        // supported language of its own, and the state frame overwrites it a
        // moment later anyway.
        var storedLang = guestLanguage() || getStoredLanguage();
        await BeatifyI18n.init(storedLang);
        BeatifyI18n.initPageTranslations();
    }

    var playerDashboardUrl = document.getElementById('player-dashboard-url');
    if (playerDashboardUrl) {
        playerDashboardUrl.href = window.location.origin + '/beatify/dashboard';
    }

    setupJoinForm();
    setupGuestLanguage();
    setupTour();
    setupQRModal();
    setupInviteModal();
    setupAdminControls();
    setupRevealSheets();
    setupRevealReportBtn();
    setupTitleArtistVoting();
    setupRevealControls();
    setupAdminControlBar();
    setupRetryConnection();
    setupLobbyCollapsible();
    setupReactionBar();

    // Admin-handoff: if admin.js redirected us via handleSwitchToPlayerView,
    // the URL carries ?session=<id> (and sessionStorage has the fallback).
    // Prefer reconnect-by-session so the server's player-registry treats us
    // as the same player instead of a fresh join that races ERR_NAME_TAKEN.
    var urlParams = new URLSearchParams(window.location.search);
    var urlSession = urlParams.get('session');
    var stashedSession = null;
    try { stashedSession = sessionStorage.getItem('beatify_session'); } catch (e) { /* private mode */ }
    var handoffSession = urlSession || stashedSession;
    if (handoffSession) {
        setSessionCookie(handoffSession);
        try { sessionStorage.removeItem('beatify_session'); } catch (e) { /* ignore */ }
    }

    await resolveInitialConnection();
}

// Initialize and check game status.
// #2508: keep the promise. initAll's auto-reconnect waits for it, so the two
// connection paths this page starts on load can no longer overtake each other.
gameStatusReady = checkGameStatus();

// Wire refresh/retry buttons
document.getElementById('refresh-btn')?.addEventListener('click', function() {
    showView('loading-view');
    checkGameStatus();
});

// #3390: the three "could not join" screens all ask the server again.
['offline-retry-btn', 'ha-error-retry-btn'].forEach(function(id) {
    document.getElementById(id)?.addEventListener('click', recheckGameStatus);
});
// #3794: after a stop the game has a new id, so this one asks for the open game.
document.getElementById('game-stopped-rejoin-btn')?.addEventListener('click', rejoinOpenGame);
// #3795: same road back in; the session is already cleared by handlePlayerRemoved.
document.getElementById('removed-rejoin-btn')?.addEventListener('click', rejoinOpenGame);
// Back from the settings app, or the Wi-Fi came back: try again by itself.
if (typeof window.addEventListener === 'function') {
    window.addEventListener('online', recheckIfUnreachable);
}

document.getElementById('retry-btn')?.addEventListener('click', function() {
    showView('loading-view');
    checkGameStatus();
});

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initAll);
} else {
    initAll();
}

// ============================================
// Service Worker Registration (Story 18.5)
// ============================================

if ('serviceWorker' in navigator) {
    window.addEventListener('load', function() {
        navigator.serviceWorker.register('/beatify/sw.js', {
            scope: '/beatify/'
        }).then(function(registration) {
            debug('[Beatify] SW registered:', registration.scope);
        }).catch(function(error) {
            console.warn('[Beatify] SW registration failed:', error);
        });
    });
}

// ============================================
// iOS Safari Reconnect on App Foreground
// ============================================
// iOS aggressively closes WebSocket connections when the app is backgrounded.
// When the user returns from another app (e.g. WhatsApp, Safari), we immediately
// reconnect if the socket is dead — without waiting for the onclose backoff timer.
// #1701: minimum gap between two foreground-triggered reconnects. A phone that
// toggles foreground rapidly (or a shared IP behind a proxy/CGNAT) must not open
// a fresh socket on every single foreground — that bursts past the server's
// per-IP WS rate limit (10/60s → 429) and locks the player out while the server
// is healthy.
var FOREGROUND_RECONNECT_MIN_INTERVAL_MS = 3000;

document.addEventListener('visibilitychange', function() {
    if (document.visibilityState === 'visible') {
        // #3390: a guest who switched Wi-Fi in the settings app is back.
        recheckIfUnreachable();
        // #646: Re-acquire wake lock when tab becomes visible during any active session
        if (state.playerName) {
            requestWakeLock();
        }
        var ws = state.ws;
        if (!ws || ws.readyState === WebSocket.CLOSING || ws.readyState === WebSocket.CLOSED) {
            if (state.playerName) {
                // #1701: throttle rapid foreground reconnects.
                var sinceLast = Date.now() - (state.lastConnectStartedAt || 0);
                if (sinceLast < FOREGROUND_RECONNECT_MIN_INTERVAL_MS) {
                    debug('[Beatify] Foreground reconnect throttled ('
                        + sinceLast + 'ms since last attempt).');
                    return;
                }
                // #1701: do NOT reset the attempt counter on every foreground —
                // that restarted the ladder mid-outage and let a backgrounding
                // phone exhaust the server's per-IP budget by itself. onopen
                // already resets it on a real reconnect; here we only grant a
                // fresh ladder once we've fully exhausted the previous one (the
                // user explicitly returned, so give them one more clean run).
                if (state.reconnectAttempts >= MAX_RECONNECT_ATTEMPTS) {
                    state.reconnectAttempts = 0;
                }
                debug('[Beatify] Page visible, WebSocket dead — reconnecting.');
                connectWithSession();
            }
        }
    }
});
