/**
 * #3737: the "Ready to play" summary listed "Party lights" although no light
 * was selected (the game then gets party_lights: null).
 */
import { describe, it, expect } from 'vitest';
import { doneSummaryHtml, roundsSummaryPart, sampleSummaryPart, playlistSummaryLabel, playlistPathsForProvider } from '../wizard.js';
import { declaration, evaluate, readSource, locale } from './helpers/js-source.js';

const pack = locale('en');
const t = (key, fallback) => {
    const v = key.split('.').reduce((o, k) => (o ? o[k] : undefined), pack);
    return typeof v === 'string' ? v : fallback;
};

function render(levelUps, lightIds) {
    let html = '';
    const el = { set innerHTML(v) { html = v; } };
    evaluate([declaration(readSource('wizard.js'), '_renderDoneSummary', 'wizard.js')], '_renderDoneSummary', {
        document: { getElementById: (id) => (id === 'wiz-done-summary' ? el : null) },
        _speakerLabel: () => 'Kitchen',
        chosenSpeaker: 'media_player.kitchen',
        PROVIDERS: [{ id: 'spotify', label: 'Spotify' }],
        chosenProvider: 'spotify',
        chosenLevelUps: levelUps,
        chosenLightEntityIds: new Set(lightIds),
        chosenPlaylists: new Set(),
        _chosenPlaylistPaths: () => playlistPathsForProvider(undefined, new Set()),
        playlistSummaryLabel,
        _playlistName: (p) => p,
        chosenTitleArtistMode: false,
        chosenTitleArtistRaceMode: false,
        chosenDifficulty: 'normal',
        chosenDuration: 45,
        chosenMaxRounds: 0,
        chosenLanguage: 'en',
        _t: t,
        chosenSampleDuration: 0,
        sampleSummaryPart,
        roundsSummaryPart,
        doneSummaryHtml,
    })();
    return html;
}

describe('summary atmosphere line (#3737)', () => {
    it('omits Party lights when the toggle is on but no light is selected', () => {
        const html = render({ lights: true, tts: false }, []);
        expect(html).not.toContain('Party lights');
        expect(html).toContain('none');
    });
    it('lists Party lights when a light is selected', () => {
        expect(render({ lights: true, tts: false }, ['light.a'])).toContain('Party lights');
    });
    it('omits Party lights when the toggle is off', () => {
        expect(render({ lights: false, tts: false }, ['light.a'])).not.toContain('Party lights');
    });
    it('still lists voice announcements next to a lightless toggle', () => {
        const html = render({ lights: true, tts: true }, []);
        expect(html).toContain('Voice announcements');
        expect(html).not.toContain('Party lights');
    });
});
