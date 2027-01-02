/**
 * #4325 / #4293: "What do players enter?" — auto Title only, scoring line,
 * the setup field and the phone tiles.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

import { singleArtistOf, titleOnlyAfterSelection } from '../title-only-auto.js';
import { declaration, evaluate, readSource } from './helpers/js-source.js';
import { el, doc } from './helpers/mini-dom.js';

const WWW = resolve(__dirname, '../..');
const PLAYLISTS = [
    { path: 'abba', single_artist: 'ABBA' },
    { path: 'abba2', single_artist: 'Abba' },
    { path: 'mix', single_artist: null },
];

describe('auto Title only', () => {
    const off = { titleOnly: false, auto: false };

    it('finds one artist across the selection', () => {
        expect(singleArtistOf(['abba', 'abba2'], PLAYLISTS)).toBe('Abba');
        expect(singleArtistOf(['abba', 'mix'], PLAYLISTS)).toBeNull();
        expect(singleArtistOf([], PLAYLISTS)).toBeNull();
    });

    it('switches on, and undoes only its own switch', () => {
        const on = titleOnlyAfterSelection(off, ['abba'], PLAYLISTS);
        expect(on).toEqual({ titleOnly: true, auto: true });
        expect(titleOnlyAfterSelection(on, ['mix'], PLAYLISTS)).toEqual(off);
        const manual = { titleOnly: true, auto: false };
        expect(titleOnlyAfterSelection(manual, ['mix'], PLAYLISTS)).toBe(manual);
    });
});

describe('setup field and phone tiles markup', () => {
    it('the admin page offers both segmented rows', () => {
        const html = readFileSync(resolve(WWW, 'admin.html'), 'utf8');
        for (const attr of ['data-ta-only="both"', 'data-ta-only="title"', 'data-ta-input="type"', 'data-ta-input="choose"']) {
            expect(html).toContain(attr);
        }
    });

    it('all six languages carry the new strings', () => {
        for (const lang of ['en', 'de', 'es', 'fr', 'it', 'nl']) {
            const t = JSON.parse(readFileSync(resolve(WWW, `i18n/${lang}.json`), 'utf8'));
            expect(t.admin.playersEnter).toBeTruthy();
            expect(t.admin.titleOnlyAutoHint).toBeTruthy();
            expect(t.lobby.brief.dev.titleOnly).toBeTruthy();
        }
    });
});

describe('phone tiles', () => {
    const GAME = readSource('player-game.js');

    function phone() {
        const els = {};
        for (const field of ['title', 'artist']) {
            const buttons = [];
            const grid = el(null);
            grid.children = buttons;
            grid.appendChild = (b) => buttons.push(b);
            els[`ta-${field}-field`] = el(`ta-${field}-field`);
            els[`ta-${field}-tiles`] = el(`ta-${field}-tiles`, { children: { '.arc-tiles-grid': grid } });
        }
        const document = doc(els, {
            createElement: (node) => {
                node.dataset = {};
                node.addEventListener = (type, fn) => { node[`on${type}`] = fn; };
            },
        });
        const render = evaluate(
            [
                'var taPick = { title: "", artist: "" }, taTiles = { title: false, artist: false };',
                declaration(GAME, '_renderTaFields'),
                declaration(GAME, '_pickTaTile'),
                declaration(GAME, '_lockTaTiles'),
            ],
            '_renderTaFields',
            { document, hasSubmitted: false },
        );
        const hidden = (id) => els[id].classList.contains('hidden');
        const tiles = (field) => els[`ta-${field}-tiles`].children['.arc-tiles-grid'].children;
        return { render, hidden, tiles };
    }

    const frame = (challenge) => ({ title_artist_challenge: { active: true, ...challenge } });

    it('shows tiles in place of the text fields and keeps the pick', () => {
        const p = phone();
        const data = frame({ title_options: ['A', 'B'], artist_options: ['X', 'Y'] });
        p.render(data);
        expect(p.hidden('ta-title-field')).toBe(true);
        expect(p.hidden('ta-artist-field')).toBe(true);
        expect(p.tiles('title')).toHaveLength(2);
        p.tiles('title')[1].onclick();
        p.render(data);
        expect(p.tiles('title')).toHaveLength(2);
        expect(p.tiles('title')[1].classList.contains('is-selected')).toBe(true);
    });

    it('falls back to the text field and drops the artist in Title only', () => {
        const p = phone();
        p.render(frame({ title_only: true }));
        expect(p.hidden('ta-title-field')).toBe(false);
        expect(p.hidden('ta-title-tiles')).toBe(true);
        expect(p.hidden('ta-artist-field')).toBe(true);
        expect(p.hidden('ta-artist-tiles')).toBe(true);
    });
});

describe('#4354: tiles centred in the Title & Artist card', () => {
    const css = readFileSync(resolve(WWW, 'css/styles.css'), 'utf8');

    it('drops the Artist Challenge side margins at the same specificity in game view', () => {
        const shared = css.indexOf('body:has(#game-view:not(.hidden)) .arc-tiles {');
        const ta = css.indexOf('body:has(#game-view:not(.hidden)) .ta-tiles.arc-tiles { margin: 0; }');
        expect(shared).toBeGreaterThan(-1);
        expect(ta).toBeGreaterThan(shared);
    });

    it('leaves the Artist Challenge margins alone', () => {
        const rule = css.slice(css.indexOf('body:has(#game-view:not(.hidden)) .arc-tiles {'));
        expect(rule.slice(0, rule.indexOf('}'))).toContain('margin: 0 var(--space-md) var(--space-sm);');
    });
});
