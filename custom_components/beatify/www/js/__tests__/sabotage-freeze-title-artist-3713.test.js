/**
 * #3713 — the sabotage freeze also holds the Title & Artist submit.
 *
 * `handleSubmitGuess` blocked a frozen phone since #1665; `handleTitleArtistSubmit`
 * never did, so a frozen guest could fire a guess the server then rejected with
 * ERR_FROZEN. Harness mirrors sabotage-freeze-payload-2700.test.js.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

global.WebSocket = { OPEN: 1, CONNECTING: 0, CLOSED: 3 };
global.IntersectionObserver = class {
    observe() {}
    disconnect() {}
};
global.window = {
    BeatifyUtils: { t: (key) => key },
    matchMedia: () => ({ matches: true, addEventListener: () => {} }),
};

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
        value: '1990',
        disabled: false,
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
        updatePreviousState: () => {},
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
        createModalFocusTrap: () => ({ activate: () => {}, deactivate: () => {} }),
    };
});

const utilsMod = await import('../player-utils.js');
const {
    handleTitleArtistSubmit,
    handleSabotaged,
    resetSubmissionState,
} = await import('../player-game.js');

let sent;

beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2026-09-07T12:00:00Z'));
    els = {};
    els['submit-btn'] = makeEl('submit-btn');
    els['ta-title-input'] = makeEl('ta-title-input');
    els['ta-artist-input'] = makeEl('ta-artist-input');
    els['ta-title-input'].value = 'Title';
    els['ta-artist-input'].value = 'Artist';
    els['sabotaged-banner'] = makeEl('sabotaged-banner');
    els['sabotaged-banner-text'] = makeEl('sabotaged-banner-text');
    sent = [];
    utilsMod.state.ws = { readyState: 1, send: (p) => sent.push(JSON.parse(p)) };
    utilsMod.state.playerName = 'Me';
    resetSubmissionState();
});

afterEach(() => {
    vi.runOnlyPendingTimers();
    vi.useRealTimers();
});

function taSubmitAccepted() {
    sent.length = 0;
    els['submit-btn'].disabled = false;
    handleTitleArtistSubmit();
    return sent.some((m) => m.type === 'title_artist_guess');
}

describe('Title & Artist submit during a sabotage freeze (#3713)', () => {
    it('sends nothing while frozen and sends again once the window ends', () => {
        handleSabotaged({ by: 'Bob', effect: 'freeze', freeze_remaining: 3 });
        expect(taSubmitAccepted()).toBe(false);
        // The button must stay usable: the guess was never sent.
        expect(els['submit-btn'].disabled).toBe(false);

        vi.advanceTimersByTime(3000);
        expect(taSubmitAccepted()).toBe(true);
    });

    it('sends normally when no freeze is active', () => {
        expect(taSubmitAccepted()).toBe(true);
    });
});
