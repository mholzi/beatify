/**
 * #4089: the Film Buff award showed the clapper twice on the TV and the phone.
 * scoring.py sends each award's emoji and the card draws it as the icon, so the
 * translated title must not carry one too.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { locale } from './helpers/js-source.js';

const SCORING = readFileSync(new URL('../../../game/scoring.py', import.meta.url), 'utf8');
const TITLES = [...SCORING.matchAll(/_award\(\s*"(\w+)"/g)].map((m) => m[1]);

describe('#4089 award titles', () => {
    it('finds the awards scoring.py emits', () => {
        expect(TITLES).toContain('film_buff');
        expect(TITLES).toContain('speed_demon');
    });

    it.each(['de', 'en', 'es', 'fr', 'it', 'nl'])('carry no emoji of their own in %s', (lang) => {
        const { superlatives } = locale(lang);
        TITLES.forEach((title) => {
            expect(superlatives[title], title).toBeTruthy();
            expect(superlatives[title], title).not.toMatch(/\p{Extended_Pictographic}/u);
        });
    });
});
