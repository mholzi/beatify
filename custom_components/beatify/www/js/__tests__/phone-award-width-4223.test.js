/**
 * #4223: phone award cards were as wide as their longest line of text.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';

const CSS = readFileSync(new URL('../../css/styles.css', import.meta.url), 'utf8')
    .replace(/\/\*[\s\S]*?\*\//g, '');

describe('#4223 phone award cards', () => {
    it('share one fixed width', () => {
        const at = CSS.indexOf('\n.superlative-card {');
        expect(at).toBeGreaterThan(-1);
        expect(CSS.slice(at, CSS.indexOf('}', at))).toMatch(/flex:\s*0 0 160px/);
    });
});
