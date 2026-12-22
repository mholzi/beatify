/**
 * #4032: German award titles were cut with an ellipsis on the TV end screen.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';

const CSS = readFileSync(new URL('../../css/dashboard.css', import.meta.url), 'utf8')
    .replace(/\/\*[\s\S]*?\*\//g, '');

function rule(selector) {
    const at = CSS.indexOf(selector + ' {');
    expect(at, selector).toBeGreaterThan(-1);
    return CSS.slice(at, CSS.indexOf('}', at));
}

describe('#4032 TV award titles', () => {
    it('are never truncated', () => {
        const title = rule('.end-stage-layout .superlative-title');
        expect(title).not.toMatch(/ellipsis|nowrap/);
        expect(title).toMatch(/white-space:\s*normal/);
    });

    it('span the value column', () => {
        expect(rule('.end-stage-layout .superlative-card'))
            .toContain('"emoji title title" "emoji player value"');
    });
});
