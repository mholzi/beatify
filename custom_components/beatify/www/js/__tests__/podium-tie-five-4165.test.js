/**
 * #4165 — TV end podium: with more joint winners than stands, the 4th and 5th
 * were small chips without a crown, while phone (#4135) and admin (#4144) drew
 * a winner card for every one of them.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { declaration, evaluate, readSource, WWW_DIR } from './helpers/js-source.js';
import { doc, el } from './helpers/mini-dom.js';
const DASHBOARD = readSource('dashboard.js');
const CSS = readFileSync(join(WWW_DIR, 'css', 'dashboard.css'), 'utf8');

global.window = global.window || {};
await import('../utils.js');
const U = global.window.BeatifyUtils;

/** A podium element that records the cards inserted into it. */
function podiumNode() {
    const node = el('podium');
    node.cards = [];
    node.insertAdjacentHTML = (_where, html) => {
        html.split(/(?=<div class="podium-place )/).forEach((markup) => {
            const name = el('name');
            name.textContent = /<div class="podium-name">([^<]*)</.exec(markup)[1];
            const card = el('card', { children: { '.podium-name': name } });
            card.markup = markup;
            card.remove = () => { node.cards.splice(node.cards.indexOf(card), 1); };
            node.cards.push(card);
        });
    };
    node.querySelectorAll = () => node.cards.slice();
    return node;
}

function endScreen() {
    const elements = {
        'end-leaderboard': el('end-leaderboard'),
        '#dashboard-end .dashboard-podium': podiumNode(),
    };
    return { elements, document: doc(elements) };
}

function renderEnd(leaderboard, screen = endScreen()) {
    const noop = () => {};
    evaluate(['var endConfettiPlayedFor = null;', declaration(DASHBOARD, 'renderEndView', 'dashboard.js')], 'renderEndView', {
        document: screen.document,
        utils: { ...U, t: () => 'PTS', escapeHtml: (s) => String(s) },
        _motionGate: null,
        renderSuddenDeathLastStanding: noop,
        playClosingMoment: () => false,
        renderStatsComparison: noop,
        renderSuperlatives: noop,
        renderHighlights: noop,
        renderEndNextStep: noop,
        playEndNextStep: noop,
        triggerConfetti: noop,
        endAvatarGradient: () => 'linear-gradient(#000,#fff)',
    })({ leaderboard });
    return {
        screen,
        podium: screen.elements['#dashboard-end .dashboard-podium'],
        chips: screen.elements['end-leaderboard'],
    };
}

const winners = (...names) => names.map((name) => ({ rank: 1, name, score: 50 }));
const FIVE = winners('Ann', 'Ben', 'Cat', 'Maximiliane-Sophie', 'Sebastian Schneider');

describe('#4165 — every joint winner gets a winner card on the TV', () => {
    it('draws the 4th and 5th joint winner as cards with a crown, not as chips', () => {
        const { podium, chips } = renderEnd([...FIVE, { rank: 6, name: 'Zed', score: 0 }]);
        expect(podium.cards).toHaveLength(2);
        for (const card of podium.cards) {
            expect(card.markup).toContain('podium-place--first');
            expect(card.markup).toContain('podium-crown');
        }
        expect(podium.cards[0].markup).toContain('Maximiliane-Sophie');
        expect(podium.cards[1].markup).toContain('Sebastian Schneider');
        const { style } = podium.cards[0].querySelector('.podium-name');
        expect([style['--name-len'], style['--word-len']].map(Number)).toEqual([18, 12]);
        expect(Number(podium.style['--winner-cols'])).toBe(5);
        expect(chips.innerHTML).toContain('Zed');
        expect(chips.innerHTML).not.toContain('Sophie');
    });

    it('does not add cards twice on a repeated END frame, and drops them next game', () => {
        const { screen } = renderEnd(FIVE);
        expect(renderEnd(FIVE, screen).podium.cards).toHaveLength(2);
        expect(renderEnd(winners('Ann'), screen).podium.cards).toHaveLength(0);
    });

    it('wraps into two rows beyond six winners', () => {
        const { podium } = renderEnd(winners('A', 'B', 'C', 'D', 'E', 'F', 'G', 'H'));
        expect(Number(podium.style['--winner-cols'])).toBe(4);
    });

    it('adds no card for three joint winners or ties below third place', () => {
        expect(renderEnd(winners('A', 'B', 'C')).podium.cards).toHaveLength(0);
        const { podium, chips } = renderEnd([
            { rank: 1, name: 'A', score: 9 },
            { rank: 2, name: 'B', score: 5 },
            { rank: 3, name: 'C', score: 4 },
            { rank: 4, name: 'D', score: 3 },
        ]);
        expect(podium.cards).toHaveLength(0);
        expect(chips.innerHTML).toContain('>D<');
    });

    it('#4209: draws a third player tied for second as a second-place card', () => {
        const { podium, chips } = renderEnd([
            { rank: 1, name: 'Bartholomew', score: 205 },
            { rank: 2, name: 'Host Harry', score: 0 },
            { rank: 2, name: 'Maximiliane', score: 0 },
            { rank: 2, name: 'Zoe', score: 0 },
        ]);
        expect(podium.cards).toHaveLength(1);
        expect(podium.cards[0].markup).toContain('podium-place--second');
        expect(podium.cards[0].markup).not.toContain('podium-place--first');
        expect(podium.cards[0].markup).toContain('Zoe');
        expect(Number(podium.style['--winner-cols'])).toBe(4);
        expect(chips.innerHTML).not.toContain('Zoe');
    });

    it('#4209: draws a tie for third as a card without first or second styling', () => {
        const { podium } = renderEnd([
            { rank: 1, name: 'A', score: 9 },
            { rank: 2, name: 'B', score: 5 },
            { rank: 3, name: 'C', score: 4 },
            { rank: 3, name: 'D', score: 4 },
        ]);
        expect(podium.cards).toHaveLength(1);
        expect(podium.cards[0].markup).toContain('class="podium-place podium-3 podium-extra">');
    });

    it('gives the cards equal columns', () => {
        expect(CSS).toMatch(/\.dashboard-podium:has\(> \.podium-extra\) \{\s*grid-template-columns: repeat\(var\(--winner-cols, 4\), minmax\(0, 1fr\)\);/);
    });
});
