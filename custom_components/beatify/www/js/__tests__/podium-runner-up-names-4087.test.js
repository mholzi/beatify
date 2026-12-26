/**
 * #4087: the phone game-over runner-up cards cut 7-character names to "QA-…",
 * because medal, name and score shared one row of a half-width card.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const css = readFileSync(
    fileURLToPath(new URL('../../css/styles.css', import.meta.url)),
    'utf8',
).replace(/\/\*[\s\S]*?\*\//g, '');

function ruleFor(part) {
    const selector = [2, 3]
        .map((n) => `body.theme-dark .podium-place.podium-${n}${part}`)
        .join(',\n');
    const start = css.indexOf(`\n${selector} {`);
    expect(start).toBeGreaterThan(-1);
    return css.slice(start, css.indexOf('}', start));
}

describe('#4087: runner-up cards on the phone game-over screen', () => {
    it('gives the name the full width beside the medal, score below', () => {
        expect(ruleFor('')).toMatch(/grid-template-columns:\s*auto minmax\(0, 1fr\);/);
        expect(ruleFor(' .podium-medal')).toMatch(/grid-row:\s*span 2/);
    });

    it('wraps a long name instead of truncating it', () => {
        const name = ruleFor(' .podium-name');
        expect(name).toMatch(/overflow-wrap:\s*anywhere/);
        expect(name).toMatch(/white-space:\s*normal/);
        expect(name).not.toMatch(/nowrap|ellipsis/);
    });
});
