/**
 * #3889 — an award held jointly names everyone ("A, B"); the tile gets the
 * --joint modifier so the names wrap instead of being cut. TV and phone.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { WWW_DIR } from './helpers/js-source.js';

const read = (...p) => readFileSync(join(WWW_DIR, ...p), 'utf8');

describe('#3889 — joint award tiles', () => {
    for (const file of ['dashboard.js', 'player-end.js']) {
        it(`${file} marks multi-holder tiles`, () => {
            const src = read('js', file);
            expect(src).toMatch(/player_names && award\.player_names\.length > 1 \? ' superlative-player--joint'/);
        });
    }
    it('the TV stylesheet lets joint names wrap to two lines', () => {
        expect(read('css', 'dashboard.css')).toMatch(/\.superlative-player--joint \{[^}]*-webkit-line-clamp: 2/);
    });
    it('the phone stylesheet lets joint names wrap', () => {
        expect(read('css', 'styles.css')).toMatch(/\.superlative-player--joint \{[^}]*overflow-wrap: anywhere/);
    });
});
