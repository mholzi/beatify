/**
 * #4177 — the TV end-screen chart summed `round_scores`, which carry no bonuses,
 * so its lines ended below the leaderboard score.
 */
import { describe, it, expect } from 'vitest';
import { declaration, evaluate, readSource } from './helpers/js-source.js';

const findClosingMoment = evaluate(
    [declaration(readSource('dashboard.js'), 'findClosingMoment')],
    'findClosingMoment',
);

describe('#4177 closing-moment chart includes bonuses', () => {
    it('ends each line at the leaderboard score', () => {
        const moment = findClosingMoment([
            // 3rd round carries a +20 streak bonus.
            { name: 'Streak', rank: 1, score: 50, round_scores: [10, 10, 10], round_totals: [10, 10, 30] },
            { name: 'Plain', rank: 2, score: 40, round_scores: [20, 15, 5], round_totals: [20, 15, 5] },
        ]);
        expect(moment.winner.cum.at(-1)).toBe(50);
        expect(moment.loser.cum.at(-1)).toBe(40);
        expect(moment.round).toBe(3);
    });
});
