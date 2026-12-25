/**
 * #4071: the sticky "Connection lost. Reload the page." stayed on the submit
 * button after the phone had reconnected by itself.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { declaration, evaluate, readSource } from './helpers/js-source.js';
import { el } from './helpers/mini-dom.js';

const SRC = readSource('player-game.js');
const head = SRC.slice(SRC.indexOf('var SUBMIT_ERROR_MIN_MS'), SRC.indexOf('var submitErrorDismiss = null;') + 'var submitErrorDismiss = null;'.length);
const TEXT = {
    'errors.connectionLost': 'Connection lost. Reload the page.',
    'errors.CONNECTION_LOST': 'Connection Lost',
    'game.submitGuess': 'Submit Guess',
};
const decl = (name) => declaration(SRC, name, 'player-game.js');

function setup({ isReconnecting = false } = {}) {
    const btn = el('submit-btn');
    const state = { isReconnecting };
    const api = evaluate(
        [head, ...['submitErrorDurationMs', 'showSubmitError', 'softenConnectionLostError', 'clearConnectionLostError'].map(decl)],
        '{ show: showSubmitError, soften: softenConnectionLostError, back: clearConnectionLostError }',
        {
            document: { getElementById: () => btn },
            setTimeout, clearTimeout, state,
            utils: { t: (k) => TEXT[k] || k },
            titleArtistMode: false, titleArtistRaceMode: false,
        },
    );
    const lost = () => api.show(TEXT['errors.connectionLost'], true);
    return { btn, lost, ...api };
}

describe('#4071 submit label across a reconnect', () => {
    beforeEach(() => vi.useFakeTimers());
    afterEach(() => vi.useRealTimers());

    it('restores the normal label once the socket is back', () => {
        const { btn, lost, back } = setup();
        lost();
        back();
        expect(btn.textContent).toBe('Submit Guess');
        expect(btn.classes.has('is-error')).toBe(false);
    });

    it('does not ask for a reload while auto-reconnect is running', () => {
        const { btn, lost } = setup({ isReconnecting: true });
        lost();
        expect(btn.textContent).toBe('Connection Lost');
    });

    it('drops the reload request when auto-reconnect starts afterwards', () => {
        const { btn, lost, soften } = setup();
        lost();
        soften();
        expect(btn.textContent).toBe('Connection Lost');
    });

    it('leaves other errors alone', () => {
        const { btn, show, soften, back } = setup();
        show('Frozen');
        soften();
        back();
        expect(btn.textContent).toBe('Frozen');
    });

    it('is wired into both sockets and the reconnect handler', () => {
        const core = readSource('player-core.js');
        expect(core.match(/clearConnectionLostError\(\);/g)).toHaveLength(2);
        expect(core).toContain('softenConnectionLostError();');
    });
});
