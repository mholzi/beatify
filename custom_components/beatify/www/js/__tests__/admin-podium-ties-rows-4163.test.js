/**
 * #4163 / #4164 / #4166 — host game-over screen: tied cards look alike and the
 * leaderboard box ends on a whole row; one long name does not push a whole tie
 * down to the smallest font.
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

/** Every host podium card after one END frame: --name-len and state classes. */
function cards(leaderboard) {
    let extraHtml = '';
    const podium = Object.assign(el('admin-podium'), {
        insertAdjacentHTML: (_where, html) => { extraHtml += html; },
        querySelectorAll: () => [],
    });
    const stands = [1, 2, 3].map((place) => el(`stand-${place}`));
    const elements = { 'admin-end-section': el('admin-end-section'), 'admin-podium': podium };
    stands.forEach((node, i) => {
        for (const part of ['name', 'score']) {
            const id = `admin-podium-${i + 1}-${part}`;
            elements[id] = el(id, { closest: { selector: '.podium-place', node } });
        }
    });
    const source = readSource('admin.js');
    evaluate(['renderAdminTiedPodiumCards', 'showAdminEndView']
        .map((name) => declaration(source, name, 'admin.js')), 'showAdminEndView', {
        document: doc(elements),
        utils: U,
        escapeHtml: (s) => String(s),
        adminState: {},
        renderAdminLeaderboard: noop,
        updateStarHint: noop,
        bindSearchInput: noop,
        loadNextPlaylists: noop,
        countdownInterval: null,
        clearInterval: noop,
    })({ leaderboard });

    const state = (classes) => ['first', 'second', 'tied']
        .filter((c) => classes.includes(`podium-place--${c}`));
    const onStands = stands.map((node, i) => ({
        len: String(elements[`admin-podium-${i + 1}-name`].style['--name-len']),
        state: state([...node.classes]),
    }));
    const extras = [...extraHtml.matchAll(/class="(podium-place [^"]*)".*?--name-len: (\d+)">/g)]
        .map(([, classes, len]) => ({ len, state: state(classes.split(' ')) }));
    return [...onStands, ...extras];
}

const player = (rank, name) => ({ rank, name, score: 100 - rank });

describe('#4163 — tied cards on the host podium', () => {
    it('gives every second-place card the same name length and the frame', () => {
        const [first, ...tied] = cards([
            player(1, 'Zoe'),
            ...['Ben', 'Christoph', 'Dora', 'Friedrich-Wilhelmine', 'Bo'].map((n) => player(2, n)),
        ]);
        expect(first).toEqual({ len: '3', state: ['first'] });
        expect(tied).toHaveLength(5);
        for (const card of tied) {
            expect(card).toEqual({ len: '10', state: ['second', 'tied'] });
        }
    });

    it('does the same for joint winners', () => {
        const all = cards(['Bo', 'Anna', 'Maximiliane', 'Zoe'].map((n) => player(1, n)));
        for (const card of all) {
            expect(card).toEqual({ len: '11', state: ['first', 'tied'] });
        }
    });

    it('shares the tie CSS with the phone', () => {
        for (const rule of [
            / \.podium \{/,
            / \.podium-place\.podium-place--second,/,
            / \.podium-place\.podium-place--tied \{/,
            / \.podium-place\.podium-place--tied \.podium-name \{/,
            / \.podium-place\.podium-place--tied\.podium-place--first \.podium-name \{/,
        ]) {
            const selector = rule.source.replace(/ \\[{]$|,$/, '');
            expect(CSS).toMatch(new RegExp(`#admin-end-section${selector},?\\s`));
        }
    });
});

describe('#4164 — leaderboard box on the host game-over screen', () => {
    it('is a whole number of fixed-height rows', () => {
        expect(CSS).toMatch(/#admin-end-section \.final-leaderboard-list \{[^}]*max-height: calc\(8 \* var\(--end-row-height\)\);/);
        expect(CSS).toMatch(/#admin-end-section \.final-leaderboard-list \.leaderboard-entry \{[^}]*height: var\(--end-row-height\);/);
    });
});

describe('#4166 — shared name size of a tie', () => {
    it('counts the longest part a name can wrap to, not the whole name', () => {
        const ties = U.podiumTies([
            player(1, 'Bartholomäus Müller'), player(1, 'Alexandra-Charlotte'),
            player(3, 'Maximiliansophie'), player(3, 'Bo'),
        ]);
        expect(ties[1]).toEqual({ count: 2, nameLen: 12 });
        // Nowhere to wrap: the whole name still counts.
        expect(ties[3]).toEqual({ count: 2, nameLen: 16 });
    });
});
