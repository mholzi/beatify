/**
 * KISS screen simplification, option B for the "More settings" sheet behind
 * "Change" on wizard step 4.
 *
 * The sheet is three groups (Scoring / Timing / Extras). Difficulty is the
 * step 4 icon card with a short scoring line, the timing rows are segments,
 * the 10/20/All round presets moved to "How long?" on step 4 and only a
 * custom-rounds stepper is left, the language is one picker row, and the
 * eleven switches sit open in four themes. The ids the wizard renders into
 * stay what they were.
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

const { MODE_GROUPS, groupModes, stepRoundCount, difficultyShortLine } = await import('../wizard.js');
const { MIN_ROUNDS } = await import('../round-count.js');

const LOCALES = ['en', 'de', 'es', 'fr', 'it', 'nl'];
const HTML = readSource('../admin.html');
const WIZARD = readSource('wizard.js');
const sheet = HTML.slice(HTML.indexOf('id="wiz-more-sheet"'), HTML.indexOf('wiz-more-done'));
const lookup = (dict) => (key, fallback) =>
    key.split('.').reduce((node, part) => (node && typeof node === 'object' ? node[part] : undefined), dict) ?? fallback;

/** The mode keys in GAME_MODES, each with the theme it names. */
const MODES = [...WIZARD.matchAll(/\n {8}key: '(\w+)',\n {8}group: '(\w+)',/g)]
    .map(([, key, group]) => ({ key, group }));

describe('the sheet layout', () => {
    it('has the three groups in order, as eyebrow headings', () => {
        const at = ['groupScoring', 'groupTiming', 'groupExtras']
            .map((k) => sheet.indexOf(`data-i18n="wizard.step4.${k}"`));
        expect(at.every((i) => i > -1)).toBe(true);
        expect([...at].sort((a, b) => a - b)).toEqual(at);
        expect(sheet.match(/class="wiz-set-eyebrow"/g)).toHaveLength(3);
    });

    it('keeps every id the wizard renders into', () => {
        for (const id of [
            'wiz-difficulty', 'wiz-difficulty-hint', 'wiz-difficulty-summary',
            'wiz-timer', 'wiz-sample', 'wiz-sample-hint', 'wiz-rounds', 'wiz-rounds-custom',
            'wiz-rounds-custom-label', 'wiz-rounds-hint', 'wiz-autoadvance', 'wiz-language', 'wiz-modes',
        ]) {
            expect(sheet, id).toContain(`id="${id}"`);
        }
    });

    it('puts difficulty under Scoring, timing and rounds under Timing, language and switches under Extras', () => {
        const pos = (s) => sheet.indexOf(s);
        expect(pos('id="wiz-difficulty"')).toBeLessThan(pos('wizard.step4.groupTiming'));
        for (const id of ['wiz-timer', 'wiz-sample', 'wiz-autoadvance', 'wiz-rounds']) {
            expect(pos(`id="${id}"`)).toBeGreaterThan(pos('wizard.step4.groupTiming'));
            expect(pos(`id="${id}"`)).toBeLessThan(pos('wizard.step4.groupExtras'));
        }
        expect(pos('id="wiz-language"')).toBeGreaterThan(pos('wizard.step4.groupExtras'));
        expect(pos('id="wiz-modes"')).toBeGreaterThan(pos('id="wiz-language"'));
    });

    it('offers no round presets in the sheet any more, only the stepper', () => {
        expect(sheet).toContain('data-rounds-step="-1"');
        expect(sheet).toContain('data-rounds-step="1"');
        const render = WIZARD.slice(WIZARD.indexOf('function _renderRounds()'), WIZARD.indexOf('// Icons for the "How long?" cards'));
        expect(render).not.toContain('roundCountOptions');
        expect(render).not.toContain('wiz-chip');
    });

    it('has no fold in front of the switches', () => {
        expect(sheet).not.toContain('wiz-modes-toggle');
        expect(sheet).not.toMatch(/id="wiz-modes"[^>]*hidden/);
    });

    it('picks the language from a select, not six chips', () => {
        expect(sheet).toMatch(/<label class="wiz-set-label" for="wiz-language-select">/);
        expect(sheet).toContain('<select id="wiz-language-select"');
    });
});

describe('the four themes', () => {
    it('cover all eleven switches, each in exactly one theme', () => {
        expect(MODES).toHaveLength(11);
        const known = MODE_GROUPS.map((g) => g.key);
        for (const m of MODES) expect(known, m.key).toContain(m.group);
        const grouped = groupModes(MODES).flatMap((g) => g.modes.map((m) => m.key));
        expect(grouped.sort()).toEqual(MODES.map((m) => m.key).sort());
    });

    it('follow the mockup', () => {
        const byTheme = Object.fromEntries(groupModes(MODES).map((g) => [g.group.key, g.modes.map((m) => m.key)]));
        expect(byTheme).toEqual({
            bonus: ['artist', 'movie'],
            twists: ['intro', 'closest', 'suddenDeath'],
            close: ['rampupOrder', 'finaleDouble', 'finaleTiebreaker', 'comebackToken'],
            mess: ['betScaling', 'sabotage'],
        });
    });

    it('leave out a theme with no visible switch', () => {
        const out = groupModes(MODES.filter((m) => m.group !== 'bonus'));
        expect(out.map((g) => g.group.key)).toEqual(['twists', 'close', 'mess']);
    });

    it('keep the Sudden Death player lock', () => {
        const row = WIZARD.slice(WIZARD.indexOf('function _modeRowHtml('), WIZARD.indexOf('function _renderGameModes()'));
        expect(row).toContain("m.key === 'suddenDeath' && suddenDeathDisabled");
        expect(row).toContain('admin.suddenDeathDisabledGate');
        expect(row).toContain('disabled');
        const render = WIZARD.slice(WIZARD.indexOf('function _renderGameModes()'), WIZARD.indexOf('// KISS (sheet option B): the icon for each difficulty card.'));
        expect(render).toContain('if (suddenDeathDisabled) chosenSuddenDeath = false;');
        expect(render).toContain("if (mode.key === 'suddenDeath' && suddenDeathDisabled) return;");
    });
});

describe('the difficulty cards', () => {
    const t = lookup(locale('en'));
    it('show the widest band that still scores', () => {
        expect(difficultyShortLine('easy', t)).toBe('±10 yrs');
        expect(difficultyShortLine('normal', t)).toBe('±5 yrs');
        expect(difficultyShortLine('hard', t)).toBe('±2 yrs');
    });
});

describe('the custom rounds stepper', () => {
    it('steps by five from a cap', () => {
        expect(stepRoundCount(30, 1, 120)).toBe(35);
        expect(stepRoundCount(30, -1, 120)).toBe(25);
        expect(stepRoundCount(23, 1, 120)).toBe(25);
        expect(stepRoundCount(23, -1, 120)).toBe(20);
    });

    it('never goes under the floor', () => {
        expect(stepRoundCount(MIN_ROUNDS, -1, 120)).toBe(MIN_ROUNDS);
        expect(stepRoundCount(12, -1, 120)).toBe(MIN_ROUNDS);
    });

    it('turns a cap at or above the pool into "all songs"', () => {
        expect(stepRoundCount(115, 1, 120)).toBe(0);
        expect(stepRoundCount(0, 1, 120)).toBe(0);
    });

    it('steps down from "all songs" starting at the pool', () => {
        expect(stepRoundCount(0, -1, 120)).toBe(115);
        expect(stepRoundCount(0, -1, 12)).toBe(MIN_ROUNDS);
        // Unknown pool: start below the largest preset band.
        expect(stepRoundCount(0, -1, 0)).toBe(30);
    });
});

describe('the new strings', () => {
    const KEYS = [
        'groupScoring', 'groupTiming', 'groupExtras', 'timeToGuess', 'songPlays', 'nextRound',
        'nextRoundTap', 'customRounds', 'roundsFewer', 'roundsMore', 'announcements', 'secondsAria',
        'sampleAll', 'difficultyShort', 'themeBonus', 'themeTwists', 'themeClose', 'themeMess',
        'modeNameMovie', 'modeNameRampup', 'modeNameTiebreaker', 'modeNameBetScaling',
        'modeLineArtist', 'modeLineMovie', 'modeLineIntro', 'modeLineClosest', 'modeLineSuddenDeath',
        'modeLineRampup', 'modeLineFinaleDouble', 'modeLineTiebreaker', 'modeLineComeback',
        'modeLineBetScaling', 'modeLineSabotage',
    ];

    it.each(LOCALES)('%s carries every key', (code) => {
        const step4 = locale(code).wizard.step4;
        for (const k of KEYS) expect(step4[k], `${code} ${k}`).toBeTruthy();
    });

    it.each(LOCALES)('%s keeps the placeholders', (code) => {
        const step4 = locale(code).wizard.step4;
        expect(step4.secondsAria).toContain('{n}');
        expect(step4.difficultyShort).toContain('{n}');
        expect(step4.modeLineSuddenDeath).toContain('{min}');
    });

    it('every key the wizard names exists in English', () => {
        const used = new Set([...WIZARD.matchAll(/'wizard\.step4\.(\w+)'/g)].map((m) => m[1]));
        const en = locale('en').wizard.step4;
        for (const k of used) expect(en[k], k).toBeTruthy();
    });
});
