/**
 * #3937 - the holder of an unspent streak shield sees it as a chip next to
 * their own streak in the reveal standings. Other rows never show it.
 */
import { describe, it, expect, beforeEach, vi } from 'vitest';

global.WebSocket = { OPEN: 1, CONNECTING: 0, CLOSED: 3 };
global.IntersectionObserver = class { observe() {} disconnect() {} };
global.requestAnimationFrame = () => 1;
global.cancelAnimationFrame = () => {};
global.window = global.window || {};
global.window.matchMedia = () => ({ matches: false, addEventListener: () => {} });
global.window.location = { search: '', pathname: '/', host: 'x', protocol: 'http:' };
global.window.addEventListener = () => {};
await import('../utils.js');

function makeEl(id) {
    return {
        id, textContent: '', innerHTML: '', style: {}, attrs: {},
        classList: { add() {}, remove() {}, contains: () => false, toggle() {} },
        animate: () => ({ cancel() {} }),
        setAttribute(k, v) { this.attrs[k] = v; },
        removeAttribute(k) { delete this.attrs[k]; },
        getAttribute(k) { return this.attrs[k]; },
        querySelector: () => null,
        querySelectorAll: () => [],
        addEventListener() {},
    };
}
let els = {};
global.document = {
    getElementById: (id) => els[id] || null,
    createElement: () => makeEl(),
    querySelector: () => null,
    querySelectorAll: () => [],
};

vi.mock('../player-utils.js', async (orig) => {
    const real = await orig();
    return Object.assign({}, real, {
        state: { ws: { readyState: 1, send: vi.fn() }, playerName: 'Lena' },
        prefersReducedMotion: () => true,
    });
});

const reveal = await import('../player-reveal.js');

const LB = [
    { name: 'Max', rank: 1, score: 200 },
    { name: 'Lena', rank: 2, score: 120 },
];

function render(lena, max) {
    els = { 'reveal-leaderboard-list': makeEl('reveal-leaderboard-list') };
    reveal.renderRevealStandings({
        phase: 'REVEAL', round: 3, leaderboard: LB,
        players: [
            Object.assign({ name: 'Max', streak: 4 }, max),
            Object.assign({ name: 'Lena', streak: 3 }, lena),
        ],
    });
    const html = els['reveal-leaderboard-list'].innerHTML;
    // One chunk per row, split on the row opener.
    const rows = html.split('<div class="rstand-row').slice(1);
    return {
        mine: rows.find((r) => r.includes('rstand-you')),
        other: rows.find((r) => !r.includes('rstand-you')),
    };
}

describe('#3937 streak shield chip', () => {
    beforeEach(() => { els = {}; });

    it('shows the shield chip in the own row while the shield is held', () => {
        const { mine } = render({ streak_shield: true });
        expect(mine).toContain('rstand-chip--shield');
        expect(mine).toContain('🛡️');
        expect(mine).toMatch(/rstand-chip rstand-chip--fire rstand-chip--shield/);
        expect(mine).toMatch(/aria-label="[^"]+"/);
        // Right after the streak chip.
        expect(mine.indexOf('🔥 3')).toBeGreaterThan(-1);
        expect(mine.indexOf('🛡️')).toBeGreaterThan(mine.indexOf('🔥 3'));
    });

    it.each([
        ['absent', {}],
        ['false', { streak_shield: false }],
    ])('shows no shield chip when streak_shield is %s', (_, extra) => {
        const { mine } = render(extra);
        expect(mine).not.toContain('🛡️');
        expect(mine).not.toContain('rstand-chip--shield');
    });

    it('never shows the chip in another player row', () => {
        const { other } = render({ streak_shield: true }, { streak_shield: true });
        expect(other).toBeDefined();
        expect(other).not.toContain('🛡️');
        expect(other).not.toContain('rstand-chip--shield');
    });

    it('drops the chip once the shield is spent', () => {
        const { mine } = render({ streak_shield: false, streak_shield_used: true });
        expect(mine).not.toContain('rstand-chip--shield');
    });
});
