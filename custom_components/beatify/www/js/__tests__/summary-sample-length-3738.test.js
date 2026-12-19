/**
 * #3738: a song cut after 10 s ("Song plays for: 10s" in wizard step 4) was
 * only announced by the TV lobby. The wizard's ready summary and the admin
 * home setup line now carry "Song 10s" right after the answer time, and say
 * nothing when the song plays for the whole round.
 */
import { describe, it, expect } from 'vitest';
import { doneSummaryHtml, roundsSummaryPart, sampleSummaryPart, playlistSummaryLabel, playlistPathsForProvider } from '../wizard.js';
import { buildHomeMeta, activeSampleDuration } from '../admin/util.js';
import { declaration, evaluate, readSource, locale } from './helpers/js-source.js';

function tFor(lang) {
    const pack = locale(lang);
    return (key, fallback, params) => {
        const v = key.split('.').reduce((o, k) => (o ? o[k] : undefined), pack);
        let text = typeof v === 'string' ? v : fallback;
        for (const [k, val] of Object.entries(params || {})) text = text.replace(`{${k}}`, String(val));
        return text;
    };
}

function modeLine(sample, duration = 15, lang = 'en') {
    let html = '';
    const el = { set innerHTML(v) { html = v; } };
    evaluate([declaration(readSource('wizard.js'), '_renderDoneSummary', 'wizard.js')], '_renderDoneSummary', {
        document: { getElementById: (id) => (id === 'wiz-done-summary' ? el : null) },
        _speakerLabel: () => 'Esszimmer',
        chosenSpeaker: 'media_player.esszimmer',
        PROVIDERS: [{ id: 'spotify', label: 'Spotify' }],
        chosenProvider: 'spotify',
        chosenLevelUps: { lights: false, tts: false },
        chosenLightEntityIds: new Set(),
        chosenPlaylists: new Set(),
        _chosenPlaylistPaths: () => playlistPathsForProvider(undefined, new Set()),
        playlistSummaryLabel,
        _playlistName: (p) => p,
        chosenTitleArtistMode: false,
        chosenTitleArtistRaceMode: false,
        chosenDifficulty: 'normal',
        chosenDuration: duration,
        chosenSampleDuration: sample,
        chosenMaxRounds: 10,
        chosenLanguage: lang,
        _t: tFor(lang),
        roundsSummaryPart,
        sampleSummaryPart,
        doneSummaryHtml,
    })();
    const segs = [...html.matchAll(/class="wiz-done-seg">([^<]*)</g)].map((m) => m[1].replace(/ ·$/, ''));
    return segs.join(' · ');
}

const HOME = {
    speakerLabel: '🔊 Esszimmer',
    playlists: ['a.json', 'b.json'],
    isLibrary: false,
    difficulty: 'normal',
    roundDurationLabel: '15s',
    language: 'en',
    revealAutoAdvance: 0,
};

describe('#3738 wizard summary names the sample length', () => {
    it('puts "Song 10s" right after the answer time', () => {
        expect(modeLine(10)).toBe('Year mode · Normal · 15s · Song 10s · 10 rounds · EN');
    });
    it('keeps the whole-round line exactly as before', () => {
        expect(modeLine(0)).toBe('Year mode · Normal · 15s · 10 rounds · EN');
    });
    it('drops a sample the answer time cannot run', () => {
        expect(modeLine(20, 15)).toBe('Year mode · Normal · 15s · 10 rounds · EN');
    });
    it('is translated', () => {
        expect(modeLine(10, 15, 'fr')).toContain('Extrait 10s');
        expect(modeLine(10, 15, 'de')).toContain('15s · Song 10s ·');
    });
    it('keeps "Song 10s" in one no-wrap segment', () => {
        expect(sampleSummaryPart(10, 15, tFor('en'))).toBe(' · Song 10s');
    });
});

describe('#3738 admin home line names the sample length', () => {
    const t = tFor('en');
    it('puts "Song 10s" after the answer time', () => {
        expect(buildHomeMeta({ ...HOME, sampleDuration: 10 }, t))
            .toBe('🔊 Esszimmer · 2 playlists · Normal · 15s · Song 10s · EN · ⏭️ Off');
    });
    it('says nothing for the whole round', () => {
        expect(buildHomeMeta({ ...HOME, sampleDuration: 0 }, t)).not.toContain('Song');
        expect(buildHomeMeta({ ...HOME }, t)).not.toContain('Song');
    });
    it('reads the running game over the stored setting', () => {
        const state = { selectedDuration: 15, currentGame: { round_duration: 30, sample_duration: 20 } };
        expect(activeSampleDuration(state, 10)).toBe(20);
        expect(activeSampleDuration({ ...state, currentGame: { round_duration: 30, sample_duration: 0 } }, 10)).toBe(0);
    });
    it('falls back to the stored setting without a game', () => {
        expect(activeSampleDuration({ selectedDuration: 15, currentGame: null }, 10)).toBe(10);
        expect(activeSampleDuration({ selectedDuration: 15, currentGame: { round_duration: 15 } }, 10)).toBe(10);
        expect(activeSampleDuration({ selectedDuration: 15 }, 15)).toBe(0);
    });
});
