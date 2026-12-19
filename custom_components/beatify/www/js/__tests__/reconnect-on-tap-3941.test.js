/**
 * #3941 - a host tap on a closed socket. Start Game and the volume buttons used
 * to return silently while the WebSocket was not open, so the tap looked
 * broken. Now the tap brings the existing reconnect overlay up at once (no
 * one-second wait), is dropped, and starts a reconnect when none is under way.
 * A dropout without a tap keeps the #3367 wait.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';

globalThis.window = globalThis;
globalThis.WebSocket = { CONNECTING: 0, OPEN: 1, CLOSING: 2, CLOSED: 3 };
globalThis.window.location = { search: '' };
globalThis.window.matchMedia = () => ({ matches: false, addEventListener() {}, addListener() {} });

await import('../utils.js');
const U = globalThis.window.BeatifyUtils;
if (!U.t) U.t = (k) => k;

function makeBtn() {
    const handlers = {};
    return {
        disabled: false,
        textContent: 'Start',
        addEventListener: (type, fn) => { handlers[type] = fn; },
        click: () => handlers.click(),
    };
}

let els = {};
globalThis.document = { getElementById: (id) => els[id] || null };

const { state } = await import('../player-utils.js');
const { setupAdminControls } = await import('../player-lobby.js');

function makeDeps(ws, pending = false) {
    return {
        getWs: () => ws,
        showNow: vi.fn(),
        reconnectPending: vi.fn(() => pending),
        reconnect: vi.fn(),
    };
}

describe('#3941 sendOrReconnect', () => {
    const msg = { type: 'admin', action: 'start_game' };

    it('an open socket sends as before and shows nothing', () => {
        const ws = { readyState: 1, send: vi.fn() };
        const deps = makeDeps(ws);
        expect(U.sendOrReconnect(msg, deps)).toBe(true);
        expect(ws.send).toHaveBeenCalledWith(JSON.stringify(msg));
        expect(deps.showNow).not.toHaveBeenCalled();
        expect(deps.reconnect).not.toHaveBeenCalled();
    });

    it('a closed socket shows the overlay at once and drops the tap', () => {
        const ws = { readyState: 3, send: vi.fn() };
        const deps = makeDeps(ws, true);
        expect(U.sendOrReconnect(msg, deps)).toBe(false);
        expect(ws.send).not.toHaveBeenCalled();
        expect(deps.showNow).toHaveBeenCalledTimes(1);
        // A retry is already scheduled: no second one.
        expect(deps.reconnect).not.toHaveBeenCalled();
    });

    it('no reconnect pending: the tap starts one', () => {
        const ws = { readyState: 3, send: vi.fn() };
        const deps = makeDeps(ws, false);
        U.sendOrReconnect(msg, deps);
        expect(deps.reconnect).toHaveBeenCalledTimes(1);
    });

    it('a socket that never opened counts as closed', () => {
        const deps = makeDeps(null, false);
        expect(U.sendOrReconnect(msg, deps)).toBe(false);
        expect(deps.showNow).toHaveBeenCalledTimes(1);
        expect(deps.reconnect).toHaveBeenCalledTimes(1);
    });
});

describe('#3941 reconnect overlay: now()', () => {
    let shown, hidden, unsignals;
    const overlay = () => U.createReconnectOverlay({
        delay: 1000,
        show: () => { shown += 1; },
        hide: () => { hidden += 1; },
        signal: () => 440,
        unsignal: () => { unsignals += 1; },
    });

    beforeEach(() => { shown = 0; hidden = 0; unsignals = 0; vi.useFakeTimers(); });
    afterEach(() => vi.useRealTimers());

    it('a tap during the wait shows the overlay without waiting, once', () => {
        const o = overlay();
        o.lost();
        vi.advanceTimersByTime(200);
        o.now();
        expect(shown).toBe(1);
        vi.advanceTimersByTime(5000);
        expect(shown).toBe(1);
        expect(o.state()).toBe('visible');
    });

    it('a tap with nothing pending shows it at once; repeat taps do nothing', () => {
        const o = overlay();
        o.now();
        o.now();
        expect(shown).toBe(1);
    });

    it('without a tap the dropout still waits one second (#3367)', () => {
        const o = overlay();
        o.lost();
        vi.advanceTimersByTime(999);
        expect(shown).toBe(0);
        vi.advanceTimersByTime(1);
        expect(shown).toBe(1);
    });

    it('back after a tap turns green and fades as before', () => {
        const o = overlay();
        o.now();
        o.back();
        expect(o.state()).toBe('signal');
        vi.advanceTimersByTime(440);
        expect(hidden).toBe(1);
    });

    it('a tap during the green signal keeps the overlay up', () => {
        const o = overlay();
        o.now();
        o.back();
        o.now();
        expect(unsignals).toBe(1);
        vi.advanceTimersByTime(5000);
        expect(hidden).toBe(0);
        expect(o.state()).toBe('visible');
    });
});

describe('#3941 Start Game', () => {
    let btn;
    beforeEach(() => {
        btn = makeBtn();
        els = { 'start-game-btn': btn };
    });
    afterEach(() => { state.sendOrReconnect = null; });

    it('a dropped tap leaves the button as it was', () => {
        state.sendOrReconnect = vi.fn(() => false);
        setupAdminControls();
        btn.click();
        expect(state.sendOrReconnect).toHaveBeenCalledWith({ type: 'admin', action: 'start_game' });
        expect(btn.disabled).toBe(false);
        expect(btn.textContent).toBe('Start');
    });

    it('a sent tap shows "Starting…" as before', () => {
        state.sendOrReconnect = vi.fn(() => true);
        setupAdminControls();
        btn.click();
        expect(btn.disabled).toBe(true);
        expect(btn.textContent).not.toBe('Start');
    });
});
