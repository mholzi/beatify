/**
 * #4082 — the phone writes the movie winner and speed champion times with the
 * game language's decimal separator ("0,42s" in German).
 */
import { describe, it, expect } from 'vitest';
import { declaration, evaluate, locale, readSource } from './helpers/js-source.js';
import { doc, el, translator } from './helpers/mini-dom.js';

describe.each([
    ['de', '0,42s'],
    ['en', '0.42s'],
])('localized phone reveal times in %s (#4082)', (lang, expected) => {
    const utils = () => translator(locale(lang), { lang });

    it('writes the movie quiz winner line', () => {
        const winners = el('movie-reveal-winners');
        evaluate(
            declaration(readSource('player-game/movie-challenge.js'), 'renderMovieReveal'),
            'renderMovieReveal',
            {
                document: doc({
                    'movie-reveal-section': el('movie-reveal-section'),
                    'movie-reveal-winners': winners,
                }),
                utils: utils(),
            },
        )({ correct_movie: 'Grease', results: { winners: [{ name: 'Anna', bonus: 5, time: 0.42 }] } }, 'Anna');
        expect(winners.appended.at(-1).textContent).toBe(`Anna — +5 (${expected})`);
    });

    it('writes the speed champion card', () => {
        const content = el('round-stats-content');
        const u = utils();
        evaluate(
            declaration(readSource('player-reveal.js'), 'renderRoundStatsSheet'),
            'renderRoundStatsSheet',
            {
                document: doc({ 'round-stats-content': content }),
                state: {
                    lastRevealContext: { analytics: { speed_champion: { time: 0.42, names: ['Anna'] } } },
                },
                utils: u,
                escapeHtml: u.escapeHtml,
            },
        )();
        expect(content.innerHTML).toContain(`<div class="val">${expected}</div>`);
    });
});
