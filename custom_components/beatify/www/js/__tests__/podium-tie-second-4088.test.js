/**
 * #4088: TV end podium, a tie for second is drawn as a tie. The rank-2 player
 * on stand 3 stands as high as the one on stand 2.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { declaration, evaluate, readSource, WWW_DIR } from './helpers/js-source.js';
import { doc, el } from './helpers/mini-dom.js';
const DASHBOARD = readSource('dashboard.js');
const CSS = readFileSync(join(WWW_DIR, 'css', 'dashboard.css'), 'utf8');

// #2835: renderEndView picks its stands through BeatifyUtils.podiumStands.
global.window = global.window || {};
await import('../utils.js');
const U = global.window.BeatifyUtils;

/** The three podium slots plus the elements around them, as one document. */
function endScreen() {
    const places = {};
    const elements = {};
    [1, 2, 3].forEach((place) => {
        const placeEl = el(`podium-place-${place}`);
        places[place] = placeEl;
        const under = { selector: '.podium-place', node: placeEl };
        for (const part of ['name', 'score', 'avatar']) {
            elements[`end-podium-${place}-${part}`] = el(
                `end-podium-${place}-${part}`,
                { closest: under },
            );
        }
    });
    elements['end-meta-rounds'] = el('end-meta-rounds');
    elements['end-meta-players'] = el('end-meta-players');
    elements['end-leaderboard'] = el('end-leaderboard');
    return { places, elements, document: doc(elements) };
}

/** Run the shipped `renderEndView` and report what the podium ended up as. */
function renderEnd(leaderboard, { screen = endScreen(), ...extra } = {}) {
    const noop = () => {};
    evaluate(['var endConfettiPlayedFor = null;', declaration(DASHBOARD, 'renderEndView', 'dashboard.js')], 'renderEndView', {
        document: screen.document,
        utils: { ...U, escapeHtml: (s) => String(s) },
        _motionGate: null,
        renderSuddenDeathLastStanding: noop,
        // #2563: the closing moment is a prologue over this screen; these
        // cases are about what the screen itself renders, so it stays off.
        playClosingMoment: () => false,
        renderStatsComparison: noop,
        renderSuperlatives: noop,
        renderHighlights: noop,
        renderEndNextStep: noop,
        playEndNextStep: noop,
        triggerConfetti: noop,
        endAvatarGradient: () => 'linear-gradient(#000,#fff)',
    })({ leaderboard, ...extra });

    const hidden = [1, 2, 3].filter((p) =>
        screen.places[p].classList.contains('podium-place--empty'));
    return { ...screen, hidden };
}

const second = (out) => [1, 2, 3].filter((p) => out.places[p].classList.contains('podium-place--second'));

describe('#4088: players tied for second share the second-place stand', () => {
    it('marks both tied #2 players, not just stand 2', () => {
        const out = renderEnd([
            { rank: 1, name: 'QA-Nova', score: 570 },
            { rank: 2, name: 'QA-Birk', score: 285 },
            { rank: 2, name: 'QA-Pia', score: 285 },
        ]);
        expect(second(out)).toEqual([2, 3]);
    });

    it('clears the mark when the next game has no tie', () => {
        const screen = endScreen();
        renderEnd([
            { rank: 1, name: 'A', score: 100 },
            { rank: 2, name: 'B', score: 90 },
            { rank: 2, name: 'C', score: 90 },
        ], { screen });
        const out = renderEnd([
            { rank: 1, name: 'A', score: 100 },
            { rank: 2, name: 'B', score: 90 },
            { rank: 3, name: 'C', score: 80 },
        ], { screen });
        expect(second(out)).toEqual([2]);
    });

    it('levels the stand in the normal and in the dense layout', () => {
        expect(CSS).toMatch(/\.end-stage-layout \.podium-place\.podium-place--second \.podium-stand \{\s*height: calc\(7\.5 \* var\(--u\)\);/);
        expect(CSS).toMatch(/:has\(\.end-rest--dense\) \.podium-place\.podium-place--second \.podium-stand \{ height: calc\(5\.5 \* var\(--u\)\); \}/);
    });
});
