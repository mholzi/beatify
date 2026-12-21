/**
 * #4008: showSubmitError restored the button after a fixed 2 s, too short for
 * a sentence. The duration now scales with the text (60 ms/char, 2 s..8 s) and
 * the next user action ends it early.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { declaration, evaluate, readSource } from './helpers/js-source.js';
import { el } from './helpers/mini-dom.js';

const SRC = readSource('player-game.js');
const head = SRC.slice(SRC.indexOf('var SUBMIT_ERROR_MIN_MS'), SRC.indexOf('var submitErrorDismiss = null;') + 'var submitErrorDismiss = null;'.length);

function setup() {
    const btn = el('submit-btn');
    btn.textContent = 'Submit Guess';
    const listeners = {};
    const document = {
        getElementById: (id) => (id === 'submit-btn' ? btn : null),
        addEventListener: (t, f) => { (listeners[t] = listeners[t] || []).push(f); },
        removeEventListener: (t, f) => { listeners[t] = (listeners[t] || []).filter((x) => x !== f); },
    };
    const show = evaluate(
        [head, declaration(SRC, 'submitErrorDurationMs', 'player-game.js'), declaration(SRC, 'showSubmitError', 'player-game.js')],
        'showSubmitError',
        { document, utils: { t: () => 'Submit Guess' }, titleArtistMode: false, titleArtistRaceMode: false, setTimeout, clearTimeout },
    );
    return { btn, show, fire: (t) => (listeners[t] || []).slice().forEach((f) => f()) };
}

describe('#4008 submit error duration', () => {
    beforeEach(() => vi.useFakeTimers());
    afterEach(() => vi.useRealTimers());

    const LONG = "You're not in this game. Scan the QR code to join."; // 51 chars -> 3060 ms

    it('keeps a long message past 2 s and clears it at the computed time', () => {
        const { btn, show } = setup();
        show(LONG);
        vi.advanceTimersByTime(2000);
        expect(btn.textContent).toBe(LONG);
        expect(btn.classes.has('is-error')).toBe(true);
        vi.advanceTimersByTime(LONG.length * 60 - 2000);
        expect(btn.textContent).toBe('Submit Guess');
        expect(btn.classes.has('is-error')).toBe(false);
    });

    it('a short message still clears after 2 s', () => {
        const { btn, show } = setup();
        show('Frozen');
        vi.advanceTimersByTime(1999);
        expect(btn.textContent).toBe('Frozen');
        vi.advanceTimersByTime(1);
        expect(btn.textContent).toBe('Submit Guess');
    });

    it('caps at 8 s', () => {
        const { btn, show } = setup();
        show('x'.repeat(500));
        vi.advanceTimersByTime(7999);
        expect(btn.classes.has('is-error')).toBe(true);
        vi.advanceTimersByTime(1);
        expect(btn.classes.has('is-error')).toBe(false);
    });

    it('restores on the next user action', () => {
        const { btn, show, fire } = setup();
        show(LONG);
        fire('pointerdown');
        expect(btn.textContent).toBe('Submit Guess');
        expect(btn.classes.has('is-error')).toBe(false);
    });
});
