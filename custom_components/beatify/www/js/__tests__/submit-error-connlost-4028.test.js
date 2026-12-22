/**
 * #4028: "Connection lost. Reload the page." is 33 characters, so the #4008
 * length rule left it on the 2 s floor. It now stays until the player acts.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { declaration, evaluate, readSource } from './helpers/js-source.js';
import { el } from './helpers/mini-dom.js';

const SRC = readSource('player-game.js');
const head = SRC.slice(SRC.indexOf('var SUBMIT_ERROR_MIN_MS'), SRC.indexOf('var submitErrorDismiss = null;') + 'var submitErrorDismiss = null;'.length);
const LOST = 'Connection lost. Reload the page.';

function setup() {
    const btn = el('submit-btn');
    const slider = el('year-slider');
    slider.value = '1990';
    const listeners = {};
    const document = {
        getElementById: (id) => ({ 'submit-btn': btn, 'year-slider': slider })[id] || null,
        addEventListener: (t, f) => { (listeners[t] = listeners[t] || []).push(f); },
        removeEventListener: (t, f) => { listeners[t] = (listeners[t] || []).filter((x) => x !== f); },
    };
    const submit = evaluate(
        [head, declaration(SRC, 'submitErrorDurationMs', 'player-game.js'), declaration(SRC, 'showSubmitError', 'player-game.js'), declaration(SRC, 'handleSubmitGuess', 'player-game.js')],
        'handleSubmitGuess',
        {
            document, setTimeout, clearTimeout,
            utils: { t: (k) => (k === 'errors.connectionLost' ? LOST : 'Submit Guess') },
            state: { ws: { readyState: 3 } }, WebSocket: { OPEN: 1 },
            titleArtistMode: false, titleArtistRaceMode: false, hasSubmitted: false,
            sabotageFreezeUntilMs: 0, meOutOfPlay: () => false, settlePendingPowerupOnSubmit: () => {},
        },
    );
    return { btn, submit, fire: (t) => (listeners[t] || []).slice().forEach((f) => f()) };
}

describe('#4028 connection-lost submit error', () => {
    beforeEach(() => vi.useFakeTimers());
    afterEach(() => vi.useRealTimers());

    it('stays well past the 2 s floor and the 8 s cap', () => {
        const { btn, submit } = setup();
        submit();
        vi.advanceTimersByTime(60000);
        expect(btn.textContent).toBe(LOST);
        expect(btn.classes.has('is-error')).toBe(true);
    });

    it('goes away on the next user action', () => {
        const { btn, submit, fire } = setup();
        submit();
        fire('pointerdown');
        expect(btn.textContent).toBe('Submit Guess');
        expect(btn.classes.has('is-error')).toBe(false);
    });
});
