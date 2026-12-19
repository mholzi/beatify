/**
 * #3979: the setup wizard saved a built-in playlist into `selectedPlaylists`
 * for My Music (ma_library), which has no playlist picker and plays from the
 * library pool. The hidden Playlist Hub preselects a suggestion, so the pick
 * landed in the stored settings and start-game filtered that playlist.
 */
import { describe, it, expect } from 'vitest';
import { declaration, readSource } from './helpers/js-source.js';

describe('wizard _persistGameSettings for My Music (#3979)', () => {
    const src = declaration(readSource('wizard.js'), '_persistGameSettings');

    it('drops selectedPlaylists when the library provider is chosen', () => {
        const lib = src.indexOf("merged.provider === 'ma_library'");
        const del = src.indexOf('delete merged.selectedPlaylists');
        const set = src.indexOf('merged.selectedPlaylists = ');
        expect(lib).toBeGreaterThan(-1);
        expect(del).toBeGreaterThan(lib);
        expect(set).toBeGreaterThan(del);  // streaming providers still save theirs
    });
});
