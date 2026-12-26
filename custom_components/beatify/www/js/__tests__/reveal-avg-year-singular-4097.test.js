/**
 * #4097 — the round statistics say "1 year early", not "1 years early".
 */
import { describe, it, expect } from 'vitest';
import { declaration, evaluate, locale, readSource } from './helpers/js-source.js';
import { doc, el, translator } from './helpers/mini-dom.js';

describe.each([
    ['de', '1 Jahr zu früh', '1 Jahr zu spät', '2 Jahre zu früh', '2 Jahre zu spät'],
    ['en', '1 year early', '1 year late', '2 years early', '2 years late'],
    ['es', '1 año de menos', '1 año de más', '2 años de menos', '2 años de más'],
    ['fr', '1 an de moins', '1 an de trop', '2 ans de moins', '2 ans de trop'],
    ['it', '1 anno in meno', '1 anno in più', '2 anni in meno', '2 anni in più'],
    ['nl', '1 jaar eerder', '1 jaar later', '2 jaar eerder', '2 jaar later'],
])('average guess distance in %s (#4097)', (lang, early1, late1, early2, late2) => {
    it.each([
        [1989, early1],
        [1991, late1],
        [1988, early2],
        [1992, late2],
    ])('average %i against 1990', (average, expected) => {
        const content = el('round-stats-content');
        const u = translator(locale(lang), { lang });
        evaluate(
            declaration(readSource('player-reveal.js'), 'renderRoundStatsSheet'),
            'renderRoundStatsSheet',
            {
                document: doc({ 'round-stats-content': content }),
                state: {
                    lastRevealContext: { song: { year: 1990 }, analytics: { average_guess: average } },
                },
                utils: u,
                escapeHtml: u.escapeHtml,
            },
        )();
        expect(content.innerHTML).toContain(`<div class="sub">${expected}</div>`);
    });
});
