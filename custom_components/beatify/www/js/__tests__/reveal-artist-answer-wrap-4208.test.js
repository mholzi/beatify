/**
 * #4208 — the phone reveal cut the artist challenge answer to "Adriano C…".
 * The environment is plain node (no layout engine), so this pins the CSS that
 * lets the answer wrap and the winner pill move to a second line.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const WWW = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const css = readFileSync(resolve(WWW, 'css/styles.css'), 'utf8');

/** Declarations of the rule with exactly this selector, comments stripped. */
function rule(selector) {
    const plain = css.replace(/\/\*[\s\S]*?\*\//g, '');
    const escaped = selector.replace(/[.#]/g, '\\$&');
    const match = plain.match(new RegExp(`(?:^|\\})\\s*${escaped}\\s*\\{([^}]*)\\}`));
    expect(match, `missing rule ${selector}`).not.toBeNull();
    return match[1];
}

describe('phone reveal artist answer (#4208)', () => {
    it('wraps the correct artist instead of truncating it', () => {
        const name = rule('#reveal-view .artist-guess-name');
        expect(name).not.toMatch(/text-overflow|nowrap|overflow:\s*hidden|line-clamp/);
        expect(name).toMatch(/overflow-wrap:\s*anywhere/);
    });

    it('lets the pill move to a second line and wrap a long winner name', () => {
        expect(rule('#reveal-view .artist-guess-row')).toMatch(/flex-wrap:\s*wrap/);
        const pill = rule('#reveal-view .artist-reveal-winner');
        expect(pill).not.toMatch(/nowrap|flex-shrink:\s*0/);
        expect(pill).toMatch(/max-width:\s*100%/);
    });
});
