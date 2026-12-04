/**
 * #3722: steals must show on the TV standings row (design option 1).
 * Thief row: cyan chip "Stolen from <name>"; victim row: dashed chip
 * "Answer stolen by <name>"; rows without a steal render nothing extra.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

import { declaration, evaluate, locale, readSource } from './helpers/js-source.js';
import { doc, el, translator } from './helpers/mini-dom.js';

const __dirname = dirname(fileURLToPath(import.meta.url));
const DASHBOARD = readSource('dashboard.js');

global.window = global.window || {};
await import('../utils.js');
const U = global.window.BeatifyUtils;

function play(board, lang = 'en', isReveal = false) {
    const id = isReveal ? 'reveal-leaderboard' : 'dashboard-leaderboard';
    const fn = isReveal ? 'renderRevealLeaderboard' : 'renderLeaderboard';
    const container = el(id);
    let captured = null;
    evaluate(
        [
            declaration(DASHBOARD, 'buildLeaderboardRowHtml', 'dashboard.js'),
            declaration(DASHBOARD, fn, 'dashboard.js'),
        ],
        fn,
        {
            document: doc({ [id]: container }),
            utils: translator(locale(lang), { escapeHtml: U.escapeHtml }),
            _reconcileRows: (_t, rows) => { captured = rows; },
        },
    )(...(isReveal ? [board] : [board, null, id, false, false]));
    return captured;
}
const rowFor = (rows, name) => rows.find((r) => r.key === name).html;
const BOARD = [
    { rank: 1, name: 'Tom', score: 9, rank_change: 0 },
    { rank: 2, name: 'Anna', score: 8, rank_change: 0, was_stolen_by: ['Ben'] },
    { rank: 3, name: 'Ben', score: 7, rank_change: 0, stole_from: 'Anna', was_stolen_by: [] },
];

describe('#3722 steal badges on the TV', () => {
    it('hydrateLeaderboard carries stole_from and was_stolen_by', () => {
        const out = U.hydrateLeaderboard(
            [{ rank: 3, name: 'Anna', rank_change: 0 }, { rank: 4, name: 'Ben', rank_change: 0 }],
            [
                { name: 'Anna', score: 1, stole_from: null, was_stolen_by: ['Ben'] },
                { name: 'Ben', score: 2, stole_from: 'Anna', was_stolen_by: [] },
            ],
        );
        expect(out[0].was_stolen_by).toEqual(['Ben']);
        expect(out[1].stole_from).toBe('Anna');
    });

    it('thief row gets the cyan chip naming the victim', () => {
        const ben = rowFor(play(BOARD), 'Ben');
        expect(ben).toContain('steal-badge--thief');
        expect(ben).toContain('🥷 Stolen from Anna');
        expect(ben).not.toContain('steal-badge--victim');
    });

    it('victim row gets the dashed chip naming the thief(s)', () => {
        const anna = rowFor(play(BOARD), 'Anna');
        expect(anna).toContain('steal-badge--victim');
        expect(anna).toContain('🎯 Answer stolen by Ben');
        expect(anna).not.toContain('steal-badge--thief');
        const multi = rowFor(play([{ rank: 1, name: 'A', score: 1, was_stolen_by: ['Ben', 'Cy'] }]), 'A');
        expect(multi).toContain('Ben, Cy');
    });

    it('rows without a steal render exactly as before (no chip)', () => {
        const tom = rowFor(play(BOARD), 'Tom');
        expect(tom).not.toContain('steal-badge');
        const empty = rowFor(play([{ rank: 1, name: 'Z', score: 1, stole_from: null, was_stolen_by: [] }]), 'Z');
        expect(empty).not.toContain('steal-badge');
    });

    it('also shows in the reveal leaderboard and in German', () => {
        const ben = rowFor(play(BOARD, 'de', true), 'Ben');
        expect(ben).toContain('steal-badge--thief');
        expect(ben).toContain(U.escapeHtml(locale('de').steal.stolenFrom.replace('{name}', 'Anna')));
    });

    it('escapes player names', () => {
        const row = rowFor(play([{ rank: 1, name: 'X', score: 1, stole_from: '<b>x</b>' }]), 'X');
        expect(row).not.toContain('<b>x');
    });

    it('reuses existing i18n keys in every locale (no new strings)', () => {
        for (const l of ['en', 'de', 'es', 'fr', 'nl', 'it']) {
            const j = JSON.parse(readFileSync(join(__dirname, '..', '..', 'i18n', `${l}.json`), 'utf8'));
            expect(j.steal.stolenFrom, l).toContain('{name}');
            expect(j.steal.stolenBy, l).toContain('{name}');
        }
    });
});
