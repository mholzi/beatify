/**
 * #3717: the admin spectator view read `correct_answer`, but the server sends
 * `correct_artist` / `correct_movie`, and never rendered the PLAYING options.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const JS = join(dirname(fileURLToPath(import.meta.url)), '..');
const src = readFileSync(join(JS, 'admin.js'), 'utf8');
const html = readFileSync(join(JS, '..', 'admin.html'), 'utf8');

const reveal = src.slice(src.indexOf('function showAdminRevealView'));
const playing = src.slice(
    src.indexOf('function showAdminPlayingView'),
    src.indexOf('function showAdminPlayingView') + 9000,
);

describe('#3717 admin challenge spectator view', () => {
    it('reveal reads the keys the server sends', () => {
        expect(reveal).toContain('artist_challenge.correct_artist');
        expect(reveal).toContain('movie_challenge.correct_movie');
        expect(src).not.toContain('.correct_answer');
    });

    it('playing view renders both option grids that exist in admin.html', () => {
        expect(playing).toContain('renderAdminChallengeOptions');
        for (const id of ['admin-artist-challenge', 'admin-artist-options',
            'admin-movie-challenge', 'admin-movie-options']) {
            expect(playing).toContain(id);
            expect(html).toContain(`id="${id}"`);
        }
    });
});
