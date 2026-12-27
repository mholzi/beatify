/**
 * #4144 — host game-over screen: more players tied than there are stands. Every
 * player ranked 1-3 must be on the admin podium, as on the phone (#4135).
 */
import { describe, it, expect } from 'vitest';
import { declaration, evaluate, readSource } from './helpers/js-source.js';
import { doc, el } from './helpers/mini-dom.js';

global.window = global.window || {};
await import('../utils.js');
const U = global.window.BeatifyUtils;
const noop = () => {};

/** `#admin-podium`, keeping the HTML of the cards added behind the stands. */
function podiumEl() {
    const node = el('admin-podium');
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

function host() {
    const podium = podiumEl();
    const stands = [1, 2, 3].map((place) => el(`stand-${place}`));
    const elements = { 'admin-end-section': el('admin-end-section'), 'admin-podium': podium };
    stands.forEach((node, i) => {
        for (const part of ['name', 'score']) {
            const id = `admin-podium-${i + 1}-${part}`;
            elements[id] = el(id, { closest: { selector: '.podium-place', node } });
        }
    });
    const source = readSource('admin.js');
    // Taken only if declared, so that without the fix the tests fail on what
    // is on the podium rather than on a missing function.
    const helpers = source.includes('function renderAdminTiedPodiumCards')
        ? [declaration(source, 'renderAdminTiedPodiumCards', 'admin.js')]
        : [];
    const show = evaluate([...helpers, declaration(source, 'showAdminEndView', 'admin.js')], 'showAdminEndView', {
        document: doc(elements),
        utils: U,
        escapeHtml: (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;'),
        adminState: {},
        renderAdminLeaderboard: noop,
        updateStarHint: noop,
        bindSearchInput: noop,
        loadNextPlaylists: noop,
        countdownInterval: null,
        clearInterval: noop,
    });
    return {
        show: (leaderboard) => show({ leaderboard }),
        names: () => podium.extra().map((h) => /podium-name"[^>]*>([^<]*)</.exec(h)[1]),
        extra: () => podium.extra(),
        winners: () => stands.map((s) => s.classList.contains('podium-place--first')),
    };
}

const player = (rank, name, score = 0) => ({ rank, name, score });
const ALL_TIED = ['Bartholomew', 'Anna-Katharina', 'Christopher-Lee', 'Maximiliane', 'Zoe']
    .map((name) => player(1, name));

describe('#4144 — ties larger than the host podium', () => {
    it('gives every tied player a winner card', () => {
        const view = host();
        view.show(ALL_TIED);
        expect(view.names()).toEqual(['Maximiliane', 'Zoe']);
        expect(view.winners()).toEqual([true, true, true]);
        for (const card of view.extra()) {
            expect(card).toContain('podium-place--first');
            expect(card).toContain('🥇');
        }
    });

    it('draws a tie for second without winner styling', () => {
        const view = host();
        view.show([player(1, 'A', 5), player(2, 'B'), player(2, 'C'), player(2, '<b>&')]);
        expect(view.names()).toEqual(['&lt;b>&amp;']);
        expect(view.extra()[0]).toContain('🥈');
        expect(view.extra()[0]).not.toContain('podium-place--first');
        expect(view.winners()).toEqual([true, false, false]);
    });

    it('adds nothing for ranks below third', () => {
        const view = host();
        view.show([player(1, 'A', 3), player(2, 'B', 2), player(3, 'C', 1), player(4, 'D')]);
        expect(view.names()).toEqual([]);
    });

    it('does not pile up cards on a repeated frame or keep them for the next game', () => {
        const view = host();
        view.show(ALL_TIED);
        view.show(ALL_TIED);
        expect(view.names()).toEqual(['Maximiliane', 'Zoe']);
        view.show([player(1, 'A', 1)]);
        expect(view.names()).toEqual([]);
        expect(view.winners()).toEqual([true, false, false]);
    });
});
