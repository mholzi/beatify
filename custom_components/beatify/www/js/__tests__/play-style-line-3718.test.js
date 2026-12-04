/**
 * A play style keeps the core mode, so its card has to describe
 * the game that is actually picked. Classic said "Guess the year, nothing
 * else." under Title & Artist, and listed the Artist Challenge, which Title &
 * Artist hides.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

// wizard.js touches browser globals at import time.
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

const { PLAY_STYLES, playStyleLine, playStyleVisibleModes } = await import('../wizard.js');

const __dirname = dirname(fileURLToPath(import.meta.url));
const I18N = join(__dirname, '..', '..', 'i18n');
const LOCALES = ['en', 'de', 'es', 'fr', 'it', 'nl'];
const classic = PLAY_STYLES.find((s) => s.key === 'classic');

describe('#3718 Classic describes the picked core mode', () => {
    it('keeps the year line in Year mode', () => {
        expect(playStyleLine(classic, false)[0]).toBe('wizard.step4.styleClassicLine');
    });

    it('uses the title-and-artist line in Title & Artist mode', () => {
        const [key, fallback] = playStyleLine(classic, true);
        expect(key).toBe('wizard.step4.styleClassicLineTitleArtist');
        expect(fallback).not.toMatch(/year/i);
    });

    it('leaves styles without a Title & Artist line alone', () => {
        const dramatic = PLAY_STYLES.find((s) => s.key === 'dramatic');
        expect(playStyleLine(dramatic, true)[0]).toBe(dramatic.lineKey);
    });

    it.each(LOCALES)('%s has the new line', (code) => {
        const step4 = JSON.parse(readFileSync(join(I18N, `${code}.json`), 'utf8')).wizard.step4;
        expect(step4.styleClassicLineTitleArtist).toBeTruthy();
    });
});

describe('#3718 the style card lists only modes the core mode shows', () => {
    it('lists the Artist Challenge in Year mode', () => {
        expect(playStyleVisibleModes(classic, false)).toEqual(['artist']);
    });

    it('drops the Artist Challenge under Title & Artist', () => {
        expect(playStyleVisibleModes(classic, true)).toEqual([]);
    });

    it('does not change what the style turns on', () => {
        playStyleVisibleModes(classic, true);
        expect(classic.modes).toEqual(['artist']);
    });
});
