/**
 * #3795: a guest the host removed from the lobby hears about it. The server
 * sends an `error` frame with code PLAYER_REMOVED; the phone drops its
 * session, stops reconnecting and shows the removed view.
 */
import { describe, it, expect, beforeEach, vi } from 'vitest';

global.WebSocket = { OPEN: 1, CONNECTING: 0, CLOSING: 2, CLOSED: 3 };
global.window = {
    BeatifyUtils: { debug: () => {}, t: (k) => k },
    addEventListener: () => {},
};
Object.defineProperty(global, 'navigator', { value: {}, configurable: true, writable: true });
global.sessionStorage = {
    _d: {},
    getItem(k) { return Object.prototype.hasOwnProperty.call(this._d, k) ? this._d[k] : null; },
    setItem(k, v) { this._d[k] = String(v); },
    removeItem(k) { delete this._d[k]; },
};
global.localStorage = { ...global.sessionStorage, _d: {} };
global.document = {
    readyState: 'loading', visibilityState: 'visible', cookie: '',
    getElementById: () => null, addEventListener: () => {}, removeEventListener: () => {},
};

function mockNamespace(names, overrides) {
    const ns = {};
    for (const n of names) ns[n] = () => {};
    return { ...ns, ...(overrides || {}) };
}
const showView = vi.fn();
const state = {};
vi.mock('../player-utils.js', () => mockNamespace(
    ['showConfirmModal', 'AnimationQueue', 'AnimationUtils', 'cleanupLeaderboardObserver',
     'setupLeaderboardResizeHandler', 'cleanupVirtualPlayerList', 'setEnergyLevel',
     'triggerConfetti', 'stopConfetti', 'setupLobbyCollapsible', 'requestWakeLock', 'releaseWakeLock'],
    { state, showView, isJoinRejection: () => false },
));
vi.mock('../player-lobby.js', () => mockNamespace(
    ['renderPlayerList', 'renderDifficultyBadge', 'renderLobbyBriefLine', 'renderQRCode', 'setupQRModal',
     'setupInviteModal', 'closeInviteModal', 'updateAdminControls', 'setupAdminControls',
     'showWelcomeBackToast', 'showEarlyRevealToast', 'handleStartFailure']));
vi.mock('../player-game.js', () => mockNamespace(
    ['startCountdown', 'stopCountdown', 'updateGameView', 'handleMetadataUpdate',
     'updateLeaderboard', 'setupLeaderboardToggle', 'resetLeaderboardSummary',
     'initYearSelector', 'handleSubmitAck', 'handleSubmitError', 'resetSubmissionState',
     'handleArtistGuessAck', 'handleMovieGuessAck', 'handleTitleArtistGuessAck',
     'handleStealAck', 'handleStealTargets', 'showAdminControlBar', 'hideAdminControlBar',
     'showReactionBar', 'hideReactionBar', 'setupReactionBar', 'showFloatingReaction',
     'updateControlBarState', 'handleSongStopped', 'handleVolumeChanged', 'handleNextRound',
     'resetNextRoundPending', 'setupAdminControlBar', 'setupRevealControls',
     'resetSongStoppedState', 'showIntroSplashModal', 'hideIntroSplashModal']));
vi.mock('../player-reveal.js', () => mockNamespace(
    ['updateRevealView', 'setupRevealSheets', 'setupRevealReportBtn', 'setupTitleArtistVoting',
     'stopRevealCountdown', 'startRevealStaging']));
vi.mock('../player-end.js', () => mockNamespace(
    ['updateEndView', 'updatePausedView', 'handleNewGame', 'renderEndPlayerMessage']));
vi.mock('../player-tour.js', () => mockNamespace(
    ['shouldShowTour', 'startTour', 'replayTour', 'forceExit', 'setupTour', 'isActive', 'updateReadyCount']));
vi.mock('../notify.js', () => mockNamespace(['showToast']));

const { handlePlayerRemoved } = await import('../player-core.js');

beforeEach(() => {
    showView.mockReset();
    state.playerName = 'Kirsten';
    state.ws = { close: vi.fn() };
    state.intentionalLeave = false;
});

describe('#3795 removed guest', () => {
    it('shows the removed view, forgets the name and closes the socket without reconnecting', () => {
        const ws = state.ws;
        handlePlayerRemoved();
        expect(showView).toHaveBeenLastCalledWith('removed-view');
        expect(state.playerName).toBeNull();
        expect(state.intentionalLeave).toBe(true);
        expect(ws.close).toHaveBeenCalled();
        expect(state.ws).toBeNull();
    });

    it('is wired to the PLAYER_REMOVED error code', async () => {
        const fs = await import('node:fs');
        const src = fs.readFileSync(new URL('../player-core.js', import.meta.url), 'utf8');
        expect(src).toMatch(/data\.code === 'PLAYER_REMOVED'[\s\S]{0,80}handlePlayerRemoved\(\)/);
    });
});
