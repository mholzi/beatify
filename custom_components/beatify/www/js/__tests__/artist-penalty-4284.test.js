/**
 * #4284 — optional minus points for a wrong Artist Challenge guess (UI bits).
 *
 * Off (or absent) must look as before; on, the phone says what a wrong guess
 * costs, the TV counts and badges it, and the totals subtract it.
 */
import { describe, it, expect } from 'vitest';
import { declaration, evaluate, locale, readSource, totalPoints } from './helpers/js-source.js';
import { doc, el, translator } from './helpers/mini-dom.js';

const GAME = readSource('player-game/artist-challenge.js');
const DASHBOARD = readSource('dashboard.js');
const LANGS = ['de', 'en', 'es', 'fr', 'it', 'nl'];

function phone(seen = null) {
    const els = {
        'artist-penalty-pill': el('artist-penalty-pill'),
        'artist-penalty-hint': el('artist-penalty-hint'),
        'tour-artist-minus': el('tour-artist-minus'),
        'tour-artist-hint': el('tour-artist-hint'),
    };
    Object.values(els).forEach((e) => e.classList.add('hidden'));
    els['tour-artist-hint'].classList.remove('hidden');
    els['tour-artist-hint'].setAttribute('data-i18n', 'onboarding.artistHint');
    const apply = evaluate(
        [
            'var penaltyOn = false; var currentGameId = null; var SEEN_KEY = "k";',
            declaration(GAME, 'firstGuessDone'),
            declaration(GAME, 'toggleHidden'),
            declaration(GAME, 'applyArtistPenaltySetting'),
        ],
        'applyArtistPenaltySetting',
        {
            document: doc(els),
            localStorage: { getItem: () => seen },
            utils: translator(locale('de')),
        },
    );
    const hidden = (id) => els[id].classList.contains('hidden');
    return { apply, els, hidden };
}

describe('#4284 phone hint', () => {
    it('shows the -2 pill, the line and the tour wording when on', () => {
        const p = phone();
        p.apply({ artist_penalty_enabled: true, game_id: 'g1' });
        expect(p.hidden('artist-penalty-pill')).toBe(false);
        expect(p.hidden('artist-penalty-hint')).toBe(false);
        expect(p.hidden('tour-artist-minus')).toBe(false);
        expect(p.els['tour-artist-hint'].textContent).toBe('+5 Bonuspunkte. Falsch: −2.');
    });

    it('drops the line after the first guess of this game, keeps the pill', () => {
        const p = phone('g1');
        p.apply({ artist_penalty_enabled: true, game_id: 'g1' });
        expect(p.hidden('artist-penalty-hint')).toBe(true);
        expect(p.hidden('artist-penalty-pill')).toBe(false);
    });

    it('brings the line back in a new game', () => {
        const p = phone('g1');
        p.apply({ artist_penalty_enabled: true, game_id: 'g2' });
        expect(p.hidden('artist-penalty-hint')).toBe(false);
    });

    it('shows nothing when off or absent', () => {
        for (const data of [{ artist_penalty_enabled: false }, {}]) {
            const p = phone();
            p.apply(data);
            expect(p.hidden('artist-penalty-pill')).toBe(true);
            expect(p.hidden('artist-penalty-hint')).toBe(true);
            expect(p.els['tour-artist-hint'].getAttribute('data-i18n')).toBe('onboarding.artistHint');
        }
    });
});

describe('#4284 TV', () => {
    function chip(players) {
        const box = el('reveal-artist-challenge');
        const render = evaluate(
            [declaration(DASHBOARD, 'renderDashboardArtistChallenge')],
            'renderDashboardArtistChallenge',
            { document: doc({ 'reveal-artist-challenge': box }), utils: translator(locale('en')) },
        );
        render({ correct_artist: 'Prince', winner: 'Anna' }, players);
        return box.innerHTML;
    }

    it('counts the wrong guessers in red', () => {
        const html = chip([{ artist_wrong_pick: 'Madonna' }, { artist_wrong_pick: 'a-ha' }, {}]);
        expect(html).toContain('reveal-ac-result--lost');
        expect(html).toContain('2 wrong −2');
    });

    it('adds no count without wrong picks', () => {
        expect(chip([{ name: 'Anna' }])).not.toContain('--lost');
    });

    function row(entry) {
        const build = evaluate(
            [declaration(DASHBOARD, 'buildLeaderboardRowHtml')],
            'buildLeaderboardRowHtml',
            { utils: translator(locale('en')) },
        );
        return build({ name: 'Ben', rank: 2, score: 41, ...entry }, [], {});
    }

    it('badges winner and wrong guesser when the penalty is on', () => {
        expect(row({ artist_penalty: 2, artist_wrong_pick: 'Madonna' })).toContain('🎤 −2');
        expect(row({ artist_penalty: 0, artist_bonus: 5 })).toContain('🎤 +5');
    });

    it('leaves the row as before when the penalty is off', () => {
        expect(row({ artist_bonus: 5 })).not.toContain('artist-badge');
    });
});

describe('#4284 totals, settings and strings', () => {
    it('subtracts the penalty from the round total', () => {
        const total = totalPoints();
        expect(total({ round_score: 8, artist_penalty: 2 })).toBe(6);
        expect(total({ artist_penalty: 2 })).toBe(-2);
        expect(total({ round_score: 8 })).toBe(8);
    });

    it('offers the wizard sub-switch with its state', () => {
        const html = evaluate(
            [declaration(readSource('wizard.js'), 'artistPenaltyRowHtml')],
            'artistPenaltyRowHtml',
            { escapeAttr: (s) => s },
        );
        const t = (_key, fallback) => fallback;
        expect(html(false, t)).toContain('aria-checked="false"');
        expect(html(true, t)).toContain('aria-checked="true"');
    });

    it('gives the wizard sub-label the colour of the other option names (#4295)', () => {
        const css = readSource('../css/styles.css').replace(/\/\*[\s\S]*?\*\//g, '');
        const colour = (selector) =>
            css.match(new RegExp(`\\n\\${selector}\\s*\\{([^}]*)\\}`))[1].match(/(?:^|;|\s)color:\s*([^;]+);/)?.[1];
        expect(colour('.wiz-mode-sub-name')).toBe(colour('.wiz-mode-title'));
        expect(colour('.wiz-mode-sub-name')).toBe('var(--color-text-white)');
    });

    it('places the penalty sub-row on its own wrapped row after the main switch (#4307)', () => {
        const wizard = readSource('wizard.js');
        const row = wizard.slice(wizard.indexOf('function _modeRowHtml('), wizard.indexOf('function _renderGameModes()'));
        expect(row.indexOf('${tail}')).toBeGreaterThan(-1);
        expect(row.indexOf('artistPenaltyRowHtml(')).toBeGreaterThan(row.indexOf('${tail}'));
        const css = readSource('../css/styles.css').replace(/\/\*[\s\S]*?\*\//g, '');
        const rowRule = css.match(/\n\.wiz-mode-card\.wiz-mode-row\s*\{([^}]*)\}/)[1];
        const subRule = css.match(/\n\.wiz-mode-sub\s*\{([^}]*)\}/)[1];
        expect(rowRule).toMatch(/flex-wrap:\s*wrap\s*;/);
        expect(subRule).toMatch(/flex:\s*0\s+0\s+100%\s*;/);
        expect(subRule).toMatch(/min-width:\s*0\s*;/);
    });

    it('ships every string in all six locales', () => {
        for (const lang of LANGS) {
            const d = locale(lang);
            for (const s of [
                d.admin.artistPenalty, d.admin.artistPenaltyHint,
                d.artistChallenge.penaltyHint, d.artistChallenge.wrongGuessPenalty,
                d.artistChallenge.youPicked, d.artistChallenge.wrongCount,
                d.reveal.breakdown.artistPenalty, d.onboarding.artistHintPenalty,
                d.wizard.step4.modeLineArtistPenalty,
            ]) expect(s).toBeTruthy();
        }
        expect(locale('en').admin.artistChallengeHint).toMatch(/^During each round/);
        expect(locale('de').admin.artistChallengeHint).toMatch(/^Während jeder Runde/);
    });
});
