/**
 * #3685: "🚩 Wrong year?" on a curated song turns into a public GitHub issue
 * that carries the player's name. The tap must not send; it opens an inline
 * confirm that says so (with the actual name), and only "Report publicly"
 * sends. Cancel puts the button back. The payload itself is unchanged.
 */
import { describe, it, expect, beforeEach, vi } from 'vitest';

global.WebSocket = { OPEN: 1, CONNECTING: 0, CLOSED: 3 };

function makeEl(id, tag) {
    const classes = new Set();
    const el = {
        id,
        tagName: tag ? tag.toUpperCase() : 'DIV',
        disabled: false,
        _attrs: {},
        _listeners: {},
        childNodes: [],
        focused: false,
        classList: {
            add: (...c) => c.forEach((x) => classes.add(x)),
            remove: (...c) => c.forEach((x) => classes.delete(x)),
            contains: (c) => classes.has(c),
            toggle: (c, on) => { if (on) classes.add(c); else classes.delete(c); return classes.has(c); },
        },
        setAttribute: (k, v) => { el._attrs[k] = v; },
        getAttribute: (k) => el._attrs[k],
        addEventListener: (evt, fn) => { el._listeners[evt] = fn; },
        appendChild: (child) => { el.childNodes.push(child); return child; },
        focus: () => { el.focused = true; },
    };
    let text = '';
    Object.defineProperty(el, 'textContent', {
        get: () => (el.childNodes.length ? el.childNodes.map((n) => n.textContent).join('') : text),
        set: (v) => { text = v; el.childNodes = []; },
    });
    return el;
}

const STRINGS = {
    'reveal.reportConfirmTitle': 'Report {year} as wrong?',
    'reveal.reportConfirmBody': 'This posts a {issue} that includes your name, {name}.',
    'reveal.reportConfirmIssue': 'public GitHub issue',
};
function t(key, params) {
    let v = STRINGS[key] || key;
    if (params) for (const p of Object.keys(params)) v = v.replace('{' + p + '}', params[p]);
    return v;
}

let els;
let queryMap;
global.window = {
    BeatifyUtils: { t, getLocalizedSongField: (song, field) => (song ? song[field] : undefined) },
    matchMedia: () => ({ matches: true, addEventListener: () => {} }),
};
global.document = {
    getElementById: (id) => els[id] || null,
    querySelector: (sel) => queryMap[sel] || null,
    createElement: (tag) => makeEl(undefined, tag),
    createTextNode: (s) => ({ nodeType: 3, textContent: s }),
};

const mockState = { ws: null, playerName: 'Anna', isAdmin: false, lastRevealContext: null };
vi.mock('../player-utils.js', () => ({
    state: mockState,
    escapeHtml: (s) => String(s),
    prefersReducedMotion: () => true,
    animateValue: () => {},
    previousState: {},
    isPreviousStateInitialized: () => false,
    AnimationUtils: {},
    triggerConfetti: () => {},
    stopConfetti: () => {},
}));

global.window.requestAnimationFrame = (fn) => fn();
const { setupRevealReportBtn } = await import('../player-reveal.js');

const IDS = ['reveal-report-btn', 'reveal-report-confirm', 'reveal-report-confirm-title',
    'reveal-report-confirm-body', 'reveal-report-cancel-btn', 'reveal-report-send-btn'];

let sent;
beforeEach(() => {
    els = {};
    queryMap = { '.reveal-report-row': makeEl('row') };
    for (const id of IDS) els[id] = makeEl(id);
    els['reveal-report-confirm'].classList.add('hidden');
    sent = [];
    mockState.ws = { readyState: WebSocket.OPEN, send: (m) => sent.push(JSON.parse(m)) };
    mockState.playerName = 'Anna';
    mockState.isAdmin = false;
    mockState.lastRevealContext = { song: { artist: 'Queen', title: 'Bohemian Rhapsody', year: 1975 } };
    setupRevealReportBtn();
});

const click = (id) => els[id]._listeners.click();
const confirmHidden = () => els['reveal-report-confirm'].classList.contains('hidden');

describe('wrong-year report on a curated song — #3685 public confirm', () => {
    it('the first tap sends nothing and opens the confirm in place of the button', () => {
        click('reveal-report-btn');

        expect(sent).toHaveLength(0);
        expect(confirmHidden()).toBe(false);
        expect(els['reveal-report-btn'].classList.contains('hidden')).toBe(true);
        expect(els['reveal-report-confirm-title'].textContent).toBe('Report 1975 as wrong?');
    });

    it('names the public GitHub issue and the actual player name, both bold', () => {
        click('reveal-report-btn');

        const body = els['reveal-report-confirm-body'];
        expect(body.textContent).toBe('This posts a public GitHub issue that includes your name, Anna.');
        const strong = body.childNodes.filter((n) => n.tagName === 'STRONG').map((n) => n.textContent);
        expect(strong).toEqual(['public GitHub issue', 'Anna']);
    });

    it('keeps a name with markup as plain text', () => {
        mockState.playerName = '<img src=x onerror=alert(1)>';
        click('reveal-report-btn');

        const strong = els['reveal-report-confirm-body'].childNodes.filter((n) => n.tagName === 'STRONG');
        expect(strong[1].textContent).toBe('<img src=x onerror=alert(1)>');
        expect(strong[1].innerHTML).toBeUndefined();
    });

    it('Cancel restores the button and sends nothing', () => {
        click('reveal-report-btn');
        click('reveal-report-cancel-btn');

        expect(sent).toHaveLength(0);
        expect(confirmHidden()).toBe(true);
        const btn = els['reveal-report-btn'];
        expect(btn.classList.contains('hidden')).toBe(false);
        expect(btn.disabled).toBe(false);
    });

    it('"Report publicly" sends the unchanged payload once and marks the button done', () => {
        click('reveal-report-btn');
        click('reveal-report-send-btn');

        expect(sent).toEqual([{ type: 'report_data', artist: 'Queen', title: 'Bohemian Rhapsody', year: 1975 }]);
        expect(confirmHidden()).toBe(true);
        const btn = els['reveal-report-btn'];
        expect(btn.classList.contains('hidden')).toBe(false);
        expect(btn.disabled).toBe(true);
        expect(btn.textContent).toBe('reveal.reportBtnDone');
    });

    it('a closed socket keeps the confirm open with an error', () => {
        mockState.ws = { readyState: WebSocket.CLOSED, send: () => { throw new Error('closed'); } };
        click('reveal-report-btn');
        click('reveal-report-send-btn');

        expect(confirmHidden()).toBe(false);
        const row = queryMap['.reveal-report-row'];
        expect(row.childNodes).toHaveLength(1);
        expect(row.childNodes[0].classList.contains('hidden')).toBe(false);
    });

    it('the host playing on the phone gets the same confirm', () => {
        mockState.isAdmin = true;
        click('reveal-report-btn');

        expect(sent).toHaveLength(0);
        expect(confirmHidden()).toBe(false);
    });
});

describe('library songs stay off the public path — #3685', () => {
    it('a guest flags a library song for the host straight away (nothing public)', () => {
        mockState.lastRevealContext = { song: { artist: 'A', title: 'B', year: 1990, is_library: true } };
        click('reveal-report-btn');

        expect(sent).toHaveLength(1);
        expect(sent[0].type).toBe('report_data');
        expect(confirmHidden()).toBe(true);
        expect(els['reveal-report-btn'].disabled).toBe(true);
    });
});

describe('opening the confirm scrolls its buttons into view — #3705', () => {
    it('scrolls the actions row (not the box) with block nearest', () => {
        const actions = makeEl('actions');
        actions.scrollIntoView = vi.fn();
        const box = els['reveal-report-confirm'];
        box.scrollIntoView = vi.fn();
        box.querySelector = (sel) => (sel === '.reveal-report-confirm__actions' ? actions : null);

        click('reveal-report-btn');

        expect(actions.scrollIntoView).toHaveBeenCalledTimes(1);
        expect(actions.scrollIntoView.mock.calls[0][0].block).toBe('nearest');
        expect(box.scrollIntoView).not.toHaveBeenCalled();
    });

    it('waits for a frame so the bottom padding is laid out first', () => {
        const actions = makeEl('actions');
        actions.scrollIntoView = vi.fn();
        const box = els['reveal-report-confirm'];
        box.querySelector = () => actions;
        const orig = global.window.requestAnimationFrame;
        let queued;
        global.window.requestAnimationFrame = (fn) => { queued = fn; };
        try {
            click('reveal-report-btn');
            expect(actions.scrollIntoView).not.toHaveBeenCalled();
            queued();
            expect(actions.scrollIntoView).toHaveBeenCalledTimes(1);
        } finally {
            global.window.requestAnimationFrame = orig;
        }
    });
});
