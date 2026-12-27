/**
 * #4145 — TV end podium: with joint winners each stand is a narrow column and
 * names of 10 to 15 characters were cut ("Bartholom…"). A joint winner's name
 * now shrinks, then wraps at spaces and hyphens. There is no layout engine
 * here, so the lengths renderEndView hands to the stylesheet and the rule that
 * reads them are pinned.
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

const vars = (out, place) => {
    const { style } = out.elements[`end-podium-${place}-name`];
    return [style['--name-len'], style['--word-len']].map(Number);
};

describe('#4145 — joint winners on the TV keep their whole name', () => {
    it('tells the stylesheet the name length and the longest unwrappable part', () => {
        const out = renderEnd([
            { rank: 1, name: 'Bartholomew', score: 0 },
            { rank: 1, name: 'Anna-Katharina', score: 0 },
            { rank: 1, name: 'Mary Jane W', score: 0 },
        ]);
        expect(vars(out, 1)).toEqual([11, 11]);
        expect(vars(out, 2)).toEqual([14, 9]); // "Anna-" | "Katharina"
        expect(vars(out, 3)).toEqual([11, 4]);
    });

    const scope = '#dashboard-end .end-stage-layout .dashboard-podium:has(> .podium-2.podium-place--first) > .podium-place--first';
    const rule = (selector) => {
        const start = CSS.indexOf(`\n${selector} {`);
        expect(start, selector).toBeGreaterThan(-1);
        return CSS.slice(start, CSS.indexOf('\n}', start));
    };

    it('shrinks and wraps the name in a tie, without breaking words', () => {
        expect(rule(scope)).toMatch(/container-type:\s*inline-size/);
        const name = rule(`${scope} .podium-name`);
        expect(name).toMatch(/white-space:\s*normal/);
        expect(name).toMatch(/cqi \/ var\(--word-len/);
        expect(name).toMatch(/cqi \/ var\(--name-len/);
        expect(name).not.toMatch(/word-break|overflow-wrap/);
    });
});
