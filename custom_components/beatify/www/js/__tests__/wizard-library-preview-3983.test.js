/**
 * #3983: after choosing My Music (ma_library) the wizard still described the
 * playlist picked earlier: "Playlist 80s Hits" on the ready card and "All 267
 * songs" in the rounds step. My Music plays from the library pool, so the old
 * pick must not show; going back to another service shows it again.
 *
 * Runs the shipped render functions with the shipped helpers.
 */
import { describe, it, expect } from 'vitest';
import {
    doneSummaryHtml, roundsSummaryPart, sampleSummaryPart, howLongOptions,
    playlistPathsForProvider, playlistSummaryLabel,
} from '../wizard.js';
import { availableSongs } from '../round-count.js';
import { declaration, evaluate, readSource, locale } from './helpers/js-source.js';
import { translator } from './helpers/mini-dom.js';

const src = readSource('wizard.js');
const PLAYLISTS = [{ path: '/p/80s.json', name: '80s Hits', song_count: 267 }];

function tFor(lang) {
    const { t } = translator(locale(lang));
    return (key, fallback, params) => {
        const out = t(key, params || fallback);
        return out === key ? fallback : out;
    };
}

/** One wizard "world": the closure the render functions share. */
function world(provider, lang = 'en') {
    const _t = tFor(lang);
    const state = {
        chosenProvider: provider,
        chosenPlaylists: new Set(['/p/80s.json']),
        cachedStatus: { playlists: PLAYLISTS },
    };
    const scope = {
        document: null,
        PROVIDERS: [{ id: 'spotify', label: 'Spotify' }, { id: 'ma_library', label: 'My Music' }],
        _speakerLabel: () => 'Esszimmer',
        chosenSpeaker: 'media_player.esszimmer',
        chosenLevelUps: { lights: false, tts: false },
        chosenLightEntityIds: new Set(),
        chosenTitleArtistMode: false,
        chosenTitleArtistRaceMode: false,
        chosenDifficulty: 'normal',
        chosenDuration: 15,
        chosenMaxRounds: 0,
        chosenLanguage: lang,
        chosenSampleDuration: 0,
        chosenRevealAutoAdvance: 0,
        _t,
        sampleSummaryPart,
        roundsSummaryPart,
        doneSummaryHtml,
        playlistSummaryLabel,
        howLongOptions,
        availableSongs,
        escapeText: (s) => String(s),
        escapeAttr: (s) => String(s),
        _playlistName: (p) => (PLAYLISTS.find((x) => x.path === p) || {}).name || p,
        _renderGameMode: () => {},
    };
    const run = (fnName, extra) => {
        const bound = { ...scope, ...extra };
        const keys = Object.keys(bound);
        const body = `'use strict';
${declaration(src, '_chosenPlaylistPaths', 'wizard.js')}
${declaration(src, fnName, 'wizard.js')}
return ${fnName};`;
        return new Function(...keys, 'chosenProvider', 'chosenPlaylists', 'cachedStatus', 'playlistPathsForProvider', body)(
            ...keys.map((k) => bound[k]), state.chosenProvider, state.chosenPlaylists, state.cachedStatus, playlistPathsForProvider,
        );
    };
    return { run };
}

function doneCard(provider, lang = 'en') {
    let html = '';
    const el = { set innerHTML(v) { html = v; } };
    const w = world(provider, lang);
    w.run('_renderDoneSummary', { document: { getElementById: () => el } })();
    return html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
}

function howLongHtml(provider) {
    let html = '';
    const el = { set innerHTML(v) { html = v; }, get innerHTML() { return html; }, querySelectorAll: () => [] };
    const w = world(provider);
    w.run('_renderHowLong', { document: { getElementById: () => el }, chosenDuration: 15 })();
    return html;
}

describe('#3983 My Music does not describe the earlier playlist', () => {
    it('the helper drops the pick for ma_library and keeps it for other services', () => {
        const picked = new Set(['/p/80s.json']);
        expect(playlistPathsForProvider('ma_library', picked)).toEqual([]);
        expect(playlistPathsForProvider('spotify', picked)).toEqual(['/p/80s.json']);
        expect(picked.size).toBe(1);  // the selection itself survives, for switching back
    });

    it('ready card: no old playlist for My Music, its own name instead', () => {
        const card = doneCard('ma_library');
        expect(card).not.toContain('80s Hits');
        expect(card).toMatch(/Playlist My Music/);
    });

    it('ready card: My Music name is translated', () => {
        const card = doneCard('ma_library', 'de');
        expect(card).not.toContain('80s Hits');
        expect(card).toContain(locale('de').admin.providerMyLibrary);
    });

    it('ready card: other services still show the pick (also after switching back)', () => {
        expect(doneCard('spotify')).toContain('80s Hits');
    });

    it('rounds step: no song count from the old playlist for My Music', () => {
        expect(howLongHtml('ma_library')).not.toContain('267');
        expect(howLongHtml('spotify')).toContain('267');
    });
});
