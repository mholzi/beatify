/**
 * #4222: with the intro / closest-wins badges hidden, grid auto-placement moved
 * the TV round pill into the first 1fr column and stretched it to ~700 px.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const css = readFileSync(resolve(__dirname, '../../css/dashboard.css'), 'utf8');

describe('#4222 TV chip strip slots', () => {
    it('pins the round pill to the middle column in both phases', () => {
        expect(css).toContain('.dashboard-chip-strip > .chip-round { grid-column: 2; grid-row: 1; }');
    });

    it('pins the submissions meter to the right column', () => {
        expect(css).toContain('.dashboard-chip-strip > .chip-meter { grid-column: 3; grid-row: 1; }');
    });
});
