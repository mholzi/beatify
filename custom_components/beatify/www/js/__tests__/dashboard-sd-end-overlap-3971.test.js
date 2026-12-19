/**
 * #3971: in Sudden Death the "Last One Standing" hero pushed the end-screen
 * header down into the podium (crown and avatar covered "GAME OVER!").
 *
 * jsdom has no layout engine, so the measured fix (crown top vs header bottom
 * at 1080p, 720p and with 18 players, checked in a headless Chromium) cannot be
 * asserted here. These tests pin the rules that produce it: the compact hero
 * and the scaled podium apply only while the hero is shown, and a normal end
 * screen matches none of them.
 */
import { describe, it, expect } from 'vitest';
import { readSource } from './helpers/js-source.js';

const CSS = readSource('../css/dashboard.css');
const SHOWN = '.end-stage-layout > .sd-last-standing:not(.hidden)';
const HAS_SHOWN = '.end-stage-layout:has(> .sd-last-standing:not(.hidden))';

function rule(selector) {
    const start = CSS.indexOf(selector + ' {');
    expect(start, `rule for ${selector}`).toBeGreaterThan(-1);
    return CSS.slice(start, CSS.indexOf('}', start));
}

describe('#3971 Sudden Death end screen: header and podium do not overlap', () => {
    it('turns the hero into a compact row only while it is shown', () => {
        const r = rule(SHOWN);
        expect(r).toMatch(/flex-direction:\s*row/);
        expect(r).toMatch(/flex-wrap:\s*wrap/);
    });

    it('keeps the points-ending sub-line on its own row', () => {
        expect(rule(`${SHOWN} .sd-last-standing__sub`)).toMatch(/flex:\s*0 0 100%/);
    });

    it('scales the podium stage down while the hero is shown, more with a dense list', () => {
        const zoom = (sel) => parseFloat(rule(sel).match(/zoom:\s*([\d.]+)/)[1]);
        const base = zoom(`${HAS_SHOWN} .end-podium-wrap`);
        const dense = zoom(`${HAS_SHOWN} .end-podium-wrap:has(.end-rest--dense)`);
        expect(base).toBeLessThan(1);
        expect(dense).toBeLessThan(base);
    });

    it('does not touch the podium without the hero', () => {
        const zooms = CSS.match(/[^{}]*\.end-podium-wrap[^{}]*\{[^}]*zoom:/g) || [];
        expect(zooms.length).toBeGreaterThan(0);
        for (const z of zooms) expect(z).toContain('.sd-last-standing:not(.hidden)');
    });
});
