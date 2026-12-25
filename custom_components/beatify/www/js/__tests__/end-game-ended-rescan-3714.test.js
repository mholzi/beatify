/**
 * #3903 - the podium guest follows the new game (poll with rejoin, same name).
 * #3714 - guests on the podium must not keep "stay put - no rescanning" once
 * the host started a new game (game_ended). The socket is closed and the new
 * game has a new id, so the end view keeps the podium but swaps the waiting
 * text for the rescan message and hides the host controls.
 */
import { describe, it, expect, beforeEach, vi } from 'vitest';

// ---- browser-global stubs (must exist before player-core is imported) -------
const constructed = [];
function FakeWebSocket(url) {
    this.url = url;
    this.readyState = 0;
    this.send = vi.fn();
    this.close = vi.fn();
    constructed.push(this);
}
FakeWebSocket.CONNECTING = 0;
FakeWebSocket.OPEN = 1;
FakeWebSocket.CLOSING = 2;
FakeWebSocket.CLOSED = 3;
global.WebSocket = FakeWebSocket;

global.window = {
    BeatifyUtils: { debug: () => {}, t: (k) => k },
    addEventListener: () => {},
    location: { protocol: 'http:', host: 'ha.local', origin: 'http://ha.local', search: '' },
};
Object.defineProperty(global, 'navigator', { value: {}, configurable: true, writable: true });
global.sessionStorage = {
    _d: {},
    getItem(k) { return Object.prototype.hasOwnProperty.call(this._d, k) ? this._d[k] : null; },
    setItem(k, v) { this._d[k] = String(v); },
    removeItem(k) { delete this._d[k]; },
};
global.localStorage = {
    _d: {},
    getItem(k) { return Object.prototype.hasOwnProperty.call(this._d, k) ? this._d[k] : null; },
    setItem(k, v) { this._d[k] = String(v); },
    removeItem(k) { delete this._d[k]; },
};
const elements = {};
global.document = {
    readyState: 'loading',       // defer initAll() → never runs under test
    visibilityState: 'visible',
    cookie: '',
    getElementById: (id) => elements[id] || null,
    addEventListener: () => {},
    removeEventListener: () => {},
};
const ensureAuthenticated = vi.fn().mockResolvedValue('ha-token-xyz');
global.BeatifyAuth = { init: async () => {}, ensureAuthenticated };
global.fetch = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ exists: true, can_join: true }) });

// ---- sibling-module mocks (same shape as player-check-game-status.test.js) --
function mockNamespace(names, overrides) {
    const ns = {};
    for (const n of names) ns[n] = () => {};
    return { ...ns, ...(overrides || {}) };
}
const showView = vi.fn();
const showIntroSplashModal = vi.fn();
const hideIntroSplashModal = vi.fn();
const state = {};

vi.mock('../player-utils.js', () => mockNamespace(
    ['showConfirmModal', 'AnimationQueue', 'AnimationUtils', 'cleanupVirtualPlayerList', 'setEnergyLevel',
     'triggerConfetti', 'stopConfetti', 'setupLobbyCollapsible',
     'requestWakeLock', 'releaseWakeLock'],
    { state, showView, AnimationQueue: { clear: () => {} } },
));
vi.mock('../player-lobby.js', () => mockNamespace(
    ['renderPlayerList', 'renderDifficultyBadge', 'renderLobbyBriefLine', 'renderQRCode', 'setupQRModal',
     'setupInviteModal', 'closeInviteModal', 'updateAdminControls', 'setupAdminControls',
     'showWelcomeBackToast', 'showEarlyRevealToast']));
vi.mock('../player-game.js', () => mockNamespace(
    ['startCountdown', 'stopCountdown', 'updateGameView', 'handleMetadataUpdate',
     'updateLeaderboard', 'setupLeaderboardToggle', 'resetLeaderboardSummary',
     'initYearSelector', 'handleSubmitAck', 'handleSubmitError', 'resetSubmissionState', 'softenConnectionLostError', 'clearConnectionLostError', 'cancelPendingPowerup',
     'handleArtistGuessAck', 'handleMovieGuessAck', 'handleTitleArtistGuessAck',
     'handleStealAck', 'handleStealTargets', 'showAdminControlBar', 'hideAdminControlBar',
     'showReactionBar', 'hideReactionBar', 'setupReactionBar', 'showFloatingReaction',
     'updateControlBarState', 'handleSongStopped', 'handleVolumeChanged', 'handleNextRound',
     'resetNextRoundPending', 'setupAdminControlBar', 'setupRevealControls',
     'resetSongStoppedState'],
    { showIntroSplashModal, hideIntroSplashModal }));
vi.mock('../player-reveal.js', () => mockNamespace(
    ['updateRevealView', 'setupRevealSheets', 'setupRevealReportBtn', 'setupTitleArtistVoting',
     'stopRevealCountdown']));
const renderEndPlayerMessage = vi.fn();
vi.mock('../player-end.js', () => mockNamespace(['updateEndView', 'updatePausedView', 'handleNewGame'], { renderEndPlayerMessage }));
vi.mock('../player-tour.js', () => mockNamespace(
    ['shouldShowTour', 'startTour', 'replayTour', 'forceExit', 'setupTour', 'isActive',
     'updateReadyCount']));
vi.mock('../notify.js', () => mockNamespace(['showToast']));

const { resolveInitialConnection } = await import('../player-core.js');

const GAME_ID = 'abcd1234';

function makeEl(hidden) {
    const classes = new Set(hidden ? ['hidden'] : []);
    return { classList: { add: (c) => classes.add(c), remove: (c) => classes.delete(c), contains: (c) => classes.has(c) } };
}

async function connect() {
    state.ws = null;
    await resolveInitialConnection();
    const ws = constructed[0];
    ws.readyState = FakeWebSocket.OPEN;
    return (frame) => ws.onmessage({ data: JSON.stringify(frame) });
}

beforeEach(() => {
    constructed.length = 0;
    showView.mockClear();
    renderEndPlayerMessage.mockClear();
    for (const k of Object.keys(state)) delete state[k];
    for (const k of Object.keys(elements)) delete elements[k];
    state.gameId = GAME_ID;
    global.document.cookie = 'beatify_session=sess-1';
    global.sessionStorage._d = {};
    global.localStorage._d = {};
    global.localStorage.setItem('beatify_player_name', 'Alice');
    global.localStorage.setItem('beatify_game_id', GAME_ID);
});

describe('#3714 game_ended while the podium is showing', () => {
    it('replaces the stay-put text with the rescan message and hides host controls', async () => {
        elements['end-view'] = makeEl(false);
        elements['end-player-message'] = makeEl(true);
        elements['end-admin-controls'] = makeEl(false);
        const send = await connect();

        send({ type: 'game_ended' });

        expect(renderEndPlayerMessage).toHaveBeenCalledWith(elements['end-player-message']);
        expect(elements['end-player-message'].classList.contains('hidden')).toBe(false);
        expect(elements['end-admin-controls'].classList.contains('hidden')).toBe(true);
        expect(elements['end-view'].classList.contains('hidden')).toBe(false);
        // The podium stays: no view switch.
        expect(showView).not.toHaveBeenCalledWith('end-view');
    });

    it('from any other view it still shows the end view with the rescan message', async () => {
        elements['end-view'] = makeEl(true);
        elements['end-player-message'] = makeEl(true);
        const send = await connect();

        send({ type: 'game_ended' });

        expect(renderEndPlayerMessage).toHaveBeenCalledWith(elements['end-player-message']);
        expect(showView).toHaveBeenCalledWith('end-view');
    });

    it('#3903: follows the host into the new lobby under the same name', async () => {
        vi.useFakeTimers();
        try {
            elements['end-view'] = makeEl(false);
            elements['end-player-message'] = makeEl(true);
            elements['end-admin-controls'] = makeEl(false);
            const send = await connect();
            state.playerName = 'Alice';
            send({ type: 'game_ended' });
            const before = constructed.length;

            // Host still picking: no game open yet.
            global.fetch = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ exists: false }) });
            await vi.advanceTimersByTimeAsync(4100);
            expect(constructed.length).toBe(before);

            // New game open in LOBBY with a new id.
            global.fetch = vi.fn().mockResolvedValue({
                ok: true, status: 200,
                json: async () => ({ exists: true, phase: 'LOBBY', can_join: true, game_id: 'newgame9' }),
            });
            await vi.advanceTimersByTimeAsync(4100);
            expect(global.fetch.mock.calls[0][0]).toContain('rejoin=1');
            expect(constructed.length).toBe(before + 1);
            expect(state.gameId).toBe('newgame9');
            const ws = constructed[constructed.length - 1];
            ws.readyState = FakeWebSocket.OPEN;
            await ws.onopen();
            expect(JSON.parse(ws.send.mock.calls[0][0])).toEqual({ type: 'join', name: 'Alice' });
        } finally {
            vi.useRealTimers();
        }
    });
});
