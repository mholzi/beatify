/** #3831: late joiner in REVEAL sees no "MISSED IT" face and no score row. */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { totalPoints } from './helpers/js-source.js';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const __dirname = dirname(fileURLToPath(import.meta.url));
const EN = JSON.parse(readFileSync(join(__dirname, '..', '..', 'i18n', 'en.json'), 'utf8'));

function makeEl(id, extraClasses) {
    const classes = new Set(extraClasses || []);
    const el = {
        id,
        textContent: '',
        innerHTML: '',
        _attrs: {},
        _parent: null,
        get className() { return [...classes].join(' '); },
        set className(v) {
            classes.clear();
            String(v).split(/\s+/).filter(Boolean).forEach((c) => classes.add(c));
        },
        classList: {
            add: (...c) => c.forEach((x) => classes.add(x)),
            remove: (...c) => c.forEach((x) => classes.delete(x)),
            contains: (c) => classes.has(c),
            toggle: (c, on) => {
                const want = on === undefined ? !classes.has(c) : on;
                if (want) classes.add(c); else classes.delete(c);
                return classes.has(c);
            },
        },
        setAttribute: (k, v) => { el._attrs[k] = v; },
        getAttribute: (k) => el._attrs[k],
        querySelector: () => null,
        closest: (sel) => (sel === '.duel-gap' ? el._parent : null),
    };
    return el;
}

// Populated per test; the real player-utils.js touches the DOM at module load.
let els = {};
let scoreRow = null;
global.window = {
    BeatifyUtils: {
        computeTotalPoints: totalPoints(),
        t: (key, params) => {
            const v = key.split('.').reduce((n, p) => (n && typeof n === 'object' ? n[p] : undefined), EN);
            if (v === undefined) return key;
            if (typeof v === 'string' && params) {
                return Object.keys(params).reduce((s, p) => s.replace(new RegExp(`\\{${p}\\}`, 'g'), params[p]), v);
            }
            return v;
        },
        getLocalizedSongField: (song, field) => (song ? song[field] : undefined),
    },
    matchMedia: () => ({ matches: true, addEventListener: () => {} }),
    // player-utils.js reads window.location.search at module load (state.gameId);
    // importOriginal() below evaluates the real module, so it has to be there.
    location: { search: '', protocol: 'http:', host: 'ha.local', origin: 'http://ha.local' },
};
global.WebSocket = { OPEN: 1 };
global.document = {
    getElementById: (id) => (els && els[id]) || null,
    querySelector: () => null,
};

const mockState = { playerName: 'Alice', lastDifficulty: '', lastRevealContext: null };
vi.mock('../player-utils.js', async (importOriginal) => {
    const real = await importOriginal();
    return {
        state: mockState,
        escapeHtml: (s) => String(s),
        prefersReducedMotion: () => true,
        animateValue: () => {},
        previousState: {},
        isPreviousStateInitialized: () => false,
        AnimationUtils: {},
        triggerConfetti: () => {},
        stopConfetti: () => {},
        isTitleArtistMode: (data) => !!(data && data.title_artist_mode),
        isTitleArtistRaceMode: (data) => !!(data && data.title_artist_mode && data.title_artist_race_mode),
        createModalFocusTrap: () => ({}),
        // the classifier under test is the REAL one
        classifyYearsOff: real.classifyYearsOff,
        DIFFICULTY_SCORING: real.DIFFICULTY_SCORING,
    };
});
vi.mock('../player-game.js', () => ({
    updateLeaderboard: () => {},
    renderArtistReveal: () => {},
    renderMovieReveal: () => {},
}));

const { updateRevealView, stopRevealCountdown } = await import('../player-reveal.js');

beforeEach(() => {
    const gap = makeEl('duel-gap-wrapper', ['duel-gap']);
    const gapCount = makeEl('duel-gap-count');
    gapCount._parent = gap;
    scoreRow = makeEl('score-row', []);
    const ptsEl = makeEl('reveal-total-pts');
    ptsEl.closest = (sel) => (sel === '.score-row' ? scoreRow : null);
    els = {
        'reveal-round': makeEl('reveal-round'),
        'reveal-total': makeEl('reveal-total'),
        'reveal-emotion': makeEl('reveal-emotion'),
        'duel-your-year': makeEl('duel-your-year'),
        'duel-gap-count': gapCount,
        'duel-gap-unit': makeEl('duel-gap-unit'),
        _gap: gap,
        'reveal-total-pts': ptsEl,
    };
    mockState.playerName = 'Alice';
    mockState.lastDifficulty = '';
});

afterEach(() => stopRevealCountdown());


function reveal(player) {
    updateRevealView({
        round: 1,
        total_rounds: 10,
        difficulty: 'normal',
        song: { title: 'Africa', artist: 'Toto', year: 1978 },
        players: [Object.assign({ name: 'Alice', is_admin: false, guess: null, years_off: null, missed_round: true }, player)],
    });
}

describe('#3831 late joiner reveal', () => {
    it('hides the missed verdict and the score row for a player who joined after the round', () => {
        reveal({ joined_after_round: true });
        expect(els['reveal-emotion'].className).toContain('hidden');
        expect(els['reveal-emotion'].className).not.toContain('reveal-emotion--missed');
        expect(scoreRow.classList.contains('hidden')).toBe(true);
    });

    it('still shows the missed verdict for a player who had the round', () => {
        reveal({ joined_after_round: false });
        expect(els['reveal-emotion'].className).toContain('reveal-emotion--missed');
        expect(scoreRow.classList.contains('hidden')).toBe(false);
    });

    it('#3840: shows no green "0 years" gap badge for a late joiner who never guessed', () => {
        reveal({ joined_after_round: true, missed_round: false, years_off: 0, guess: null });
        expect(els['duel-gap-count'].textContent).toBe('—');
        expect(els['duel-gap-unit'].textContent).toBe('');
        expect(els._gap.classList.contains('duel-gap--exact')).toBe(false);
        expect(els._gap.classList.contains('duel-gap--close')).toBe(false);
    });

    it('#3840: a real exact guess still shows the green 0 gap', () => {
        reveal({ joined_after_round: false, missed_round: false, years_off: 0, guess: 1978 });
        expect(els['duel-gap-count'].textContent).toBe('0');
        expect(els._gap.classList.contains('duel-gap--exact')).toBe(true);
    });
});
