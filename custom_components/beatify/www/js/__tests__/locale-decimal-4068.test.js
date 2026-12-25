/**
 * #4068 — decimals in localized lines follow the game language
 * ("1,5 Pkt", not "1.5 Pkt").
 */
import { describe, it, expect } from 'vitest';
import { declaration, evaluate, locale, readSource } from './helpers/js-source.js';
import { doc, el, translator } from './helpers/mini-dom.js';

const SRC = readSource('dashboard.js');
const decl = (name) => declaration(SRC, name, 'dashboard.js');
const german = () => translator(locale('de'), { lang: 'de' });

describe('localized decimals (#4068)', () => {
    it('formats per language and drops trailing zeros', () => {
        expect(german().formatNumber(1.5)).toBe('1,5');
        expect(german().formatNumber(-2.2)).toBe('-2,2');
        expect(german().formatNumber(8)).toBe('8');
        expect(german().formatNumber('1.5')).toBe('1,5');
        expect(translator(locale('en')).formatNumber(1.5)).toBe('1.5');
    });

    it('writes the TV reveal chip with a decimal comma', () => {
        const text = el(null);
        const container = el('reveal-motivational', {
            children: { '.motivational-icon': el(null), '.motivational-text': text },
        });
        evaluate(
            [decl('MOTIVATIONAL_KEYS'), decl('motivationalText'), decl('renderMotivationalMessage')],
            'renderMotivationalMessage',
            { document: doc({ 'reveal-motivational': container }), utils: german() },
        )({ message: { type: 'above', message: 'x' }, difference: 1.5 });
        expect(text.textContent).toContain('1,5 Pkt');
    });

    it('writes the TV end screen with decimal commas', () => {
        const text = el(null);
        const container = el('end-stats-comparison', {
            children: { '.stats-comparison-icon': el(null), '.stats-comparison-text': text },
        });
        evaluate(decl('renderStatsComparison'), 'renderStatsComparison', {
            document: doc({ 'end-stats-comparison': container }),
            utils: german(),
        })({ current_avg: 8.8, all_time_avg: 11, difference: -2.2 });
        expect(text.textContent).toBe('8,8 Pkt/Runde (-2,2 vs Gesamtdurchschnitt)');
    });
});
