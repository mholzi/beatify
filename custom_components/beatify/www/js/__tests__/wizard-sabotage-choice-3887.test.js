/**
 * #3887 - the Sabotage three-way choice (Off / 1 per game / Refill every 7
 * songs) lives in the wizard's "More settings" sheet, where the host actually
 * sets Sabotage. The hidden legacy admin chips were unreachable.
 */
import { describe, it, expect } from 'vitest';
import { readSource, locale } from './helpers/js-source.js';

global.window = global.window || {
    BeatifyUtils: { t: (key) => key },
    localStorage: { getItem: () => null, setItem: () => {} },
    matchMedia: () => ({ matches: true, addEventListener: () => {} }),
    location: { search: '' },
};
global.localStorage = global.localStorage || global.window.localStorage;
global.document = global.document || {
    getElementById: () => null,
    querySelector: () => null,
    querySelectorAll: () => [],
    createElement: () => ({ classList: { add() {}, remove() {}, toggle() {} }, style: {} }),
    body: { classList: { add() {}, remove() {} } },
};

const { sabotageModeFromFlags, sabotageFlagsFromMode, applyPlayStyle, detectPlayStyle } = await import('../wizard.js');

const WIZARD = readSource('wizard.js');
const LOCALES = ['en', 'de', 'es', 'fr', 'it', 'nl'];

describe('sabotage choice mapping', () => {
    it('maps flags to one of three modes; refill only counts while on', () => {
        expect(sabotageModeFromFlags(false, false)).toBe('off');
        expect(sabotageModeFromFlags(false, true)).toBe('off');
        expect(sabotageModeFromFlags(true, false)).toBe('once');
        expect(sabotageModeFromFlags(true, true)).toBe('refill');
    });

    it('maps a pick back to flags; Off leaves the refill choice alone', () => {
        expect(sabotageFlagsFromMode('refill')).toEqual({ enabled: true, refill: true });
        expect(sabotageFlagsFromMode('once')).toEqual({ enabled: true, refill: false });
        expect(sabotageFlagsFromMode('off')).toEqual({ enabled: false, refill: null });
    });
});

describe('wizard wiring', () => {
    it('renders the three chips in the sheet row instead of a switch', () => {
        const row = WIZARD.slice(WIZARD.indexOf('function _modeRowHtml'), WIZARD.indexOf('function _renderGameModes'));
        expect(row).toContain("m.choices === 'sabotage'");
        expect(row).toContain('_sabotageChoicesHtml(name)');
        const chips = WIZARD.slice(WIZARD.indexOf('const SABOTAGE_CHOICES'), WIZARD.indexOf('// #2692: the play styles.'));
        for (const id of ['off', 'once', 'refill']) expect(chips).toContain(`id: '${id}'`);
        for (const k of ['sabotageModeOff', 'sabotageModeOnce', 'sabotageModeRefill']) expect(chips).toContain(`admin.${k}`);
        expect(chips).toContain('data-sabotage-mode');
        // the row's switch is gone for this mode
        expect(row).toContain("choices\n        ? ''");
    });

    it('saves and restores sabotageRefill with the saved setup', () => {
        expect(WIZARD).toContain('sabotageRefill: chosenSabotageRefill');
        expect(WIZARD).toContain("typeof savedSettings.sabotageRefill === 'boolean'");
    });

    it('the card click ignores a choice row, the chips pick instead', () => {
        expect(WIZARD).toContain('if (mode.choices) return;');
        expect(WIZARD).toContain("card.querySelectorAll('[data-sabotage-mode]')");
    });

    it('the saved key is the one admin applySavedSettings reads', () => {
        expect(readSource('admin/util.js')).toContain('s.sabotageRefill');
    });

    it('play styles still drive the on/off half', () => {
        expect(applyPlayStyle('chaos')).toBe(true);
        expect(detectPlayStyle()).toBe('chaos');
        expect(applyPlayStyle('classic')).toBe(true);
        expect(detectPlayStyle()).toBe('classic');
    });
});

describe('labels exist in every language', () => {
    for (const lng of LOCALES) {
        it(`${lng} has the three chip labels`, () => {
            const admin = locale(lng).admin;
            for (const k of ['sabotageModeOff', 'sabotageModeOnce', 'sabotageModeRefill']) {
                expect(typeof admin[k]).toBe('string');
            }
        });
    }
});
