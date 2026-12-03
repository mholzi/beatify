/**
 * #3692 — "MEDIUM SONG50% accuracy": the difficulty label and the accuracy
 * were adjacent inline spans with no text between them. Player reveal and TV
 * dashboard both need a visible separator span between the two.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const JS = join(dirname(fileURLToPath(import.meta.url)), '..');

describe('difficulty label / accuracy separator (#3692)', () => {
    for (const file of ['player-reveal.js', 'dashboard.js']) {
        it(`${file} puts a separator between label and accuracy`, () => {
            const src = readFileSync(join(JS, file), 'utf8');
            const label = src.indexOf('class="difficulty-label"');
            const sep = src.indexOf('class="difficulty-sep"');
            const acc = src.indexOf('class="difficulty-accuracy"');
            expect(label).toBeGreaterThan(-1);
            expect(sep).toBeGreaterThan(label);
            expect(acc).toBeGreaterThan(sep);
        });
    }
});
