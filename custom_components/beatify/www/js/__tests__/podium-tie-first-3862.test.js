/**
 * #3862 — TV end podium: a tie for first is drawn as a tie. Every rank-1 player
 * gets the first-place treatment (`podium-place--first`: pedestal height, glow,
 * crown), whichever stand they stand on; lower ranks never do.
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

const first = (out) => [1, 2, 3].filter((p) => out.places[p].classList.contains('podium-place--first'));

describe('#3862 — joint winners share the first-place treatment', () => {
    it('marks both tied #1 players, not just stand 1', () => {
        const out = renderEnd([
            { rank: 1, name: 'QA-A', score: 535 },
            { rank: 1, name: 'QA-B', score: 535 },
            { rank: 3, name: 'QA-Phone', score: 115 },
        ]);
        expect(first(out)).toEqual([1, 2]);
    });

    it('marks only the winner when there is no tie', () => {
        const out = renderEnd([
            { rank: 1, name: 'Sandra', score: 162 },
            { rank: 2, name: 'Aaron', score: 128 },
            { rank: 3, name: 'Kim', score: 90 },
        ]);
        expect(first(out)).toEqual([1]);
    });

    it('does not mark a tie for second', () => {
        const out = renderEnd([
            { rank: 1, name: 'Ann', score: 300 },
            { rank: 2, name: 'Ben', score: 200 },
            { rank: 2, name: 'Cat', score: 200 },
        ]);
        expect(first(out)).toEqual([1]);
    });

    it('marks all three in a three-way tie', () => {
        const out = renderEnd([
            { rank: 1, name: 'A', score: 100 },
            { rank: 1, name: 'B', score: 100 },
            { rank: 1, name: 'C', score: 100 },
        ]);
        expect(first(out)).toEqual([1, 2, 3]);
    });

    it('clears the mark when the next game has no tie', () => {
        const screen = endScreen();
        renderEnd([
            { rank: 1, name: 'A', score: 100 },
            { rank: 1, name: 'B', score: 100 },
        ], { screen });
        const out = renderEnd([
            { rank: 1, name: 'A', score: 100 },
            { rank: 2, name: 'B', score: 90 },
        ], { screen });
        expect(first(out)).toEqual([1]);
    });
});

describe('#3862 — the stylesheet and markup back the class', () => {
    it('gives the first-place stand the winner height and shows the crown', () => {
        expect(CSS).toMatch(/\.podium-place\.podium-place--first \.podium-stand \{\s*height: calc\(11 \* var\(--u\)\);/);
        expect(CSS).toMatch(/:not\(\.podium-place--first\) \.podium-crown \{ display: none; \}/);
    });

    it('has a crown on every stand', () => {
        const html = readFileSync(join(WWW_DIR, 'dashboard.html'), 'utf8');
        expect((html.match(/class="podium-crown"/g) || []).length).toBeGreaterThanOrEqual(3);
    });
});

describe('#3865 — the tied winner on stand 2/3 is drawn at first-place size', () => {
    // The #dashboard-end reset sets .podium-2/.podium-3 name/score/pts at the
    // same specificity as the --first rules, so source order decides: the --first
    // rules must come last.
    const at = (re) => {
        const m = re.exec(CSS);
        expect(m, String(re)).not.toBeNull();
        return m.index;
    };
    const first = (part) => at(new RegExp(`#dashboard-end \\.end-stage-layout \\.podium-place\\.podium-place--first \\.podium-${part} \\{`));
    const side = (n, part) => CSS.lastIndexOf(`#dashboard-end .end-stage-layout .podium-place.podium-${n} .podium-${part}`);

    it.each([
        ['name', 2], ['name', 3], ['score', 2], ['score', 3], ['pts', 2], ['pts', 3],
    ])('--first %s rule comes after the stand-%i rule', (part, n) => {
        expect(side(n, part)).toBeGreaterThan(-1);
        expect(first(part)).toBeGreaterThan(side(n, part));
    });
});

describe('#3872 — tied winners get the same stand width', () => {
    // Slot 1 sits in the 1.15fr middle column, slots 2/3 in 1fr side columns, so a
    // tied #1 on a side slot was narrower. The grid must widen those columns.
    const rule = (sel) => CSS.split('\n').find((l) => l.startsWith(`.end-stage-layout .dashboard-podium:has(${sel}) {`));

    it('widens the left column when slot 2 holds a winner', () => {
        expect(rule('> .podium-2.podium-place--first')).toContain('grid-template-columns: minmax(0, 1.15fr) minmax(0, 1.15fr) minmax(0, 1fr)');
    });

    it('widens the right column when slot 3 holds a winner', () => {
        expect(rule('> .podium-3.podium-place--first')).toContain('grid-template-columns: minmax(0, 1fr) minmax(0, 1.15fr) minmax(0, 1.15fr)');
    });

    it('makes all three columns equal for a three-way tie', () => {
        expect(rule('> .podium-2.podium-place--first):has(> .podium-3.podium-place--first'))
            .toContain('grid-template-columns: minmax(0, 1.15fr) minmax(0, 1.15fr) minmax(0, 1.15fr)');
    });
});
