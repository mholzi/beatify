/**
 * #4031: the TV song card was a fixed 350 px and cut its own content off at
 * the top and bottom once chips, cover hint or pills joined the title.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';

const read = (rel) => readFileSync(new URL(rel, import.meta.url), 'utf8');
const CSS = read('../../css/dashboard.css').replace(/\/\*[\s\S]*?\*\//g, '');
const JS = read('../dashboard.js');

function rule(selector) {
    const at = CSS.indexOf(selector + ' {');
    expect(at, selector).toBeGreaterThan(-1);
    return CSS.slice(at, CSS.indexOf('}', at));
}

describe('#4031 TV reveal song card', () => {
    it('grows past 350 px instead of clipping', () => {
        const stage = rule('#dashboard-reveal.reveal-axis-mode .reveal-broadcast .reveal-stage');
        expect(stage).toMatch(/min-height:\s*350px/);
        expect(stage).not.toMatch(/(^|[^-])height:\s*350px/);
        expect(stage).toMatch(/grid-template-rows:\s*auto/);
    });

    it('keeps the standings from setting the row height', () => {
        expect(CSS).toMatch(/reveal-axis-mode \.reveal-standings-card \{ contain: size; \}/);
    });

    it('places difficulty, chips and pills under the artist', () => {
        const r = rule('#dashboard-reveal.reveal-axis-mode .reveal-song-info > :is(.song-difficulty, .reveal-artist-challenge, .reveal-song-facts)');
        expect(r).toMatch(/order:\s*2/);
    });

    it('draws the difficulty row before the axis measures the band', () => {
        expect(JS.indexOf('renderSongDifficulty(data.song_difficulty)'))
            .toBeLessThan(JS.indexOf('renderGuessAxis(data, axisMode);'));
    });
});
