/**
 * KISS option B for wizard step 3: five suggestions (in season, your
 * most-played, editor's picks) with the full hub behind "Browse all" and the mixer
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
    pickSuggestions, preselectedSuggestion, coversProvider, EDITORS_PICKS,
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
    pl('pop', { song_count: 60, tidal_count: 60 }),
    pl('disco', { song_count: 40, tidal_count: 40 }),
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
    const xmas = (cands) => cands.find((p) => p.name === 'christmas') || null;

    it('fills five: in season, two most-played, then editor\'s picks, each covered by the service', () => {
        const out = pickSuggestions({
            playlists: catalogue,
            topUsage: [{ name: 'schlager' }, { name: 'rock' }, { name: 'pop' }],
            provider: 'tidal',
            seasonal: xmas,
        });
        expect(out.map((s) => [s.playlist.name, s.kind])).toEqual([
            ['christmas', 'inSeason'],
            ['rock', 'mostPlayed'],           // schlager has no Tidal songs: skipped
            ['pop', 'mostPlayed'],
            ['greatest-hits-of-all-time', 'editorsPick'],
            ['80er-hits', 'editorsPick'],
        ]);
        expect(out[1].count).toBe(90);
    });

    it('takes at most two from history', () => {
        const out = pickSuggestions({
            playlists: catalogue,
            topUsage: [{ name: 'rock' }, { name: 'pop' }, { name: 'disco' }],
            provider: 'tidal',
        });
        expect(out.filter((s) => s.kind === 'mostPlayed').map((s) => s.playlist.name)).toEqual(['rock', 'pop']);
        expect(out).toHaveLength(5);
    });

    it('gives a first run season + editor\'s picks = five', () => {
        const out = pickSuggestions({ playlists: catalogue, topUsage: [], provider: 'tidal', seasonal: xmas });
        expect(out).toHaveLength(5);
        expect(out[0].kind).toBe('inSeason');
        expect(out.slice(1).every((s) => s.kind === 'editorsPick')).toBe(true);
        expect(out[1].playlist.filename).toBe(EDITORS_PICKS[0]);
        const names = out.map((s) => s.playlist.name);
        expect(names).not.toContain('schlager');
        expect(names).not.toContain('broken');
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
        expect(out.filter((s) => s.kind === 'mostPlayed')).toHaveLength(0);
    });

    it('survives a throwing seasonal lookup and an empty catalogue', () => {
        expect(pickSuggestions({ playlists: catalogue, provider: 'tidal', seasonal: () => { throw new Error('x'); } })).toHaveLength(5);
        expect(pickSuggestions({ playlists: [], provider: 'tidal' })).toEqual([]);
        expect(pickSuggestions()).toEqual([]);
    });
});

describe('preselectedSuggestion', () => {
    it('prefers most-played, then in season, then the editor\'s pick', () => {
        const s = (kind, name) => ({ kind, playlist: { name } });
        expect(preselectedSuggestion([s('inSeason', 'x'), s('mostPlayed', 'r'), s('editorsPick', 'e')]).playlist.name).toBe('r');
        expect(preselectedSuggestion([s('inSeason', 'x'), s('editorsPick', 'e')]).playlist.name).toBe('x');
        expect(preselectedSuggestion([s('editorsPick', 'e')]).playlist.name).toBe('e');
        expect(preselectedSuggestion([])).toBeNull();
    });
});

describe('a December date puts Christmas in the step-3 cards', () => {
    it('uses the real seasonal calendar with the community christmas-hits.json', async () => {
        vi.stubGlobal('localStorage', { getItem: () => null, setItem() {}, removeItem() {} });
        const { pickSeasonalSuggestion } = await import('../admin/sections/seasonal-suggestion.js');
        const community = pl('christmas-hits', { source: 'community', tidal_count: 70 });
        const seasonal = (cands) => {
            const pick = pickSeasonalSuggestion(cands, new Date('2026-12-10T12:00:00'));
            return pick ? pick.playlist : null;
        };
        const out = pickSuggestions({ playlists: [...catalogue, community], topUsage: [{ name: 'rock' }], provider: 'tidal', seasonal });
        expect(out[0]).toMatchObject({ kind: 'inSeason', playlist: community });
        expect(preselectedSuggestion(out).playlist.name).toBe('rock');
        vi.unstubAllGlobals();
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
