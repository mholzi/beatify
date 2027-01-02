/**
 * #4355: the tour's Title & Artist card follows the game's input mode.
 */
import { describe, it, expect, vi } from 'vitest';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const here = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(here, '..', '..', p), 'utf8');

const els = {};
for (const id of ['tour-ta-caption', 'tour-ta-artist', 'tour-ta-hint']) {
    const classes = new Set();
    const attrs = {};
    els[id] = {
        textContent: '',
        attrs,
        classes,
        setAttribute: (k, v) => { attrs[k] = v; },
        classList: { toggle: (c, on) => (on ? classes.add(c) : classes.delete(c)) },
    };
}
global.window = { BeatifyUtils: { t: (k) => 't:' + k } };
global.document = { getElementById: (id) => els[id] || null };
vi.doMock('../player-utils.js', () => ({ state: {}, showView: vi.fn() }));
const { applyTourInputMode } = await import('../player-tour.js');

describe('tour card 5 per input mode (#4355)', () => {
    it.each([
        [false, false, 'titleArtistCaption'],
        [false, true, 'titleArtistCaptionChoose'],
        [true, false, 'titleOnlyCaption'],
        [true, true, 'titleOnlyCaptionChoose'],
        [false, false, 'titleArtistCaption'], // back to the default afterwards
    ])('titleOnly=%s choose=%s', (titleOnly, choose, key) => {
        applyTourInputMode({ title_only_mode: titleOnly, title_artist_choice_mode: choose });
        const caption = els['tour-ta-caption'];
        expect(caption.attrs['data-i18n']).toBe('onboarding.' + key);
        expect(caption.textContent).toBe('t:onboarding.' + key);
        expect(els['tour-ta-artist'].classes.has('hidden')).toBe(titleOnly);
        expect(els['tour-ta-hint'].classes.has('hidden')).toBe(choose);
        for (const lang of ['en', 'de', 'es', 'fr', 'it', 'nl']) {
            expect(JSON.parse(read(`i18n/${lang}.json`)).onboarding[key]).toBeTruthy();
        }
    });

    it('is wired to the markup and the LOBBY frame', () => {
        const html = read('player.html');
        for (const id of Object.keys(els)) expect(html).toContain(`id="${id}"`);
        expect(read('js/player-core.js')).toContain('applyTourInputMode(data)');
    });
});
