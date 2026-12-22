/**
 * #4002 — the TV says when the sabotage refill (#3881) happened.
 *
 * Every 7th song each player without a sabotage token gets a new one. The
 * phones showed their 💣 coming back; the TV said nothing. Design variant B: a
 * pill in the reveal header, "💣 Sabotage refill · N players", for the whole
 * reveal of that round, from `sabotage_refilled_this_round`.
 */
import { describe, it, expect } from 'vitest';
import { declaration, evaluate, locale, readSource } from './helpers/js-source.js';
import { doc, el, translator } from './helpers/mini-dom.js';

const DASHBOARD = readSource('dashboard.js');
const HTML = readSource('../dashboard.html');
const CSS = readSource('../css/dashboard.css');
const LANGS = ['de', 'en', 'es', 'fr', 'it', 'nl'];

function setup(lang = 'de') {
    const banner = el('dashboard-sabotage-refill');
    banner.classList.add('hidden');
    const label = el('dashboard-sabotage-refill-label');
    const count = el('dashboard-sabotage-refill-count');
    const fn = evaluate([declaration(DASHBOARD, 'renderSabotageRefillBanner')], 'renderSabotageRefillBanner', {
        document: doc({
            'dashboard-sabotage-refill': banner,
            'dashboard-sabotage-refill-label': label,
            'dashboard-sabotage-refill-count': count,
        }),
        utils: translator(locale(lang)),
    });
    return { fn, banner, label, count };
}

const players = (...names) => names.map((name) => ({ name }));
const ROOM = players('Mia', 'Jonas', 'Lea', 'Tom', 'Ben', 'Ana', 'Paul');

describe('#4002 sabotage refill pill on the TV', () => {
    it('names how many got a token, in the game language', () => {
        const r = setup('de');
        r.fn({ sabotage_refilled_this_round: ['Jonas', 'Lea', 'Tom', 'Ana'], players: ROOM });
        expect(r.banner.classList.contains('hidden')).toBe(false);
        expect(r.label.textContent).toBe('Sabotage-Nachschub');
        expect(r.count.textContent).toBe('· 4 Spieler');
    });

    it('uses the singular for one player', () => {
        const r = setup('en');
        r.fn({ sabotage_refilled_this_round: ['Jonas'], players: ROOM });
        expect(r.count.textContent).toBe('· 1 player');
    });

    it('says "for everyone" when every player in play got one', () => {
        const r = setup('de');
        r.fn({
            sabotage_refilled_this_round: ['Mia', 'Jonas'],
            players: [{ name: 'Mia' }, { name: 'Jonas' }, { name: 'Ben', eliminated: true }],
        });
        expect(r.label.textContent).toBe('Sabotage-Nachschub für alle');
        expect(r.count.textContent).toBe('');
    });

    it('stays hidden outside a refill reveal and clears the last one', () => {
        const r = setup('de');
        r.fn({ sabotage_refilled_this_round: ['Jonas'], players: ROOM });
        r.fn({ players: ROOM });
        expect(r.banner.classList.contains('hidden')).toBe(true);
        expect(r.label.textContent).toBe('');
        expect(r.count.textContent).toBe('');
        r.fn({ sabotage_refilled_this_round: [], players: ROOM });
        expect(r.banner.classList.contains('hidden')).toBe(true);
        r.fn({ sabotage_refilled_this_round: [null, 5], players: ROOM });
        expect(r.banner.classList.contains('hidden')).toBe(true);
    });

    it('does not depend on the halftime takeover in the same round', () => {
        const r = setup('de');
        r.fn({
            sabotage_refilled_this_round: ['Jonas'],
            comeback_granted_this_round: ['Paul', 'Ana'],
            players: ROOM,
        });
        expect(r.banner.classList.contains('hidden')).toBe(false);
        // Both renderers run in the reveal render, independently.
        expect(DASHBOARD).toMatch(/renderComebackHalftime\(data\);/);
        expect(DASHBOARD).toMatch(/renderSabotageRefillBanner\(data\);/);
    });

    it('has the strings in every locale', () => {
        for (const lang of LANGS) {
            const d = locale(lang).dashboard;
            for (const k of ['sabotageRefill', 'sabotageRefillPlayers', 'sabotageRefillPlayersOne', 'sabotageRefillAll']) {
                expect(typeof d[k], `${lang}.${k}`).toBe('string');
            }
            expect(d.sabotageRefillPlayers).toContain('{count}');
            // translated, not an English copy
            if (lang !== 'en') expect(d.sabotageRefill).not.toBe(locale('en').dashboard.sabotageRefill);
        }
    });

    it('stands in the reveal header before the countdown, as an S5-C pill', () => {
        const strip = HTML.slice(HTML.indexOf('id="dashboard-reveal"'), HTML.indexOf('reveal-broadcast'));
        expect(strip).toContain('id="dashboard-sabotage-refill" class="sd-final-banner sd-final-banner--sabotage hidden"');
        expect(strip.indexOf('id="dashboard-sabotage-refill"')).toBeLessThan(strip.indexOf('id="reveal-countdown"'));
        expect(CSS).toMatch(/\.chip-strip-end:not\(:has\(> :not\(\.hidden\)\)\) \{ display: none; \}/);
    });
});
