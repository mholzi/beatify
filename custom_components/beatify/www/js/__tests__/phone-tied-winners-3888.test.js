/**
 * #3888 — phone game-over screen: a tie for first is drawn as a tie. Every
 * rank-1 player gets the winner hero card (`podium-place--first`), whichever
 * stand they were placed on; lower ranks never do. Same rule as the TV (#3862).
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { declaration, evaluate, readSource, WWW_DIR } from './helpers/js-source.js';
import { doc, el } from './helpers/mini-dom.js';

global.window = global.window || {};
await import('../utils.js');
const U = global.window.BeatifyUtils;
const CSS = readFileSync(join(WWW_DIR, 'css', 'styles.css'), 'utf8');
const noop = () => {};

function render(leaderboard, slots = {}) {
    const elements = {};
    [1, 2, 3].forEach((place) => {
        slots[place] = slots[place] || el(`slot-${place}`, {
            children: { '.podium-stand': el('s'), '.podium-medal': el('m') },
        });
        elements[`.podium-place.podium-${place}`] = slots[place];
        for (const part of ['name', 'score']) elements[`podium-${place}-${part}`] = el(`podium-${place}-${part}`);
    });
    elements['final-leaderboard-list'] = el('final-leaderboard-list');
    evaluate(['var endEffectsPlayedFor = null;', declaration(readSource('player-end.js'), 'endGameKey', 'player-end.js'), declaration(readSource('player-end.js'), 'renderTiedPodiumCards', 'player-end.js'), declaration(readSource('player-end.js'), 'updateEndView', 'player-end.js')], 'updateEndView', {
        window: { scrollTo: noop },
        document: doc(elements),
        state: { playerName: 'nobody' },
        utils: { ...U, t: (key, fallback) => (typeof fallback === 'string' ? fallback : key) },
        escapeHtml: (s) => String(s),
        renderSuperlatives: noop,
        renderHighlights: noop,
        renderShareTab: noop,
        renderGuestWaiting: noop,
        hostNameOf: () => null,
        triggerConfetti: noop,
    })({ leaderboard });
    return slots;
}
const first = (slots) => [1, 2, 3].filter((p) => slots[p].classList.contains('podium-place--first'));

describe('#3888 — joint winners on the phone podium', () => {
    it('marks both tied #1 players', () => {
        expect(first(render([
            { rank: 1, name: 'QA-A', score: 185 },
            { rank: 1, name: 'QA-B', score: 185 },
            { rank: 3, name: 'QA-Phone', score: 15 },
        ]))).toEqual([1, 2]);
    });
    it('marks only the winner without a tie', () => {
        expect(first(render([
            { rank: 1, name: 'A', score: 30 },
            { rank: 2, name: 'B', score: 20 },
            { rank: 3, name: 'C', score: 10 },
        ]))).toEqual([1]);
    });
    it('does not mark a tie for second', () => {
        expect(first(render([
            { rank: 1, name: 'A', score: 30 },
            { rank: 2, name: 'B', score: 20 },
            { rank: 2, name: 'C', score: 20 },
        ]))).toEqual([1]);
    });
    it('marks all three in a three-way tie and clears the mark for the next game', () => {
        const slots = render([
            { rank: 1, name: 'A', score: 10 },
            { rank: 1, name: 'B', score: 10 },
            { rank: 1, name: 'C', score: 10 },
        ]);
        expect(first(slots)).toEqual([1, 2, 3]);
        render([{ rank: 1, name: 'A', score: 10 }, { rank: 2, name: 'B', score: 5 }], slots);
        expect(first(slots)).toEqual([1]);
    });
    it('the stylesheet gives a first-place stand 2/3 the hero card', () => {
        expect(CSS).toMatch(/\.podium-place\.podium-place--first\.podium-2,/);
        expect(CSS).toMatch(/\.podium:has\(> \.podium-2\.podium-place--first\)/);
    });
});
