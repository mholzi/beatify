/**
 * #4003 — the TV shows the phone's cover hint (#2588) above the fun fact.
 *
 * A cover's fun fact often names the original's year right next to the answer.
 * The phone explains it ("Cover — 1982 was the original; …"), the TV showed the
 * fact without the explanation. Design variant A: the same sentence from the
 * same field, cyan edge, before the fact, and it moves with the fact between
 * the results card and the song card (#2502).
 */
import { describe, it, expect } from 'vitest';
import { declaration, evaluate, locale, readSource } from './helpers/js-source.js';
import { doc, el, translator } from './helpers/mini-dom.js';

const DASHBOARD = readSource('dashboard.js');
const HTML = readSource('../dashboard.html');
const CSS = readSource('../css/dashboard.css');

function render(song, lang = 'en') {
    const hint = el('dashboard-cover-hint');
    hint.classList.add('hidden');
    const fn = evaluate([declaration(DASHBOARD, 'renderCoverHint')], 'renderCoverHint', {
        document: doc({ 'dashboard-cover-hint': hint }),
        utils: translator(locale(lang)),
    });
    fn(song);
    return hint;
}

describe('#4003 cover hint on the TV', () => {
    it('shows the phone sentence with the original year', () => {
        const hint = render({ cover_original_year: 1982 }, 'de');
        expect(hint.classList.contains('hidden')).toBe(false);
        expect(hint.textContent).toBe(
            locale('de').reveal.coverHint.replace('{year}', '1982'),
        );
    });

    it('stays hidden without the field, and clears a previous song', () => {
        const hint = render({ cover_original_year: 1972 });
        expect(hint.textContent).toContain('1972');
        const fn = evaluate([declaration(DASHBOARD, 'renderCoverHint')], 'renderCoverHint', {
            document: doc({ 'dashboard-cover-hint': hint }),
            utils: translator(locale('en')),
        });
        fn({ cover_original_year: null });
        expect(hint.classList.contains('hidden')).toBe(true);
        expect(hint.textContent).toBe('');
        fn({});
        expect(hint.classList.contains('hidden')).toBe(true);
    });

    it('is called from the reveal render', () => {
        expect(DASHBOARD).toMatch(/renderFunFact\(song\);\s*\n(?:\s*\/\/.*\n)*\s*renderCoverHint\(song\);/);
    });

    it('sits before the fun fact in the markup and travels with it', () => {
        expect(HTML.indexOf('id="dashboard-cover-hint"')).toBeGreaterThan(-1);
        expect(HTML.indexOf('id="dashboard-cover-hint"')).toBeLessThan(HTML.indexOf('id="dashboard-fun-fact"'));

        const songInfo = el('song-info');
        const fact = el('dashboard-fun-fact');
        const hint = el('dashboard-cover-hint');
        fact.parentNode = null;
        const place = evaluate([declaration(DASHBOARD, 'placeRevealFunFact')], 'placeRevealFunFact', {
            document: doc({
                'dashboard-fun-fact': fact,
                'dashboard-cover-hint': hint,
                '#dashboard-reveal .reveal-song-info': songInfo,
            }),
        });
        place(true);
        expect(songInfo.appended).toEqual([hint, fact]);
    });

    it('has the cyan edge and gives the fact one line in the song card', () => {
        expect(CSS).toMatch(/\.dashboard-cover-hint \{[^}]*border-left: 3px solid var\(--color-accent-secondary\)/);
        expect(CSS).toMatch(/\.dashboard-cover-hint:not\(\.hidden\) \+ \.dashboard-fun-fact \.fun-fact-text \{\s*-webkit-line-clamp: 1;/);
    });
});
