/**
 * #4296 — a negative round total must not be shown in the gain colour.
 * Positive is unchanged, zero is neutral, negative is red.
 */
import { describe, it, expect } from 'vitest';
import { declaration, evaluate, readSource, totalPoints } from './helpers/js-source.js';
import { doc, el } from './helpers/mini-dom.js';

const PHONE = readSource('player-reveal.js');
const PENALTY_ONLY = { name: 'Ben', years_off: 30, guess: 1960, artist_penalty: 2 };
const ZERO = { name: 'Zed', years_off: 30, guess: 1960 };
const GAIN = { name: 'Ann', years_off: 0, guess: 1990, round_score: 10 };

const t = (key) => key;

function scoreRow(player) {
    const pts = el('reveal-total-pts');
    const render = evaluate([declaration(PHONE, 'renderScoreRow', 'player-reveal.js')], 'renderScoreRow', {
        document: doc({ 'reveal-total-pts': pts }),
        utils: { t },
        computeTotalPoints: totalPoints(),
        formatRoundPoints: evaluate([declaration(PHONE, 'formatRoundPoints', 'player-reveal.js')], 'formatRoundPoints'),
    });
    render(player, {});
    return pts;
}

function breakdown(player) {
    const content = { innerHTML: '' };
    const render = evaluate(
        ['artistPenaltyBreakdownRow', 'renderPointsBreakdown'].map((n) => declaration(PHONE, n, 'player-reveal.js')),
        'renderPointsBreakdown',
        {
            document: { getElementById: () => content },
            state: { lastRevealContext: { player } },
            utils: { t },
            computeTotalPoints: totalPoints(),
            formatRoundPoints: (n) => (n >= 0 ? '+' : '') + n,
            escapeHtml: (s) => String(s),
        },
    );
    render();
    return content.innerHTML;
}

function tv(player) {
    const list = el('l');
    const render = evaluate([declaration(readSource('dashboard.js'), 'renderTopGuesses')], 'renderTopGuesses', {
        document: doc({ 'reveal-top-guesses-list': list }),
        utils: {
            escapeHtml: (s) => String(s),
            competitionRanks: (arr) => arr.map((_, i) => i + 1),
            computeTotalPoints: totalPoints(),
        },
    });
    render([player], false);
    return list.innerHTML;
}

describe('#4296 colour of the round total', () => {
    it('phone "You earned" marks a loss, a zero and leaves a gain alone', () => {
        const loss = scoreRow(PENALTY_ONLY);
        expect(loss.textContent).toBe('-2');
        expect(loss.classList.contains('is-negative')).toBe(true);
        expect(scoreRow(ZERO).classList.contains('is-zero')).toBe(true);
        const gain = scoreRow(GAIN);
        expect(gain.classList.contains('is-negative')).toBe(false);
        expect(gain.classList.contains('is-zero')).toBe(false);
    });

    it('breakdown total, with and without a year guess', () => {
        expect(breakdown(PENALTY_ONLY)).toContain('breakdown-total breakdown-total--negative');
        expect(breakdown({ missed_round: true, artist_penalty: 2 })).toContain('breakdown-total--negative');
        expect(breakdown(ZERO)).toContain('breakdown-total breakdown-total--zero');
        expect(breakdown(GAIN)).toContain('<div class="breakdown-total">');
    });

    it('TV "Top Guesses"', () => {
        expect(tv(PENALTY_ONLY)).toContain('top-guess-points is-negative">-2');
        expect(tv(ZERO)).toContain('top-guess-points is-zero">+0');
        expect(tv(GAIN)).toContain('top-guess-points">+10');
    });
});
