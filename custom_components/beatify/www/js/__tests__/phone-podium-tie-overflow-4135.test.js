/**
 * #4135 — phone game-over screen: three players tied for second, only two stands
 * left. Every player ranked 1-3 must be on the podium, the extra ones as
 * `.podium-extra` cards.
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

/** `.podium`, keeping the HTML of the cards added behind the three stands. */
function podiumEl() {
    const node = el('podium');
    let cards = [];
    node.insertAdjacentHTML = (_where, html) => {
        html.split(/(?=<div class="podium-place )/).forEach((card) => {
            cards.push({ html: card, remove() { cards = cards.filter((c) => c !== this); } });
        });
    };
    node.querySelectorAll = () => cards.slice();
    node.extra = () => cards.map((c) => c.html);
    return node;
}

function render(leaderboard, podium = podiumEl()) {
    const source = readSource('player-end.js');
    evaluate([declaration(source, 'renderTiedPodiumCards', 'player-end.js')], 'renderTiedPodiumCards', {
        document: doc({ '.podium': podium }),
        utils: U,
        escapeHtml: (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;'),
    })(U.podiumStands(leaderboard).rest);
    return podium;
}
const names = (podium) => podium.extra().map((h) => /podium-name"[^>]*>([^<]*)</.exec(h)[1]);

const TIE_FOR_SECOND = [
    { rank: 1, name: 'Maximiliane', score: 5 },
    { rank: 2, name: 'Anna-Katharina', score: 0 },
    { rank: 2, name: 'Bartholomew', score: 0 },
    { rank: 2, name: 'Christopher', score: 0 },
];

describe('#4135 — ties larger than the free podium places', () => {
    it('gives the third player tied for second a card of their own', () => {
        const podium = render(TIE_FOR_SECOND);
        expect(names(podium)).toEqual(['Christopher']);
        expect(podium.extra()[0]).toContain('--name-len: 11');
        expect(podium.extra()[0]).toContain('🥈');
        expect(podium.extra()[0]).not.toContain('podium-place--first');
    });

    it('draws a fourth joint winner as a winner', () => {
        const podium = render(['A', 'B', 'C', 'D'].map((name) => ({ rank: 1, name, score: 9 })));
        expect(names(podium)).toEqual(['D']);
        expect(podium.extra()[0]).toContain('podium-place--first');
    });

    it('adds nothing for ranks below third and escapes names', () => {
        expect(names(render([...TIE_FOR_SECOND.slice(0, 3), { rank: 4, name: 'X', score: 0 }]))).toEqual([]);
        expect(names(render([...TIE_FOR_SECOND.slice(0, 3), { rank: 2, name: '<b>&', score: 0 }])))
            .toEqual(['&lt;b>&amp;']);
    });

    it('does not pile up cards on a repeated frame or keep them for the next game', () => {
        const podium = render(TIE_FOR_SECOND);
        render(TIE_FOR_SECOND, podium);
        expect(names(podium)).toEqual(['Christopher']);
        render(TIE_FOR_SECOND.slice(0, 3), podium);
        expect(names(podium)).toEqual([]);
    });

    it('is wired into the end view and leaves the named grid areas', () => {
        expect(readSource('player-end.js')).toContain('renderTiedPodiumCards(podium.rest, ties);');
        expect(CSS).toMatch(/\.podium-place\.podium-3\.podium-extra \{\s*grid-area: auto;/);
    });
});
