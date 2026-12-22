/**
 * #4001 — the TV reveal shows chart position, certification and awards.
 *
 * Since #3982 the phone shows up to three fact pills from `song.facts`; the TV
 * received the same frame and showed none of it. Design variant A: the same
 * pills, the same words, under the artist, built by the one shared
 * `buildFactPills` (utils.js) so the TV and the phone cannot drift apart.
 */
import { describe, it, expect } from 'vitest';
import { declaration, evaluate, locale, readSource } from './helpers/js-source.js';
import { doc, el, translator } from './helpers/mini-dom.js';

const DASHBOARD = readSource('dashboard.js');
const UTILS = readSource('utils.js');
const PLAYER = readSource('player-reveal.js');
const HTML = readSource('../dashboard.html');
const CSS = readSource('../css/dashboard.css');

function sharedBuilder(lang) {
    const tr = translator(locale(lang));
    return evaluate(
        [
            declaration(UTILS, 'escapeHtml', 'utils.js'),
            declaration(UTILS, 'FACT_CERT_KEYS', 'utils.js'),
            declaration(UTILS, 'FACT_CERT_FALLBACK', 'utils.js'),
            declaration(UTILS, 'buildFactPills', 'utils.js'),
        ],
        'buildFactPills',
        { t: tr.t },
    );
}

function renderTv(song, lang = 'de') {
    const row = el('reveal-song-facts');
    const root = el('dashboard-reveal');
    const fn = evaluate([declaration(DASHBOARD, 'renderRevealSongFacts')], 'renderRevealSongFacts', {
        document: doc({ 'reveal-song-facts': row, 'dashboard-reveal': root }),
        utils: { buildFactPills: sharedBuilder(lang) },
    });
    fn(song);
    return { row, root };
}

const text = (html) => html.replace(/<[^>]+>/g, '');
const FACTS = {
    chart: { pos: 1, countries: ['US'] },
    cert: { level: 'platinum', count: 2, country: 'UK' },
    awards: 3,
};

describe('#4001 fact pills on the TV reveal', () => {
    it('shows the phone pills with the phone words, in order', () => {
        const { row, root } = renderTv({ facts: FACTS });
        const pills = row.innerHTML.match(/<span class="song-fact">.*?<\/span>/g);
        expect(pills.map(text)).toEqual(['Nr. 1 USA', '2\u00d7 Platin UK', '3 Preise']);
        expect(row.classList.contains('hidden')).toBe(false);
        expect(root.classList.contains('reveal-has-song-facts')).toBe(true);
    });

    it('leaves no row without facts and clears the previous song', () => {
        const r = renderTv({ facts: FACTS });
        const fn = evaluate([declaration(DASHBOARD, 'renderRevealSongFacts')], 'renderRevealSongFacts', {
            document: doc({ 'reveal-song-facts': r.row, 'dashboard-reveal': r.root }),
            utils: { buildFactPills: sharedBuilder('de') },
        });
        fn({});
        expect(r.row.innerHTML).toBe('');
        expect(r.row.classList.contains('hidden')).toBe(true);
        expect(r.root.classList.contains('reveal-has-song-facts')).toBe(false);
        fn(null);
        expect(r.row.innerHTML).toBe('');
    });

    it('drops only the pill whose fact is missing', () => {
        const { row } = renderTv({ facts: { awards: 1 } }, 'en');
        expect(text(row.innerHTML)).toBe('1 award');
    });

    it('uses the one builder the phone uses', () => {
        expect(DASHBOARD).toMatch(/utils\.buildFactPills\(song && song\.facts\)/);
        expect(PLAYER).toMatch(/utils\.buildFactPills\(song && song\.facts\)/);
        expect(PLAYER).not.toMatch(/\nfunction buildFactPills\(/);
        expect(UTILS).toMatch(/buildFactPills: buildFactPills/);
        expect(DASHBOARD).toMatch(/renderRevealSongFacts\(song\);/);
    });

    it('sits under the artist, neutral, and gives the fun fact one line', () => {
        const artist = HTML.indexOf('id="reveal-artist"');
        const row = HTML.indexOf('id="reveal-song-facts"');
        expect(row).toBeGreaterThan(artist);
        expect(row).toBeLessThan(HTML.indexOf('id="song-difficulty"'));
        const block = CSS.match(/#dashboard-reveal \.reveal-song-facts \.song-fact \{[^}]*\}/)[0];
        expect(block).toMatch(/font-size: 22px/);
        expect(block).toMatch(/color: var\(--color-text-neon-muted\)/);
        expect(block).not.toMatch(/accent|fbbf24|gold/i);
        expect(CSS).toMatch(/\.reveal-axis-mode\.reveal-has-song-facts \.reveal-song-info \.dashboard-fun-fact \.fun-fact-text \{\s*-webkit-line-clamp: 1;/);
    });
});
