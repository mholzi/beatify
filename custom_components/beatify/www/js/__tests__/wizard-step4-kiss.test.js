/**
 * KISS option B for wizard step 4: three questions on the step (game mode,
 * play style, how long) and one summary line for everything in the "Change"
 * sheet. These tests pin the two pure helpers behind the new rows.
 */
import { describe, it, expect } from 'vitest';
import { howLongOptions, step4SummaryText } from '../wizard.js';
import { locale } from './helpers/js-source.js';

const LANGS = ['de', 'en', 'es', 'fr', 'it', 'nl'];
const tFor = (lang) => {
    const pack = locale(lang);
    return (key, fallback, params) => {
        const v = key.split('.').reduce((o, k) => (o ? o[k] : undefined), pack);
        let s = typeof v === 'string' ? v : fallback;
        for (const [k, val] of Object.entries(params || {})) s = s.replaceAll(`{${k}}`, val);
        return s;
    };
};

describe('howLongOptions', () => {
    it('offers 10, 20 and All with approximate minutes', () => {
        const opts = howLongOptions(120, 30, 0, false, tFor('en'));
        expect(opts.map((o) => o.id)).toEqual([10, 20, 0]);
        // 10 x (30s + 20s reveal) = 500s ~ 8 min
        expect(opts[0].sub).toBe('~8 min');
        expect(opts[1].sub).toBe('~17 min');
        expect(opts[2].sub).toBe('120 songs');
        expect(opts[2].active).toBe(true);
        // Every option is an icon-over-label card.
        for (const o of opts) expect(o.icon).toBeTruthy();
    });

    it('drops a preset the pool cannot fill', () => {
        const opts = howLongOptions(15, 30, 0, false, tFor('en'));
        expect(opts.map((o) => o.id)).toEqual([10, 0]);
    });

    it('marks no segment when the cap comes from the sheet (30 or Custom)', () => {
        expect(howLongOptions(120, 30, 30, false, tFor('en')).some((o) => o.active)).toBe(false);
        expect(howLongOptions(120, 30, 10, true, tFor('en')).some((o) => o.active)).toBe(false);
        expect(howLongOptions(120, 30, 10, false, tFor('en'))[0].active).toBe(true);
    });

    it('leaves the song count out when the pool is unknown', () => {
        const all = howLongOptions(0, 30, 0, false, tFor('en')).at(-1);
        expect(all.sub).toBe('');
    });
});

describe('step4SummaryText', () => {
    const base = {
        titleArtist: false, difficulty: 'normal', duration: 45, sample: 0,
        autoAdvance: 0, language: 'en', maxRounds: 0, roundsShown: true,
    };

    it('lists difficulty, time, auto-advance and language', () => {
        const s = step4SummaryText(base, tFor('en'));
        expect(s.startsWith('Normal · 45s')).toBe(true);
        expect(s.endsWith(' · EN')).toBe(true);
        expect(s).toMatch(/Auto-advance/);
    });

    it('leaves difficulty out under Title & Artist', () => {
        const s = step4SummaryText({ ...base, titleArtist: true }, tFor('en'));
        expect(s.startsWith('45s')).toBe(true);
    });

    it('names the round cap only when the How long row cannot show it', () => {
        expect(step4SummaryText({ ...base, maxRounds: 30, roundsShown: false }, tFor('en'))).toMatch(/30 rounds/);
        expect(step4SummaryText({ ...base, maxRounds: 10, roundsShown: true }, tFor('en'))).not.toMatch(/rounds/);
    });
});

describe('step 4 strings', () => {
    const KEYS = ['modeYearShort', 'howLong', 'howLongMinutes', 'howLongSongs', 'change',
        'moreTitle', 'moreDone', 'summaryAutoAdvance', 'styleCustomLine'];
    it.each(LANGS)('%s: every new key is translated', (lang) => {
        const step4 = locale(lang).wizard.step4;
        for (const k of KEYS) expect(step4[k]?.trim(), k).toBeTruthy();
        expect(step4.howLongMinutes).toContain('{min}');
        expect(step4.howLongSongs).toContain('{n}');
        expect(step4.summaryAutoAdvance).toContain('{value}');
    });
});
