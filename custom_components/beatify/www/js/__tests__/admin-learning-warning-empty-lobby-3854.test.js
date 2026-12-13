/**
 * #3854 — the "N player still learning the rules" banner must clear when the
 * lobby empties (ended from outside), not wait for a reload.
 */
import { describe, it, expect } from 'vitest';
import { readSource, block, evaluate } from './helpers/js-source.js';

const ADMIN = readSource('admin.js');

function el() {
    const set = new Set();
    return {
        innerHTML: '',
        textContent: '',
        classList: { add: (c) => set.add(c), remove: (c) => set.delete(c), has: (c) => set.has(c) },
        querySelectorAll: () => [],
    };
}

describe('#3854 renderPlayers clears the learning warning on an empty lobby', () => {
    const fn = 'function ' + block(ADMIN, 'renderPlayers(players) {');

    it('hides the banner when the player list is empty', () => {
        const els = { 'home-players': el(), 'home-learning-warning': el() };
        const document = { getElementById: (id) => els[id] || null };
        const render = evaluate([fn], 'renderPlayers', {
            document,
            window: {},
            buildHomePlayerCount: () => '',
            buildHomePlayerTiles: () => '',
            buildHomeAwayList: () => '',
            confirmKickPlayer: () => {},
        });
        render([{ name: 'Guest', onboarded: false }]);
        expect(els['home-learning-warning'].classList.has('hidden')).toBe(false);
        render([]);
        expect(els['home-learning-warning'].classList.has('hidden')).toBe(true);
    });
});
