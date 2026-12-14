/**
 * #3881 - the Sabotage setting is three chips over two flags:
 * Off / 1 per game / Refill every 7 songs. The refill flag only counts while
 * sabotage is on; "Off" keeps the stored refill choice but shows "Off".
 */
import { describe, it, expect, beforeEach, afterEach } from 'vitest';

// playlists.js (imported transitively by game-settings.js) reads `window` at
// module load, so the global must exist *before* the dynamic import below.
globalThis.window = globalThis;

const store = {};
globalThis.localStorage = {
    getItem: (k) => (k in store ? store[k] : null),
    setItem: (k, v) => { store[k] = String(v); },
    removeItem: (k) => { delete store[k]; },
};

const { setupGameSettings, sabotageFlagsFromMode, sabotageModeFromFlags } = await import('../admin/sections/game-settings.js');
const { adminState } = await import('../admin/state.js');

/** Minimal fake chip element that models a native <button>. */
function makeChip(dataKey, dataVal, { active = false } = {}) {
    const classes = new Set(['chip']);
    if (active) classes.add('chip--active');
    const attrs = { 'aria-pressed': active ? 'true' : 'false' };
    const listeners = {};
    const el = {
        tagName: 'BUTTON',
        dataset: { [dataKey]: dataVal },
        classList: {
            add: (c) => classes.add(c),
            remove: (c) => classes.delete(c),
            contains: (c) => classes.has(c),
            toggle: (c, force) => {
                const want = force === undefined ? !classes.has(c) : !!force;
                if (want) classes.add(c); else classes.delete(c);
                return want;
            },
        },
        setAttribute(k, v) { attrs[k] = String(v); },
        getAttribute(k) { return k in attrs ? attrs[k] : null; },
        addEventListener(type, fn) { (listeners[type] ||= []).push(fn); },
        // Native <button>: a click runs the click handlers with `this` = element.
        click() { (listeners.click || []).forEach((fn) => fn.call(el, { type: 'click' })); },
        // Native <button>: Enter and Space activate the default action (a click).
        pressKey(key) { if (key === 'Enter' || key === ' ') el.click(); },
        get isActive() { return classes.has('chip--active'); },
        get pressed() { return attrs['aria-pressed']; },
    };
    return el;
}

let chips;

beforeEach(() => {
    for (const k of Object.keys(store)) delete store[k];
    adminState.sabotageEnabled = false;
    adminState.sabotageRefillEnabled = false;
    chips = [
        makeChip('sabotageMode', 'off', { active: true }),
        makeChip('sabotageMode', 'once'),
        makeChip('sabotageMode', 'refill'),
    ];
    const summary = { textContent: '' };
    globalThis.document = {
        querySelectorAll(selector) {
            return selector === '.chip[data-sabotage-mode]' ? chips : [];
        },
        getElementById(id) {
            return id === 'game-settings-summary' ? summary : null;
        },
    };
    setupGameSettings();
});

afterEach(() => {
    delete globalThis.document;
});

describe('#3881 sabotage mode chips', () => {
    it('maps a mode to the two flags', () => {
        expect(sabotageFlagsFromMode('off')).toEqual({ enabled: false, refill: false });
        expect(sabotageFlagsFromMode('once')).toEqual({ enabled: true, refill: false });
        expect(sabotageFlagsFromMode('refill')).toEqual({ enabled: true, refill: true });
        expect(sabotageFlagsFromMode('nonsense')).toEqual({ enabled: false, refill: false });
    });

    it('maps the flags back to a mode; refill is ignored while sabotage is off', () => {
        expect(sabotageModeFromFlags(false, false)).toBe('off');
        expect(sabotageModeFromFlags(false, true)).toBe('off');
        expect(sabotageModeFromFlags(true, false)).toBe('once');
        expect(sabotageModeFromFlags(true, true)).toBe('refill');
    });

    it('"1 per game" is the old toggle: sabotage on, refill off', () => {
        chips[1].click();
        expect(adminState.sabotageEnabled).toBe(true);
        expect(adminState.sabotageRefillEnabled).toBe(false);
        expect(chips.map((c) => c.pressed)).toEqual(['false', 'true', 'false']);
    });

    it('"Refill every 7 songs" turns both flags on', () => {
        chips[2].click();
        expect(adminState.sabotageEnabled).toBe(true);
        expect(adminState.sabotageRefillEnabled).toBe(true);
        expect(chips.map((c) => c.pressed)).toEqual(['false', 'false', 'true']);
    });

    it('"Off" turns both flags off again', () => {
        chips[2].click();
        chips[0].click();
        expect(adminState.sabotageEnabled).toBe(false);
        expect(adminState.sabotageRefillEnabled).toBe(false);
        expect(chips.map((c) => c.pressed)).toEqual(['true', 'false', 'false']);
    });

    it('persists the choice for the next page load', () => {
        chips[2].click();
        const saved = JSON.parse(store.beatify_game_settings || '{}');
        expect(saved.sabotage).toBe(true);
        expect(saved.sabotageRefill).toBe(true);
    });
});
