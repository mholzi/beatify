/**
 * #3902 (KISS 2A): the reveal screen, tidied up without tabs.
 *
 * After the reel a guest wants three things: how close was I, how many
 * points, where do I stand. The reveal used to stack up to six framed cards
 * with emoji heads under that, with the own standing in the sixth. Option A
 * removes and regroups what is there: no new element, no new copy.
 *
 *  - "Top Guesses This Round" goes: guess and round points already ride in
 *    each standings row (renderRevealStandings).
 *  - The second ⓘ (round stats, in the header) goes.
 *  - The bet / streak chips join the result line in the score row, and the
 *    "You earned" label goes.
 *  - Standings come straight after the result; the song sections follow.
 *  - Sections lose their card frame and emoji head (eyebrow labels instead).
 *  - "Wrong year?" moves into the points sheet behind the remaining ⓘ.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const __dirname = dirname(fileURLToPath(import.meta.url));
const WWW = join(__dirname, '..', '..');
const HTML = readFileSync(join(WWW, 'player.html'), 'utf8');
const CSS = readFileSync(join(WWW, 'css', 'styles.css'), 'utf8');
const REVEAL_JS = readFileSync(join(WWW, 'js', 'player-reveal.js'), 'utf8');

/** The markup of the element with this id, up to its matching close tag. */
function block(id, tag = 'div') {
    const start = HTML.indexOf(`id="${id}"`);
    expect(start, `#${id} missing`).toBeGreaterThan(-1);
    const open = HTML.lastIndexOf(`<${tag}`, start);
    let depth = 0;
    const re = new RegExp(`<${tag}\\b|</${tag}>`, 'g');
    re.lastIndex = open;
    let m;
    while ((m = re.exec(HTML))) {
        depth += m[0].startsWith('</') ? -1 : 1;
        if (depth === 0) return HTML.slice(open, m.index + m[0].length);
    }
    throw new Error(`unclosed #${id}`);
}

const REVEAL = block('reveal-view');

describe('#3902 what the reveal no longer has', () => {
    it('drops the Top Guesses card and its renderer', () => {
        expect(HTML).not.toContain('id="reveal-whogot"');
        expect(REVEAL_JS).not.toContain('function renderRoundWinners');
    });

    it('drops the round-stats ⓘ from the header, keeping one ⓘ', () => {
        expect(HTML).not.toContain('id="round-stats-btn"');
        expect(REVEAL.match(/class="info-btn"/g)).toHaveLength(1);
        expect(REVEAL).toContain('id="points-breakdown-btn"');
    });

    it('drops the emoji heads and the "You earned" label', () => {
        expect(REVEAL).not.toContain('section-icon');
        expect(REVEAL).not.toContain('reveal.duel.youEarned');
    });

    it('takes the card frame off the reveal sections', () => {
        const rule = CSS.slice(CSS.indexOf('#reveal-view .card-section,\n#reveal-view .card-section:hover {'));
        const body = rule.slice(rule.indexOf('{'), rule.indexOf('}'));
        expect(body).toContain('background: none');
        expect(body).toContain('border: 0');
    });
});

describe('#3902 what moved', () => {
    it('puts the bet / streak chips on the result line', () => {
        const scoreRow = REVEAL.slice(REVEAL.indexOf('<div class="score-row">'));
        const left = scoreRow.slice(0, scoreRow.indexOf('class="score-row-right"'));
        expect(left).toContain('id="score-row-subtitle"');
        expect(left).toContain('id="reveal-chip-row"');
    });

    it('puts the standings straight after the result, before the song sections', () => {
        const at = (id) => REVEAL.indexOf(`id="${id}"`);
        expect(at('reveal-leaderboard')).toBeGreaterThan(at('points-breakdown-btn'));
        for (const id of ['movie-reveal-section', 'fun-fact-container', 'collection-section']) {
            expect(at('reveal-leaderboard')).toBeLessThan(at(id));
        }
        // The Title & Artist vote stays above them: it must not get buried.
        expect(at('ta-reveal-section')).toBeLessThan(at('reveal-leaderboard'));
    });

    it('keeps the standings on beat three', () => {
        expect(HTML).toMatch(/id="reveal-leaderboard"[^>]*data-stage="3"/);
    });

    it('moves "Wrong year?" into the points sheet, ids unchanged', () => {
        expect(REVEAL).not.toContain('reveal-report-row');
        const sheet = block('points-breakdown-sheet');
        for (const id of ['reveal-report-btn', 'reveal-report-confirm', 'reveal-report-send-btn']) {
            expect(sheet).toContain(`id="${id}"`);
        }
        expect(sheet).toContain('class="reveal-report-row"');
    });
});
