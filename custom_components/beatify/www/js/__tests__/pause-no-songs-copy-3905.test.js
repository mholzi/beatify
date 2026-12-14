/**
 * #3905 - a game paused with no_songs_available told the phone "Game paused.
 * Please wait..." and "will resume when the host returns", although the host
 * is right there and the game ran out of songs. The phone now names the reason
 * with the same string the TV uses and drops the wrong resume hint.
 */
import { describe, it, expect, vi } from 'vitest';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const WWW = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const en = JSON.parse(readFileSync(join(WWW, 'i18n', 'en.json'), 'utf8'));
const lookup = (key) => key.split('.').reduce((n, p) => (n ? n[p] : undefined), en);

function makeEl() {
    const classes = new Set();
    return {
        textContent: '',
        classList: {
            add: (c) => classes.add(c),
            remove: (c) => classes.delete(c),
            contains: (c) => classes.has(c),
            toggle: (c, on) => { if (on) classes.add(c); else classes.delete(c); },
        },
    };
}
const els = {};
global.window = { BeatifyUtils: { t: (k) => { const v = lookup(k); return v === undefined ? k : v; } } };
global.document = { getElementById: (id) => els[id] || null };

vi.mock('../player-utils.js', () => ({
    state: {}, escapeHtml: (s) => String(s), showConfirmModal: () => {},
    AnimationQueue: {}, triggerConfetti: () => {}, stopConfetti: () => {}, showView: () => {},
}));
vi.mock('../notify.js', () => ({ showToast: () => {} }));

const { updatePausedView } = await import('../player-end.js');

function paint(reason) {
    for (const id of ['pause-message', 'pause-hint', 'pause-icon', 'paused-title', 'pause-state-label']) els[id] = makeEl();
    updatePausedView({ pause_reason: reason });
    return els;
}

describe('#3905 pause copy for no_songs_available', () => {
    it('names the real reason and hides the "host returns" hint', () => {
        const e = paint('no_songs_available');
        expect(e['pause-message'].textContent).toBe(en.game.pausedNoSongs);
        expect(e['pause-hint'].classList.contains('hidden')).toBe(true);
    });

    it('other reasons are unchanged and keep their hint', () => {
        const e = paint('admin_disconnected');
        expect(e['pause-message'].textContent).toBe(en.player.waitingForHostReconnect);
        expect(e['pause-hint'].classList.contains('hidden')).toBe(false);
        expect(e['pause-hint'].textContent).toBe(en.game.pausedHint);
    });

    it('the TV string says what happens next, in every locale', () => {
        for (const l of ['en', 'de', 'es', 'fr', 'it', 'nl']) {
            const loc = JSON.parse(readFileSync(join(WWW, 'i18n', `${l}.json`), 'utf8'));
            expect(loc.game.pausedNoSongs.length, l).toBeGreaterThan(30);
        }
    });
});
