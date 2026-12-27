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
    it('stacks medal, name and score so the name gets the full card width (#4125)', () => {
        expect(ruleFor('')).toMatch(/grid-template-columns:\s*minmax\(0, 1fr\);/);
        expect(ruleFor('')).toMatch(/container-type:\s*inline-size/);
        expect(ruleFor(' .podium-medal')).not.toMatch(/grid-row/);
    });

    it('shrinks a longer name before it has to wrap (#4125)', () => {
        expect(ruleFor(' .podium-name')).toMatch(/font-size:\s*clamp\(.*cqi \/ var\(--name-len/);
        for (const file of ['../player-end.js', '../admin.js']) {
            const js = readFileSync(fileURLToPath(new URL(file, import.meta.url)), 'utf8');
            expect(js).toContain("setProperty('--name-len'");
        }
    });

    it('wraps a long name instead of truncating it', () => {
        const name = ruleFor(' .podium-name');
        expect(name).toMatch(/overflow-wrap:\s*anywhere/);
        expect(name).toMatch(/white-space:\s*normal/);
        expect(name).not.toMatch(/nowrap|ellipsis/);
    });
});

describe('#4133: winner names on the phone game-over screen', () => {
    function declarations(selector) {
        const start = css.indexOf(`\n${selector} {`);
        expect(start).toBeGreaterThan(-1);
        return css.slice(start, css.indexOf('}', start));
    }

    it('shrinks a long winner name before it has to wrap', () => {
        const card = 'body.theme-dark .podium-place.podium-1';
        expect(declarations(card)).toMatch(/container-type:\s*inline-size/);
        expect(declarations(`${card} .podium-name`)).toMatch(/font-size:\s*clamp\(.*cqi \/ var\(--name-len/);
    });

    it('does the same for joint winners', () => {
        const selector = [2, 3]
            .map((n) => `body.theme-dark .podium-place.podium-place--first.podium-${n} .podium-name`)
            .join(',\n');
        expect(declarations(selector)).toMatch(/font-size:\s*clamp\(.*cqi \/ var\(--name-len/);
    });
});
