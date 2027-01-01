/**
 * #3987: "How long?" kept the song count of an earlier selection. Step 4 was
 * drawn when the wizard was set up and after a click inside it, never when it
 * was entered. After going back and choosing another service or playlist, the
 * count, the minutes and the round presets were those of the old pick.
 *
 * Runs the shipped `_showFrame`, `_renderGameMode` and `_renderHowLong` with
 * the shipped helpers. Only the other step 4 renderers are stubbed: they do
 * not depend on the playlist pick.
 */
import { describe, it, expect } from 'vitest';
import { howLongOptions, playlistPathsForProvider } from '../wizard.js';
import { availableSongs, clampRoundCount } from '../round-count.js';
import { declaration, readSource } from './helpers/js-source.js';

const src = readSource('wizard.js');
const PLAYLISTS = [
    { path: '/p/80s.json', name: '80s Hits', song_count: 267 },
    { path: '/p/rock.json', name: 'Rock', song_count: 42 },
];

/**
 * Whole top-level function, up to its closing brace at column 0. `declaration`
 * would stop at the `{}` of `opts = {}` in the signature of `_showFrame`.
 */
function topLevel(name) {
    const at = src.indexOf(`\nexport function ${name}(`);
    const from = at === -1 ? src.indexOf(`\nfunction ${name}(`) : at;
    if (from === -1) throw new Error(`wizard.js no longer declares ${name}`);
    const end = src.indexOf('\n}\n', from);
    return src.slice(from + 1, end + 2).replace(/^export\s+/, '');
}

/** One wizard "world": the closure the render functions share. */
function world() {
    const howlong = { innerHTML: '', querySelectorAll: () => [] };
    const other = [];
    const stub = (name) => () => { other.push(name); };
    const scope = {
        document: {
            getElementById: (id) => (id === 'wiz-howlong' ? howlong : null),
            querySelectorAll: () => [],
            body: { classList: { remove() {}, add() {} } },
        },
        localStorage: { setItem() {} },
        DURATIONS: [], NEXT_ROUND_SEGMENTS: [], normalizeRevealAutoAdvance: (v) => v,
        window: {},
        LS_WIZARD_STATE: 'beatify_wizard_state',
        TOTAL_STEPS: 6,
        howLongOptions, availableSongs, clampRoundCount, playlistPathsForProvider,
        escapeText: (s) => String(s),
        escapeAttr: (s) => String(s),
        _t: (key, fallback, params) => {
            let s = fallback;
            for (const [k, v] of Object.entries(params || {})) s = s.replaceAll(`{${k}}`, v);
            return s;
        },
        isBrowserTargetId: () => false,
        wizardStepDirection: () => null,
        _reducedMotion: () => true,
        _closeMoreSheet() {},
        _syncStep3Mode() {},
        _setProgress() {},
        _updateCta() {},
        _syncBackGuard() {},
        _persistGameSettings() {},
    };
    for (const n of ['_renderCoreMode', '_renderRaceToggle', '_renderDifficulty', '_renderChipGroup',
        '_renderTimer', '_renderSampleDuration', '_renderRounds', '_renderLanguagePicker', '_renderGameModes',
        '_renderPlayStyles', '_renderMoreSummary', '_wireMoreSheet']) scope[n] = stub(n);
    const names = Object.keys(scope);
    const body = `'use strict';
let chosenProvider = 'spotify', chosenSpeaker = 'media_player.esszimmer', currentStep = 3;
let chosenPlaylists = new Set(), cachedStatus = null;
let chosenDuration = 30, chosenMaxRounds = 0, chosenRevealAutoAdvance = 0, chosenLanguage = 'en';
${declaration(src, '_chosenPlaylistPaths', 'wizard.js')}
${declaration(src, '_renderHowLong', 'wizard.js')}
${declaration(src, '_renderGameMode', 'wizard.js')}
${topLevel('_showFrame')}
return {
    showFrame: _showFrame,
    setup: _renderGameMode,  // what start() does before the first frame
    pick(provider, paths) { chosenProvider = provider; chosenPlaylists = new Set(paths); },
    loadStatus(playlists) { cachedStatus = { playlists }; },
    setCap(n) { chosenMaxRounds = n; },
    step: () => currentStep,
};`;
    const api = new Function(...names, body)(...names.map((k) => scope[k]));
    return { ...api, howlong, other };
}

/** The "All" card as the host reads it. */
const allCard = (w) => (/songs/.test(w.howlong.innerHTML) ? w.howlong.innerHTML.match(/(\d+) songs/)[1] : null);

describe('step 4 is drawn on entry (#3987)', () => {
    it('follows service and playlist picks made after the first visit', () => {
        const w = world();
        w.loadStatus(PLAYLISTS);

        w.pick('spotify', ['/p/80s.json']);
        w.setup();
        w.showFrame(4);
        expect(allCard(w)).toBe('267');

        w.showFrame(2);
        w.pick('ma_library', ['/p/80s.json']);
        w.showFrame(4);
        expect(allCard(w)).toBeNull();

        w.showFrame(2);
        w.pick('spotify', ['/p/80s.json']);
        w.showFrame(4);
        expect(allCard(w)).toBe('267');

        w.showFrame(3);
        w.pick('spotify', ['/p/rock.json']);
        w.showFrame(4);
        expect(allCard(w)).toBe('42');
    });

    it('also draws the rest of step 4, and only when step 4 is entered', () => {
        const w = world();
        w.loadStatus(PLAYLISTS);
        w.pick('spotify', ['/p/80s.json']);
        w.showFrame(3);
        expect(w.other).toEqual([]);
        w.showFrame(4);
        expect(w.other).toContain('_renderMoreSummary');
        expect(w.other).toContain('_renderRounds');
    });

    it('resuming at step 4 before the status has loaded neither throws nor invents a count', () => {
        const w = world();
        w.pick('spotify', ['/p/80s.json']);
        w.setup();
        expect(() => w.showFrame(4, { instant: true })).not.toThrow();
        expect(w.step()).toBe(4);
        expect(allCard(w)).toBeNull();
        w.loadStatus(PLAYLISTS);
        w.showFrame(4, { instant: true });
        expect(allCard(w)).toBe('267');
    });

    it('keeps the chosen round cap while redrawing', () => {
        const w = world();
        w.loadStatus(PLAYLISTS);
        w.pick('spotify', ['/p/80s.json']);
        w.setCap(20);
        w.setup();
        w.showFrame(4);
        expect(w.howlong.innerHTML).toMatch(/data-howlong="20"[^>]*aria-pressed="true"/);
        w.showFrame(3);
        w.showFrame(4);
        expect(w.howlong.innerHTML).toMatch(/data-howlong="20"[^>]*aria-pressed="true"/);
    });
});
