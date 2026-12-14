/**
 * #3881 — stealing in Title & Artist mode copies the target's whole answer.
 *
 * The server's steal_ack now carries title + artist (year is null). The phone
 * shows the stolen text in the locked inputs and the confirmation names it;
 * year mode keeps its old line. A Live-Race round offers no steal button.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';

global.WebSocket = { OPEN: 1, CONNECTING: 0, CLOSED: 3 };
global.IntersectionObserver = class {
    observe() {}
    disconnect() {}
};
// Translator returns real templates for the sabotage format keys (so {name}/
// {effect} interpolation is exercised) and echoes the key otherwise.
const I18N = {
    'steal.success': 'Stole {name}\'s answer: {year}',
    'steal.successTitleArtist': 'Stole {name}\'s answer: {answer}',
};
global.window = {
    BeatifyUtils: { t: (key) => (key in I18N ? I18N[key] : key) },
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
        // #1665: the sabotage modal reuses the steal focus-trap helper.
        createModalFocusTrap: () => ({ activate: () => {}, deactivate: () => {} }),
    };
});

const utilsMod = await import('../player-utils.js');
const {
    handleStealAck,
    stealConfirmationText,
    resetSubmissionState,
} = await import('../player-game.js');

function setupDom() {
    els = {};
    for (const id of [
        'submit-btn', 'year-selector', 'submitted-banner', 'bet-toggle',
        'ta-title-input', 'ta-artist-input', 'ta-input-ack',
        'steal-confirmation', 'steal-confirmation-text',
    ]) {
        els[id] = makeEl(id);
    }
    els['ta-input-ack'].classList.add('hidden');
    els['steal-confirmation'].classList.add('hidden');
}

beforeEach(() => {
    vi.useFakeTimers();
    utilsMod.state.ws = null;
    utilsMod.state.playerName = 'Me';
    setupDom();
    resetSubmissionState();
});

afterEach(() => {
    vi.runOnlyPendingTimers();
    vi.useRealTimers();
});

describe('steal ack in Title & Artist mode (#3881)', () => {
    it('puts the stolen title and artist into the locked inputs', () => {
        handleStealAck({ success: true, target: 'Bob', year: null, title: 'Africa', artist: 'Toto' });
        expect(els['ta-title-input'].value).toBe('Africa');
        expect(els['ta-artist-input'].value).toBe('Toto');
        expect(els['ta-title-input'].disabled).toBe(true);
        expect(els['ta-artist-input'].disabled).toBe(true);
        expect(els['ta-input-ack'].classList.contains('hidden')).toBe(false);
    });

    it('locks the submit button like a normal submit', () => {
        handleStealAck({ success: true, target: 'Bob', year: null, title: 'Africa', artist: 'Toto' });
        expect(els['submit-btn'].disabled).toBe(true);
        expect(els['submit-btn'].classList.contains('submit-arc--waiting')).toBe(true);
    });

    it('names the stolen answer in the confirmation', () => {
        handleStealAck({ success: true, target: 'Bob', year: null, title: 'Africa', artist: 'Toto' });
        expect(els['steal-confirmation-text'].textContent).toBe("Stole Bob's answer: Africa — Toto");
        expect(els['steal-confirmation'].classList.contains('hidden')).toBe(false);
    });

    it('a field the target left empty is simply left out', () => {
        const t = (k) => I18N[k];
        expect(stealConfirmationText(t, 'Bob', 'Africa', '')).toBe("Stole Bob's answer: Africa");
        expect(stealConfirmationText(t, 'Bob', '', 'Toto')).toBe("Stole Bob's answer: Toto");
    });

    it('year mode keeps its year line', () => {
        const t = (k) => I18N[k];
        expect(stealConfirmationText(t, 'Bob', 1985)).toBe("Stole Bob's answer: 1985");
    });
});
