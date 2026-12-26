/**
 * #4112 — the admin page notices a silently dead connection.
 *
 * A Wi-Fi drop without a TCP reset leaves the socket half open: no onclose, so
 * Next, Pause and End went nowhere. The admin socket now uses the same
 * heartbeat as phone and TV (createSocketHeartbeat, run for real from
 * utils.js): a ping every 15 s, 40 s without any frame means dead.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';

global.window = global.window || {};
await import('../utils.js');
const utils = global.window.BeatifyUtils;

let sockets = [];

class FakeWebSocket {
    constructor() {
        this.readyState = 0;
        this.sent = [];
        this.onopen = this.onmessage = this.onclose = this.onerror = null;
        sockets.push(this);
    }
    send(data) { this.sent.push(JSON.parse(data)); }
    // Half-open: close() never reaches the server, so onclose does not fire
    // on its own.
    close() { this.readyState = 2; }
    open() { this.readyState = 1; this.onopen?.(); }
    receive(msg) { this.onmessage?.({ data: JSON.stringify(msg) }); }
    fireClose() { this.readyState = 3; this.onclose?.(); }
}
FakeWebSocket.CONNECTING = 0;
FakeWebSocket.OPEN = 1;

const pings = (sock) => sock.sent.filter((m) => m.type === 'ping').length;

async function connect(overrides = {}) {
    vi.resetModules();
    const api = await import('../admin/api.js?ts=' + Math.random());
    const deps = {
        getCurrentGame: () => ({ game_id: 'g1' }),
        getCurrentView: () => 'lobby',
        startLobbyPolling: vi.fn(),
        onSocketClosed: vi.fn(),
        ...overrides,
    };
    api.initAdminApi(deps);
    await api.connectAdminWebSocket();
    sockets[0].open();
    return { api, deps };
}

beforeEach(() => {
    vi.useFakeTimers();
    sockets = [];
    globalThis.WebSocket = FakeWebSocket;
    globalThis.window = {
        location: { protocol: 'https:', host: 'ha.local' },
        BeatifyUtils: utils,
    };
    globalThis.BeatifyAuth = {
        getAccessToken: vi.fn(async () => 'tok'),
        isCompanionBypassMode: vi.fn(() => false),
        handleServerRejection: vi.fn(async () => 'tok2'),
    };
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    vi.spyOn(console, 'error').mockImplementation(() => {});
});

afterEach(() => {
    vi.clearAllTimers();
    vi.useRealTimers();
    vi.restoreAllMocks();
});

describe('#4112 admin socket heartbeat', () => {
    it('keeps a socket that answers its pings', async () => {
        const { api } = await connect();
        for (let i = 0; i < 8; i++) {
            await vi.advanceTimersByTimeAsync(15000);
            sockets[0].receive({ type: 'pong' });
        }
        expect(pings(sockets[0])).toBe(8);
        expect(sockets).toHaveLength(1);
        expect(api.isAdminWsOpen()).toBe(true);
    });

    it('drops a silent socket and reconnects once', async () => {
        const { api, deps } = await connect();
        const dead = sockets[0];
        const lateClose = dead.onclose;

        await vi.advanceTimersByTimeAsync(45000);
        expect(dead.readyState).not.toBe(FakeWebSocket.OPEN);
        expect(deps.onSocketClosed).toHaveBeenCalledTimes(1);
        expect(deps.startLobbyPolling).toHaveBeenCalledTimes(1);

        await vi.advanceTimersByTimeAsync(1000);  // first backoff step
        expect(sockets).toHaveLength(2);
        sockets[1].open();
        expect(sockets[1].sent[0]).toEqual({ type: 'admin_connect', ha_token: 'tok' });

        // The dead socket reports its close minutes later: nothing happens,
        // even for a handler the browser had already queued.
        expect(dead.onclose).toBe(null);
        lateClose();
        await vi.advanceTimersByTimeAsync(30000);
        expect(sockets).toHaveLength(2);
        expect(api.getAdminWs()).toBe(sockets[1]);
        expect(deps.onSocketClosed).toHaveBeenCalledTimes(1);
    });

    it('a normal close stops the pings and reconnects once', async () => {
        await connect();
        sockets[0].fireClose();
        await vi.advanceTimersByTimeAsync(1000);
        expect(sockets).toHaveLength(2);
        await vi.advanceTimersByTimeAsync(120000);  // still CONNECTING
        expect(sockets).toHaveLength(2);
        expect(pings(sockets[0])).toBe(0);
    });

    it('closeAdminWs() ends the watch without reconnecting', async () => {
        const { api } = await connect();
        api.closeAdminWs();
        await vi.advanceTimersByTimeAsync(120000);
        expect(sockets).toHaveLength(1);
        expect(vi.getTimerCount()).toBe(0);
    });

    it('auth recovery opens one socket and no heartbeat drop follows', async () => {
        const { api } = await connect();
        sockets[0].receive({ type: 'error', code: 'UNAUTHORIZED' });
        await vi.advanceTimersByTimeAsync(0);
        expect(sockets).toHaveLength(2);
        await vi.advanceTimersByTimeAsync(120000);
        expect(sockets).toHaveLength(2);
        expect(api.getAdminWs()).toBe(sockets[1]);
    });
});
