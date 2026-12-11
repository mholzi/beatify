/**
 * #3799 KISS, option A: a lighter round view on the phone.
 *
 * Removes elements only, no new flow:
 *   - no −5 / +5 buttons; the slider does the big jumps on a 44 px grip,
 *   - no leaderboard during the round (the reveal and the TV show it),
 *   - no "Steal available" / "Sabotage ready" chips next to their buttons;
 *     the round-type chips (intro, closest wins, final round) stay,
 *   - reactions only once this player's guess is in.
 *
 * Markup and CSS are pinned in the source and the shipped .min.css; the round
 * render runs through the real player-game.js with player-utils mocked
 * (same harness as player-sabotage-1665.test.js).
 */
import { describe, it, expect, beforeEach, vi } from 'vitest';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { WWW_DIR } from './helpers/js-source.js';

const read = (...p) => readFileSync(join(WWW_DIR, ...p), 'utf8');
const PLAYER = read('player.html');
const CSS = read('css', 'styles.css').replace(/\/\*[\s\S]*?\*\//g, '');
const MIN = read('css', 'styles.min.css');

// The round view: from #game-view up to the reveal view that follows it.
const GAME_VIEW = PLAYER.slice(PLAYER.indexOf('id="game-view"'), PLAYER.indexOf('id="reveal-view"'));

global.WebSocket = { OPEN: 1, CONNECTING: 0, CLOSED: 3 };
global.IntersectionObserver = class {
    observe() {}
    disconnect() {}
};
global.window = {
    BeatifyUtils: { t: (key) => key },
    matchMedia: () => ({ matches: true, addEventListener: () => {} }),
};

// Element stub: classList + querySelector + appendChild (records children) +
// addEventListener (so a rendered target row can be "clicked").
function makeEl(id) {
    const classes = new Set();
    const children = {};
    const kids = [];
    const listeners = {};
    let innerHTML = '';
    const el = {
        id,
        className: '',
        textContent: '',
        disabled: false,
        style: {},
        _attrs: {},
        children,
        kids,
        classList: {
            add: (...c) => c.forEach((x) => classes.add(x)),
            remove: (...c) => c.forEach((x) => classes.delete(x)),
            contains: (c) => classes.has(c),
            toggle: (c, on) => {
                const want = on === undefined ? !classes.has(c) : on;
                if (want) classes.add(c); else classes.delete(c);
                return classes.has(c);
            },
        },
        setAttribute: (k, v) => { el._attrs[k] = v; },
        removeAttribute: (k) => { delete el._attrs[k]; },
        getAttribute: (k) => (k in el._attrs ? el._attrs[k] : null),
        querySelector: (sel) => children[sel] || null,
        querySelectorAll: () => [],
        appendChild: (child) => { kids.push(child); return child; },
        addEventListener: (type, fn) => { (listeners[type] = listeners[type] || []).push(fn); },
        dispatch: (type) => { (listeners[type] || []).forEach((fn) => fn()); },
    };
    Object.defineProperty(el, 'innerHTML', {
        get: () => innerHTML,
        set: (v) => { innerHTML = v; if (v === '') { kids.length = 0; } },
    });
    return el;
}

let els;
global.document = {
    getElementById: (id) => els[id] || null,
    createElement: () => makeEl(),
    // #3391: the undo toast docks its container on <body>.
    body: makeEl('body'),
};

vi.mock('../player-utils.js', () => {
    const state = { ws: null, playerName: null };
    return {
        state,
        escapeHtml: (s) => String(s),
        showConfirmModal: async () => true,
        prefersReducedMotion: () => true,
        animateValue: () => {},
        previousState: {},
        isPreviousStateInitialized: () => false,
        detectRankChanges: () => ({}),
        updatePreviousState: vi.fn(),
        AnimationUtils: {},
        AnimationQueue: { isRunning: () => false, skipAll: () => {} },
        LEADERBOARD_LAZY_CONFIG: {},
        lazyLeaderboardState: {},
        initLeaderboardObserver: () => {},
        renderLazyLeaderboardRange: () => {},
        renderLeaderboardEntry: () => '',
        calculateInitialVisibleRange: () => [0, 0],
        setupLeaderboardResizeHandler: () => {},
        setEnergyLevel: () => {},
        triggerConfetti: () => {},
        stopConfetti: () => {},
        isTitleArtistMode: () => false,
        isTitleArtistRaceMode: () => false,
        // #1665: the sabotage modal reuses the steal focus-trap helper.
        createModalFocusTrap: () => ({ activate: () => {}, deactivate: () => {} }),
    };
});

const utilsMod = await import('../player-utils.js');
const { updateGameView, resetSubmissionState } = await import('../player-game.js');

const ME = 'Me';

beforeEach(() => {
    els = {};
    utilsMod.state.ws = null;
    utilsMod.state.playerName = ME;
    utilsMod.updatePreviousState.mockClear();
    resetSubmissionState();
});

describe('#3799 markup: the round view lost its duplicate controls', () => {
    it('reads the round view out of player.html', () => {
        expect(GAME_VIEW.length).toBeGreaterThan(1000);
        expect(GAME_VIEW).toContain('id="year-slider"');
    });

    it('has no −5 / +5 buttons, only − and +', () => {
        expect(PLAYER).not.toMatch(/id="year-(?:de|in)crement-5"/);
        expect(GAME_VIEW).toContain('id="year-decrement"');
        expect(GAME_VIEW).toContain('id="year-increment"');
    });

    it('has no leaderboard during the round', () => {
        expect(PLAYER).not.toContain('id="game-leaderboard"');
        expect(PLAYER).not.toContain('id="leaderboard-toggle"');
        expect(GAME_VIEW).not.toMatch(/class="[^"]*leaderboard-list/);
        // The reveal keeps its standings.
        expect(PLAYER).toContain('id="reveal-leaderboard-list"');
    });

    it('has no chips that repeat the steal and sabotage buttons', () => {
        expect(PLAYER).not.toContain('id="steal-indicator"');
        expect(PLAYER).not.toContain('id="sabotage-indicator"');
        expect(GAME_VIEW).toContain('id="steal-btn"');
        expect(GAME_VIEW).toContain('id="sabotage-btn"');
    });

    it('keeps the round-type chips in the chip row', () => {
        const row = GAME_VIEW.slice(GAME_VIEW.indexOf('id="arc-chip-row"'), GAME_VIEW.indexOf('id="year-display-arc"'));
        for (const id of ['intro-badge', 'closest-wins-badge', 'last-round-banner']) {
            expect(row).toContain(`id="${id}"`);
        }
    });

    it('starts with the reaction bar hidden', () => {
        expect(PLAYER).toMatch(/id="reaction-bar" class="reaction-bar hidden"/);
    });
});

describe('#3799 CSS: a generous slider grip, no ±5 styles left', () => {
    it('the thumb is a 44 px touch target, in the source and the shipped CSS', () => {
        expect(CSS).toMatch(/\.year-slider-arcade::-webkit-slider-thumb\s*\{[^}]*width:\s*44px;\s*height:\s*44px/);
        expect(CSS).toMatch(/\.year-slider-arcade::-moz-range-thumb\s*\{[^}]*width:\s*44px;\s*height:\s*44px/);
        expect(MIN).toMatch(/\.year-slider-arcade::-webkit-slider-thumb\{[^}]*width:44px;height:44px/);
    });

    it('the slider box spans the column now that the steppers do not', () => {
        expect(CSS).toMatch(/\.slider-arcade-wrap\s*\{[^}]*align-self:\s*stretch/);
        expect(MIN).toMatch(/\.slider-arcade-wrap\{[^}]*align-self:stretch/);
    });

    it('drops the coarse-step and the duplicate chip styles', () => {
        expect(CSS).not.toContain('slider-btn-year--coarse');
        expect(CSS).not.toContain('.arc-chip--steal');
        expect(CSS).not.toContain('.arc-chip--sabotage');
    });
});

describe('#3799 round render', () => {
    it('does not paint an in-round leaderboard, but keeps the reveal bookkeeping', () => {
        els['leaderboard-list'] = makeEl('leaderboard-list');
        const players = [{ name: ME, score: 40 }, { name: 'Bob', score: 20 }];
        const leaderboard = [{ name: ME, score: 40, rank: 1 }, { name: 'Bob', score: 20, rank: 2 }];
        updateGameView({ players, leaderboard });
        expect(els['leaderboard-list'].innerHTML).toBe('');
        // The reveal counts scores up from where the round began.
        expect(utilsMod.updatePreviousState).toHaveBeenCalledWith(players, leaderboard);
    });

    it('shows the steal and sabotage buttons without a chip; the chip row stays shut', () => {
        for (const id of ['steal-btn', 'sabotage-btn', 'steal-indicator', 'sabotage-indicator', 'arc-chip-row']) {
            els[id] = makeEl(id);
            els[id].classList.add('hidden');
        }
        updateGameView({
            players: [{ name: ME, steal_available: true, sabotage_available: true }, { name: 'Bob' }],
        });
        expect(els['steal-btn'].classList.contains('hidden')).toBe(false);
        expect(els['sabotage-btn'].classList.contains('hidden')).toBe(false);
        expect(els['steal-indicator'].classList.contains('hidden')).toBe(true);
        expect(els['sabotage-indicator'].classList.contains('hidden')).toBe(true);
        expect(els['arc-chip-row'].classList.contains('hidden')).toBe(true);
    });

    it('still opens the chip row for a round-type chip', () => {
        els['arc-chip-row'] = makeEl('arc-chip-row');
        els['arc-chip-row'].classList.add('hidden');
        els['closest-wins-badge'] = makeEl('closest-wins-badge');
        els['closest-wins-badge'].classList.add('hidden');
        updateGameView({ closest_wins_mode: true, players: [{ name: ME }, { name: 'Bob' }] });
        expect(els['closest-wins-badge'].classList.contains('hidden')).toBe(false);
        expect(els['arc-chip-row'].classList.contains('hidden')).toBe(false);
    });

    it('keeps the reactions away until the guess is in', () => {
        els['reaction-bar'] = makeEl('reaction-bar');
        els['reaction-bar'].classList.add('hidden');
        updateGameView({ players: [{ name: ME, submitted: false }, { name: 'Bob' }] });
        expect(els['reaction-bar'].classList.contains('hidden')).toBe(true);
        updateGameView({ players: [{ name: ME, submitted: true }, { name: 'Bob' }] });
        expect(els['reaction-bar'].classList.contains('hidden')).toBe(false);
    });
});
