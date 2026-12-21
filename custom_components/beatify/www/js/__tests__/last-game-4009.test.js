/**
 * #4009: who won last time.
 *
 * The TV lobby shows one line about the last party game from the lobby
 * state's `last_game`, and the analytics page lists the last ten games from
 * the admin-only `/beatify/api/stats`. Both renders are run from the shipped
 * source (see helpers/js-source.js), with a translate stub that returns the
 * English locale.
 */
import { describe, it, expect } from 'vitest';
import { block, declaration, evaluate, locale, readSource } from './helpers/js-source.js';

const DASH = readSource('dashboard.js');
const ANALYTICS = readSource('analytics.js');
const DASH_HTML = readSource('../dashboard.html');
const ANALYTICS_HTML = readSource('../analytics.html');
const PLAYER_SOURCES = ['player-lobby.js', 'player-core.js', 'utils.js'].map((f) => readSource(f));
const LOCALES = ['en', 'de', 'es', 'fr', 'it', 'nl'];

const EN = locale('en');

function translate(key, params) {
    let value = key.split('.').reduce((o, k) => (o ? o[k] : undefined), EN);
    if (typeof value !== 'string') return key;
    for (const [k, v] of Object.entries(params || {})) value = value.replaceAll(`{${k}}`, v);
    return value;
}

const lastGameSegments = evaluate(
    [
        declaration(DASH, 'joinWinnerNames', 'dashboard.js'),
        declaration(DASH, 'lastGameWhen', 'dashboard.js'),
        declaration(DASH, 'lastGameSegments', 'dashboard.js'),
    ],
    'lastGameSegments',
);

const historyRows = evaluate(declaration(ANALYTICS, 'historyRows', 'analytics.js'), 'historyRows');

const NOW = new Date(2026, 11, 21, 19, 0); // Monday 21 Dec 2026, local time
const daysAgo = (n) => new Date(2026, 11, 21 - n, 20, 0).toISOString();

const text = (segments) => segments.map((s) => s.text).join('');

describe('TV lobby: the "Last time" line (#4009)', () => {
    it('names the winner, the points, the playlist and the weekday', () => {
        const seg = lastGameSegments(
            { winners: ['Lisa'], score: 142, playlist: '80s Hits', date: daysAgo(3) },
            translate,
            'en',
            NOW,
        );
        expect(text(seg)).toBe('🏆 Last time: Lisa won with 142 points · 80s Hits · Friday');
        expect(seg.find((s) => s.cls === 'last-game-name').text).toBe('Lisa');
        expect(seg.find((s) => s.cls === 'last-game-score').text).toBe('142');
    });

    it('shows both names on a tie', () => {
        const seg = lastGameSegments(
            { winners: ['Mia', 'Tom'], score: 96, playlist: 'Eurovision Winners', date: daysAgo(2) },
            translate,
            'en',
            NOW,
        );
        expect(text(seg)).toBe('🏆 Last time: Mia & Tom tied on 96 points · Eurovision Winners · Saturday');
    });

    it('says the date instead of the weekday a week or more back', () => {
        const seg = lastGameSegments(
            { winners: ['Lisa'], score: 142, playlist: '80s Hits', date: daysAgo(17) },
            translate,
            'de',
            NOW,
        );
        expect(text(seg)).toMatch(/· 04\.12\.?$/);
    });

    it('has no playlist part for a library game', () => {
        const seg = lastGameSegments(
            { winners: ['Lisa'], score: 142, playlist: null, date: daysAgo(1) },
            translate,
            'en',
            NOW,
        );
        expect(text(seg)).toBe('🏆 Last time: Lisa won with 142 points · Sunday');
    });

    it('says nothing without a last game', () => {
        expect(lastGameSegments(undefined, translate, 'en', NOW)).toBeNull();
        expect(lastGameSegments({ winners: [] }, translate, 'en', NOW)).toBeNull();
    });

    it('keeps a name as text, never markup', () => {
        const seg = lastGameSegments(
            { winners: ['<img src=x>'], score: 1, playlist: null, date: daysAgo(1) },
            translate,
            'en',
            NOW,
        );
        expect(seg.find((s) => s.cls === 'last-game-name').text).toBe('<img src=x>');
        expect(declaration(DASH, 'renderLastGameLine', 'dashboard.js')).not.toContain('innerHTML');
    });

    it('is rendered on the TV only, not on the phones', () => {
        expect(DASH_HTML).toContain('id="dashboard-last-game"');
        expect(DASH).toContain("renderLastGameLine(document.getElementById('dashboard-last-game'), data.last_game)");
        for (const src of PLAYER_SOURCES) expect(src).not.toContain('last_game');
    });

    it('has its strings in every locale', () => {
        for (const l of LOCALES) {
            const d = locale(l).dashboard;
            expect(d.lastGameWon, l).toContain('{name}');
            expect(d.lastGameWon, l).toContain('{score}');
            expect(d.lastGameTied, l).toContain('{names}');
            expect(d.lastGameTied, l).toContain('{score}');
        }
    });
});

describe('analytics page: "Last games" (#4009)', () => {
    const history = [
        { date: daysAgo(3), playlist: '80er-hits', playlist_name: '80s Hits', rounds: 10, player_count: 6, winner: 'Lisa', winner_score: 142 },
        { date: daysAgo(17), playlist: 'eurovision-winners', playlist_name: 'Eurovision Winners', rounds: 10, player_count: 4, winner: 'Mia, Tom', winner_score: 96 },
        { date: daysAgo(20), playlist: 'unknown', playlist_name: null, rounds: 1, player_count: 1, winner: 'Max', winner_score: 20, solo: true },
    ];

    it('one row per game, newest marked', () => {
        const rows = historyRows(history, translate, 'en');
        expect(rows).toHaveLength(3);
        expect(rows.map((r) => r.latest)).toEqual([true, false, false]);
        expect(rows[0]).toMatchObject({
            playlist: '80s Hits',
            meta: '6 players · 10 rounds',
            winner: 'Lisa',
            score: '142',
        });
    });

    it('a tie reads "Mia & Tom"', () => {
        expect(historyRows(history, translate, 'en')[1].winner).toBe('Mia & Tom');
    });

    it('a library game has no playlist, a solo game says "1 player"', () => {
        const row = historyRows(history, translate, 'en')[2];
        expect(row.playlist).toBe('');
        expect(row.meta).toBe('1 player · 1 round');
    });

    it('a game without a winner shows a dash and no score', () => {
        const [row] = historyRows([{ date: daysAgo(1), winner: 'Unknown', winner_score: 0 }], translate, 'en');
        expect(row.winner).toBe('–');
        expect(row.score).toBe('');
    });

    it('the date column carries day, month and weekday', () => {
        expect(historyRows(history, translate, 'de')[0].date).toBe('18.12. Fr');
    });

    it('reads the stats endpoint through the HA login and stays hidden without it', () => {
        expect(ANALYTICS_HTML).toMatch(/ha-auth\.js[\s\S]*analytics\.min\.js/);
        const load = block(ANALYTICS, 'async function loadGameHistory()', 'analytics.js');
        expect(load).toContain('BeatifyAuth.init({ requireAuth: false })');
        expect(load).toContain('BeatifyAuth.fetch(STATS_API_URL)');
        expect(ANALYTICS_HTML).toMatch(/id="history-section" [^>]*/);
        expect(ANALYTICS_HTML).toMatch(/class="section-collapsible hidden" id="history-section"/);
    });

    it('has its strings in every locale', () => {
        for (const l of LOCALES) {
            const a = locale(l).analyticsDashboard;
            expect(a.lastGames, l).toBeTypeOf('string');
            expect(a.lastGamesEmpty, l).toBeTypeOf('string');
            expect(a.lastGames, l).not.toBe(l === 'en' ? '' : EN.analyticsDashboard.lastGames);
        }
    });
});
