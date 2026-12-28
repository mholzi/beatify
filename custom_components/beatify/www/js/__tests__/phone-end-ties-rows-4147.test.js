/**
 * #4147 / #4148 — phone game-over screen: cards of one rank look alike, and the
 * leaderboard box ends on a whole row.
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

/** Every podium card after one END frame: name, --name-len and state classes. */
function cards(leaderboard) {
    const elements = {};
    const slots = [1, 2, 3].map((place) => {
        const slot = el(`slot-${place}`);
        elements[`.podium-place.podium-${place}`] = slot;
        for (const part of ['name', 'score']) elements[`podium-${place}-${part}`] = el(`podium-${place}-${part}`);
        return slot;
    });
    let extraHtml = '';
    elements['.podium'] = Object.assign(el('podium'), {
        insertAdjacentHTML: (_where, html) => { extraHtml += html; },
        querySelectorAll: () => [],
    });
    const source = readSource('player-end.js');
    evaluate(['var endEffectsPlayedFor = null;', ...['endGameKey', 'renderTiedPodiumCards', 'updateEndView']
        .map((name) => declaration(source, name, 'player-end.js'))], 'updateEndView', {
        window: { scrollTo: noop },
        document: doc(elements),
        state: { playerName: 'nobody' },
        utils: U,
        escapeHtml: (s) => String(s),
        renderSuperlatives: noop,
        renderHighlights: noop,
        renderShareTab: noop,
        renderGuestWaiting: noop,
        hostNameOf: () => '',
    })({ leaderboard, superlatives: [], highlights: [], share_data: {} });

    const state = (classes) => ['first', 'second', 'tied']
        .filter((c) => classes.includes(`podium-place--${c}`));
    const stands = slots.map((slot, i) => {
        const name = elements[`podium-${i + 1}-name`];
        return { name: name.textContent, len: name.style['--name-len'], state: state([...slot.classes]) };
    });
    const extras = [...extraHtml.matchAll(/class="(podium-place [^"]*)".*?--name-len: (\d+)">([^<]*)</g)]
        .map(([, classes, len, name]) => ({ name, len, state: state(classes.split(' ')) }));
    return [...stands, ...extras];
}

const player = (rank, name) => ({ rank, name, score: 100 - rank });

describe('#4147 — cards of the same rank', () => {
    it('share the longest unbroken name part and the second-place frame', () => {
        const [first, ...tied] = cards([
            player(1, 'Maximiliane'),
            player(2, 'Zoe'), player(2, 'Christopher-Lee'), player(2, 'Bo'), player(2, 'Anna'),
        ]);
        expect(first).toEqual({ name: 'Maximiliane', len: '11', state: ['first'] });
        expect(tied).toHaveLength(4);
        for (const card of tied) {
            expect([card.len, card.state]).toEqual(['12', ['second', 'tied']]);
        }
    });

    it('does the same for joint winners, and leaves a single rank alone', () => {
        const result = cards([player(1, 'Zoe'), player(1, 'Christopher'), player(3, 'Bo')]);
        expect(result.map((c) => [c.len, c.state])).toEqual([
            ['11', ['first', 'tied']], ['11', ['first', 'tied']], ['2', []],
        ]);
    });

    it('sizes tied names against the podium, not against the single card', () => {
        expect(CSS).toMatch(/#end-view \.podium \{[^}]*container-type: inline-size;/);
        expect(CSS).toMatch(/#end-view \.podium-place\.podium-place--tied \{[^}]*container-type: normal;/);
        expect(CSS).toMatch(/#end-view \.podium-place\.podium-place--second \{[^}]*border-color:/);
    });
});

describe('#4148 — leaderboard box on the phone game-over screen', () => {
    it('is a whole number of fixed-height rows and still scrolls', () => {
        expect(CSS).toMatch(/#end-view \.final-leaderboard-list \{[^}]*max-height: calc\(8 \* var\(--end-row-height\)\);/);
        expect(CSS).toMatch(/#end-view \.final-entry \{[^}]*height: var\(--end-row-height\);/);
        expect(CSS).toMatch(/\n\.final-leaderboard-list \{[^}]*overflow-y: auto;/);
    });
});
