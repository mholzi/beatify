/**
 * #4167 — host and TV showed the round points without the streak bonus while
 * the phone (and the leaderboard) used the total.
 */
import { describe, it, expect, beforeEach, afterEach } from 'vitest';
import { renderAdminResultCards } from '../admin/sections/render-helpers.js';
import { declaration, evaluate, readSource, totalPoints } from './helpers/js-source.js';
import { doc, el } from './helpers/mini-dom.js';

const STREAK = { name: 'Streak', guess: 1998, years_off: 1, round_score: 25, streak_bonus: 10 };
const PLAIN = { name: 'Plain', guess: 1999, years_off: 0, round_score: 30, streak_bonus: 0 };

function tvList(players) {
    const list = el('l');
    const computeTotalPoints = totalPoints();
    const render = evaluate([declaration(readSource('dashboard.js'), 'renderTopGuesses')], 'renderTopGuesses', {
        document: doc({ 'reveal-top-guesses-list': list }),
        utils: {
            escapeHtml: (s) => String(s),
            competitionRanks: evaluate([declaration(readSource('utils.js'), 'competitionRanks')], 'competitionRanks'),
            computeTotalPoints,
        },
    });
    render(players, false);
    return list.innerHTML;
}

describe('#4167 round total on the host and the TV', () => {
    let container;

    beforeEach(() => {
        container = { innerHTML: '' };
        globalThis.window = { BeatifyUtils: { escapeHtml: (s) => String(s), computeTotalPoints: totalPoints() } };
        globalThis.BeatifyI18n = { t: (k) => k };
        globalThis.document = { getElementById: () => container };
    });

    afterEach(() => {
        delete globalThis.window;
        delete globalThis.BeatifyI18n;
        delete globalThis.document;
    });

    it('host "All Guesses" adds the streak bonus and ranks by the total', () => {
        renderAdminResultCards([PLAIN, STREAK], false, 1999);
        const html = container.innerHTML;
        expect(html).toContain('+35');
        expect(html).toContain('+30');
        expect(html.indexOf('Streak')).toBeLessThan(html.indexOf('Plain'));
    });

    it('TV "Top Guesses" adds the streak bonus and ranks by the total', () => {
        const html = tvList([PLAIN, STREAK]);
        expect(html).toContain('+35');
        expect(html).toContain('+30');
        expect(html.indexOf('Streak')).toBeLessThan(html.indexOf('Plain'));
    });

    it('without a bonus the figure is the round score', () => {
        expect(tvList([PLAIN])).toContain('+30');
    });
});

describe('#4167 phone guess line', () => {
    it('labels the dot with the round total', () => {
        const src = readSource('player-reveal.js');
        const computeTotalPoints = totalPoints();
        const render = evaluate(
            ['layoutPlayerDotAxis', 'playerAxisInitials', 'renderPlayerDotAxis']
                .map((name) => declaration(src, name, 'player-reveal.js')),
            'renderPlayerDotAxis',
            { computeTotalPoints, escapeHtml: (s) => String(s), utils: { t: (k) => k } },
        );
        const guess = { name: 'Streak', guess: 1998, years_off: 1, round_score: 25 };
        expect(render([guess], 1999, 'Streak', [STREAK])).toContain('+35');
    });
});
