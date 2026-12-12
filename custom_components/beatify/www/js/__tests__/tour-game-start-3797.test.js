/**
 * #3797: the tour must end when the game starts (game_starting, REVEAL, PAUSED,
 * END), or its auto-advance flips the phone back to "waiting for host".
 */
import { describe, it, expect, vi } from 'vitest';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const here = dirname(fileURLToPath(import.meta.url));
const core = readFileSync(join(here, '..', 'player-core.js'), 'utf8');

function branch(startMarker, endMarker) {
    const a = core.indexOf(startMarker);
    expect(a).toBeGreaterThan(-1);
    const b = core.indexOf(endMarker, a + startMarker.length);
    return core.slice(a, b);
}

describe('player-core ends the tour on game phases (#3797)', () => {
    it('game_starting exits the tour before showing the starting view', () => {
        const b = branch("data.type === 'game_starting'", "data.type === 'song_starting'");
        expect(b).toContain('exitTour()');
        expect(b.indexOf('exitTour()')).toBeLessThan(b.indexOf("showView('starting-view')"));
    });
    it.each([
        ["data.phase === 'REVEAL') {\n            if", "data.phase === 'PAUSED') {"],
        ["data.phase === 'PAUSED') {\n            if", "data.phase === 'END') {\n            if"],
        ["data.phase === 'END') {\n            if", "showView('end-view')"],
    ])('phase branch %#: starts with exitTour guard', (start, end) => {
        const b = branch(start, end);
        expect(b.slice(0, 120)).toContain('exitTour()');
    });
});

describe('forceExit clears the ready-hold timer (#3797)', () => {
    it('does not swap ready-view for lobby after a force exit', async () => {
        vi.useFakeTimers();
        const handlers = {};
        const el = (id) => ({
            id,
            classList: { contains: () => false, add() {}, remove() {}, toggle() {} },
            addEventListener: (ev, fn) => { handlers[id + ':' + ev] = fn; },
            querySelector: () => null,
        });
        const els = {};
        global.window = { BeatifyUtils: { t: (k) => k }, matchMedia: () => ({ matches: true }) };
        global.document = {
            getElementById: (id) => (els[id] = els[id] || el(id)),
            querySelector: () => null,
            querySelectorAll: () => [],
            addEventListener: () => {},
        };
        global.localStorage = { getItem: () => null, setItem: () => {} };
        global.WebSocket = class { static OPEN = 1; };
        vi.resetModules();
        const showView = vi.fn();
        vi.doMock('../player-utils.js', () => ({ state: { ws: null, playerName: 'A' }, showView }));
        const tour = await import('../player-tour.js');
        tour.setupTour();
        tour.startTour();
        handlers['tour-skip-btn:click']();          // finishTour -> ready-view + hold timer
        expect(showView).toHaveBeenCalledWith('ready-view');
        expect(tour.isActive()).toBe(false);
        tour.forceExit();                           // the game started during the hold
        vi.advanceTimersByTime(10000);
        expect(showView).not.toHaveBeenCalledWith('lobby-view');
        vi.useRealTimers();
    });
});

describe('forceExit marks the tour as seen (#3815)', () => {
    async function load(replayMode) {
        const handlers = {};
        const store = {};
        const el = (id) => ({
            id,
            classList: { contains: () => false, add() {}, remove() {}, toggle() {} },
            addEventListener: (ev, fn) => { handlers[id + ':' + ev] = fn; },
            querySelector: () => null,
        });
        const els = {};
        global.window = { BeatifyUtils: { t: (k) => k }, matchMedia: () => ({ matches: true }) };
        global.document = {
            getElementById: (id) => (els[id] = els[id] || el(id)),
            querySelector: () => null,
            querySelectorAll: () => [],
            addEventListener: () => {},
        };
        global.localStorage = { getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = v; } };
        global.WebSocket = class { static OPEN = 1; };
        vi.resetModules();
        const send = vi.fn();
        vi.doMock('../player-utils.js', () => ({
            state: { ws: { readyState: 1, send }, playerName: 'A' },
            showView: vi.fn(),
        }));
        const tour = await import('../player-tour.js');
        tour.setupTour();
        replayMode ? tour.replayTour() : tour.startTour();
        return { tour, send, store };
    }

    it('sends player_onboarded and sets the local flag when the game cuts the tour short', async () => {
        const { tour, send, store } = await load(false);
        tour.forceExit();
        expect(send).toHaveBeenCalledWith(JSON.stringify({ type: 'player_onboarded' }));
        expect(Object.values(store)).toContain('1');
    });
    it('does not write anything for a replayed tour', async () => {
        const { tour, send, store } = await load(true);
        tour.forceExit();
        expect(send).not.toHaveBeenCalled();
        expect(Object.keys(store)).toHaveLength(0);
    });
});

describe('LOBBY frame behind game_starting keeps the starting view (#3825)', () => {
    it('game_starting stamps the start time before showing the starting view', () => {
        const b = branch("data.type === 'game_starting'", "data.type === 'song_starting'");
        expect(b).toContain('state.gameStartingAt = Date.now()');
        expect(b.indexOf('gameStartingAt')).toBeLessThan(b.indexOf("showView('starting-view')"));
    });
    it('the LOBBY branch skips lobby-view while the starting view is up', () => {
        const b = branch("data.phase === 'LOBBY') {\n            stopCountdown", "renderPlayerList(players);\n            if (data.difficulty) {\n                renderDifficultyBadge(data.difficulty, data.title_artist_mode);\n            }\n            renderLobbyBriefLine(data);  // #2647\n            updateAdminControls");
        expect(b).toContain("getElementById('starting-view')");
        expect(b).toContain('gameStartingAt');
        expect(b).toMatch(/!readyVisible && !isTourActive\(\) && !startingUp/);
    });
});
