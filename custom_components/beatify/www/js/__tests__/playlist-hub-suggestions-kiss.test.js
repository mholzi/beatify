/**
 * KISS option B for wizard step 3: three suggestions (your most-played, in
 * season, editor's pick) with the full hub behind "Browse all" and the mixer
 * behind "Mix for me". The browse view is the simplified option A: no title,
 * no List/Mix tab bar, no source segment; Mine and Community are chips in the
 * genre row, and "Request a playlist" is one entry at the end of the list.
 *
 * vitest env is `node` (no DOM): these cover the pure builders.
 */
import { describe, it, expect, vi } from 'vitest';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import {
    pickSuggestions, coversProvider, EDITORS_PICKS,
    _picksHtml, _chipsHtml, _requestEntryHtml,
} from '../playlist-hub.js';
import { JS_DIR } from './helpers/js-source.js';

const pl = (name, extra = {}) => ({
    name, path: `/p/${name}.json`, filename: `${name}.json`, is_valid: true, song_count: 100, ...extra,
});

const catalogue = [
    pl('80er-hits', { song_count: 120, tidal_count: 120 }),
    pl('greatest-hits-of-all-time', { song_count: 200, tidal_count: 200 }),
    pl('christmas', { song_count: 80, tidal_count: 80 }),
    pl('schlager', { song_count: 300, tidal_count: 0 }),
    pl('rock', { song_count: 90, tidal_count: 90 }),
    pl('broken', { song_count: 50, tidal_count: 50, is_valid: false }),
];

describe('coversProvider', () => {
    it('trusts the count the server sent, even 0 for a provider with a song-count fallback', () => {
        expect(coversProvider(pl('a', { spotify_count: 0 }), 'spotify')).toBe(false);
        expect(coversProvider(pl('a', { spotify_count: 3 }), 'spotify')).toBe(true);
        // A legacy playlist without the count still falls back to its song count.
        expect(coversProvider(pl('a'), 'spotify')).toBe(true);
    });

    it('never offers an invalid playlist', () => {
        expect(coversProvider(pl('a', { is_valid: false, tidal_count: 9 }), 'tidal')).toBe(false);
    });
});

describe('pickSuggestions', () => {
    it('orders most-played, in season, editor\'s pick, each covered by the service', () => {
        const out = pickSuggestions({
            playlists: catalogue,
            topUsage: [{ name: 'schlager' }, { name: 'rock' }],
            provider: 'tidal',
            seasonal: (cands) => cands.find((p) => p.name === 'christmas') || null,
        });
        expect(out.map((s) => [s.playlist.name, s.kind])).toEqual([
            ['rock', 'mostPlayed'],           // schlager has no Tidal songs: skipped
            ['christmas', 'inSeason'],
            ['greatest-hits-of-all-time', 'editorsPick'],
        ]);
        expect(out[0].count).toBe(90);
    });

    it('gives a first run with no history and no season three cards', () => {
        const out = pickSuggestions({ playlists: catalogue, topUsage: [], provider: 'tidal' });
        expect(out).toHaveLength(3);
        expect(out.every((s) => s.kind === 'editorsPick')).toBe(true);
        expect(out[0].playlist.filename).toBe(EDITORS_PICKS[0]);
        expect(out.map((s) => s.playlist.name)).not.toContain('schlager');
        expect(out.map((s) => s.playlist.name)).not.toContain('broken');
    });

    it('preselects in season when there is no history', () => {
        const out = pickSuggestions({
            playlists: catalogue, topUsage: [], provider: 'tidal',
            seasonal: (cands) => cands.find((p) => p.name === 'christmas') || null,
        });
        expect(out[0].kind).toBe('inSeason');
    });

    it('never suggests the same playlist twice', () => {
        const out = pickSuggestions({
            playlists: catalogue,
            topUsage: [{ name: '80er-hits' }],
            provider: 'tidal',
            seasonal: (cands) => cands.find((p) => p.name === '80er-hits') || null,
        });
        const names = out.map((s) => s.playlist.name);
        expect(new Set(names).size).toBe(names.length);
        expect(out.filter((s) => s.kind === 'inSeason')).toHaveLength(0);
    });

    it('survives a throwing seasonal lookup and an empty catalogue', () => {
        expect(pickSuggestions({ playlists: catalogue, provider: 'tidal', seasonal: () => { throw new Error('x'); } })).toHaveLength(3);
        expect(pickSuggestions({ playlists: [], provider: 'tidal' })).toEqual([]);
        expect(pickSuggestions()).toEqual([]);
    });
});

describe('_picksHtml', () => {
    it('renders a card per suggestion with its reason line, plus Browse all and Mix for me', () => {
        vi.stubGlobal('window', {});
        const sugg = [{ playlist: pl('80s Hits'), kind: 'mostPlayed', count: 120 }];
        const html = _picksHtml(sugg, new Set(['/p/80s Hits.json']), 48);
        expect(html).toContain('What should play?');
        expect(html).toContain('Your most-played · 120 songs');
        expect(html).toContain('class="plh-pick is-selected"');
        expect(html).toContain('aria-pressed="true"');
        expect(html).toContain('data-plh-action="browse">Browse all 48<');
        expect(html).toContain('data-plh-action="mix"');
        vi.unstubAllGlobals();
    });
});

describe('browse view (option A)', () => {
    it('puts All, Mine, Community and the genres in one chip row', () => {
        vi.stubGlobal('window', {});
        const html = _chipsHtml('bundled', 'all');
        expect(html.indexOf('data-plh-chip="all"')).toBeLessThan(html.indexOf('data-plh-source="mine"'));
        expect(html.indexOf('data-plh-source="community"')).toBeLessThan(html.indexOf('data-plh-chip="rock"'));
        expect(html).toMatch(/class="plh-chip active" data-plh-chip="all"/);
        const mine = _chipsHtml('mine', 'all');
        expect(mine).toMatch(/class="plh-chip active" data-plh-source="mine"/);
        expect(mine).not.toMatch(/class="plh-chip active" data-plh-chip="all"/);
        vi.unstubAllGlobals();
    });

    it('has one Request entry and no title, tab bar, source segment or FAB', () => {
        expect(_requestEntryHtml()).toContain('data-plh-action="request-new"');
        const src = readFileSync(join(JS_DIR, 'playlist-hub.js'), 'utf8');
        for (const gone of ['data-plh-toptab', 'data-plh-tab=', 'plh-segmented', 'plh-wordmark', 'plh-cta-fab', 'plh-banner-community']) {
            expect(src).not.toContain(gone);
        }
    });
});
