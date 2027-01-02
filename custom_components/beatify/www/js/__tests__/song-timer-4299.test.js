/**
 * #4299 / #4294 — the "♪ Song" round timer and the preview-speaker cap.
 *
 * "♪ Song" is round_duration 0: no countdown, the round waits for everyone.
 * "TV screen" and "This phone" play 30-second previews, so there 45, 60 and
 * "♪ Song" are greyed out and a longer pick falls back to 30. The wizard chip
 * markup and hints, the "Change for the next round" hint, the TV's "Waiting for"
 * line and the room notice are checked here; the shared rules live in
 * game-constants.js.
 */
import { describe, it, expect, beforeEach } from 'vitest';
import { timerChipsHtml, timerHintText, timerSummaryLabel } from '../wizard.js';
import {
    BROWSER_PREVIEW_SECONDS,
    ROUND_DURATION_SONG,
    effectiveRoundTimer,
    isPreviewSpeaker,
    isSongTimer,
    timerUnavailable,
} from '../game-constants.js';
import { activeSampleDuration, normalizeRoundDuration, roundTimerLabel } from '../admin/util.js';
import { readFileSync } from 'node:fs';
import { declaration, evaluate, locale, readSource } from './helpers/js-source.js';
import { translator } from './helpers/mini-dom.js';

global.window = global.window || {};
await import('../utils.js');
const { roundSettingsTimerHint } = await import('../round-settings.js');
const U = global.window.BeatifyUtils;

const LOCALES = ['en', 'de', 'es', 'fr', 'it', 'nl'];
const lookup = (dict) => (key, fallback) =>
    key.split('.').reduce((node, part) => (node && typeof node === 'object' ? node[part] : undefined), dict) ?? fallback;
const t = lookup(locale('en'));

function setLocale(lang) {
    global.BeatifyI18n = translator(locale(lang));
    global.window.BeatifyI18n = global.BeatifyI18n;
}

function chips(html) {
    return [...html.matchAll(/<button([^>]*)>([^<]*)<\/button>/g)].map(([, attrs, label]) => ({
        value: Number(/data-value="(\d+)"/.exec(attrs)[1]),
        label,
        active: /class="wiz-chip active"/.test(attrs),
        disabled: /\sdisabled\b/.test(attrs),
    }));
}

describe('shared timer rules', () => {
    it('0 is the song timer, nothing else is', () => {
        expect(ROUND_DURATION_SONG).toBe(0);
        expect(isSongTimer(0)).toBe(true);
        for (const other of [30, '0', null, undefined, NaN]) expect(isSongTimer(other)).toBe(false);
    });

    it('knows the two preview speakers', () => {
        expect(isPreviewSpeaker('beatify_browser.tv')).toBe(true);
        expect(isPreviewSpeaker('beatify_browser.phone')).toBe(true);
        expect(isPreviewSpeaker('media_player.kitchen')).toBe(false);
    });

    it('caps a preview speaker at 30 s and leaves real speakers alone', () => {
        for (const pick of [45, 60, ROUND_DURATION_SONG]) {
            expect(timerUnavailable(pick, true)).toBe(true);
            expect(effectiveRoundTimer(pick, true)).toBe(BROWSER_PREVIEW_SECONDS);
            expect(timerUnavailable(pick, false)).toBe(false);
            expect(effectiveRoundTimer(pick, false)).toBe(pick);
        }
        expect(timerUnavailable(30, true)).toBe(false);
        expect(effectiveRoundTimer(30, true)).toBe(30);
    });
});

describe('wizard "Time to guess" chips', () => {
    it('offers ♪ Song after the seconds', () => {
        const list = chips(timerChipsHtml(45, false, t));
        expect(list.map((c) => c.value)).toEqual([15, 30, 45, 60, 0]);
        expect(list[4].label).toBe('♪ Song');
        expect(list.every((c) => !c.disabled)).toBe(true);
        expect(list.find((c) => c.active).value).toBe(45);
    });

    it('marks ♪ Song chosen', () => {
        const list = chips(timerChipsHtml(0, false, t));
        expect(list.find((c) => c.active).value).toBe(0);
    });

    it('greys out 45, 60 and ♪ Song on a preview speaker and shows 30 chosen', () => {
        const list = chips(timerChipsHtml(0, true, t));
        expect(list.filter((c) => c.disabled).map((c) => c.value)).toEqual([45, 60, 0]);
        expect(list.find((c) => c.active).value).toBe(30);
    });

    it('explains the song timer and the preview cap', () => {
        expect(timerHintText(45, false, t)).toEqual({ text: '', warn: false });
        expect(timerHintText(0, false, t)).toEqual({
            text: 'The song plays to the end. The round ends once everyone has answered.',
            warn: false,
        });
        expect(timerHintText(0, true, t)).toEqual({
            text: 'TV screen and This phone play 30-second previews, so a round lasts at most 30 s.',
            warn: true,
        });
    });

    it('names ♪ Song in the summary', () => {
        expect(timerSummaryLabel(0, t)).toBe('♪ Song');
        expect(timerSummaryLabel(45, t)).toBe('45s');
    });

    it.each(LOCALES)('every new string exists in %s', (lang) => {
        const dict = locale(lang);
        const get = (key) => key.split('.').reduce((n, p) => (n ? n[p] : undefined), dict);
        for (const key of [
            'admin.timerSong', 'admin.timerSongAria', 'admin.timerSongHint', 'admin.timerPreviewCap',
            'wizard.step4.timerSongHint', 'game.noRushChip', 'game.timerSongAria',
            'dashboard.wholeSong', 'dashboard.waitingFor', 'dashboard.songWaitingCount',
            'dashboard.thinking', 'lobby.brief.dev.durationSong',
        ]) {
            expect(typeof get(key), `${lang}: ${key}`).toBe('string');
        }
    });
});

describe('"Change for the next round" hint', () => {
    beforeEach(() => setLocale('en'));

    it('is empty for a seconds timer on a real speaker', () => {
        expect(roundSettingsTimerHint(45, false)).toBe('');
    });

    it('describes the song timer', () => {
        expect(roundSettingsTimerHint(0, false))
            .toBe('Song: the song plays to the end, the round ends once everyone has answered.');
    });

    it('gives the preview reason on TV screen / This phone', () => {
        expect(roundSettingsTimerHint(30, true))
            .toBe('TV screen and This phone play 30-second previews, so a round lasts at most 30 s.');
    });
});

describe('TV "Waiting for" line', () => {
    const p = (name, extra = {}) => ({ name, submitted: false, ...extra });

    it('lists only players who still have to answer', () => {
        const names = U.songWaitingNames([
            p('Oliver'),
            p('Lena'),
            p('Mia', { submitted: true }),
            p('Out', { eliminated: true }),
            p('Watcher', { playoff_spectator: true }),
            p('Benched', { sat_out_by_host: true }),
        ]);
        expect(names).toEqual(['Oliver', 'Lena']);
    });

    it('names one to three players and counts from four on', () => {
        const tr = (key, params) => `${params.count} players`;
        expect(U.songWaitLabel(['Oliver'], tr)).toBe('Oliver');
        expect(U.songWaitLabel(['Oliver', 'Lena'], tr)).toBe('Oliver, Lena');
        expect(U.songWaitLabel(['A', 'B', 'C'], tr)).toBe('A, B, C');
        expect(U.songWaitLabel(['A', 'B', 'C', 'D'], tr)).toBe('4 players');
        expect(U.songWaitLabel([], tr)).toBe('');
    });
});

describe('room notice', () => {
    beforeEach(() => setLocale('en'));

    it('announces the song timer', () => {
        expect(U.roundSettingsNoticeText({ round_duration: 0 }, false)).toContain('♪ Song');
        expect(U.roundSettingsNoticeText({ round_duration: 0 }, true)).toContain('♪ Song');
    });
});

describe('admin page', () => {
    it('keeps 0 as the song timer', () => {
        expect(normalizeRoundDuration(0)).toBe(ROUND_DURATION_SONG);
        expect(roundTimerLabel(0)).toContain('♪');
        expect(roundTimerLabel(45)).toBe('45s');
    });

    it('reads no song sample on the song timer, whose round_duration is the stall guard', () => {
        const game = { song_timer: true, round_duration: 360, sample_duration: 10 };
        expect(activeSampleDuration({ currentGame: game }, 0)).toBe(0);
        const seconds = { song_timer: false, round_duration: 45, sample_duration: 10 };
        expect(activeSampleDuration({ currentGame: seconds }, 0)).toBe(10);
    });
});

describe('#4341: long names on the TV', () => {
    const src = readSource('dashboard.js');
    const element = () => ({
        children: [],
        className: '',
        own: '',
        appendChild(c) { this.children.push(c); },
        set textContent(v) { this.own = v; this.children = []; },
        get textContent() { return this.own + this.children.map((c) => c.textContent).join(''); },
    });
    const { renderSongWaitNames } = evaluate(
        [declaration(src, 'sizeSongWaitBoxes'), declaration(src, 'renderSongWaitNames')],
        '{ renderSongWaitNames }',
        { document: { createElement: element } },
    );

    it('gives every waiting name its own box', () => {
        const el = element();
        renderSongWaitNames(el, ['Maximiliane-Charlotte', 'Lena', 'Oliver']);
        expect(el.children.map((box) => box.children[0].textContent))
            .toEqual(['Maximiliane-Charlotte', 'Lena', 'Oliver']);
        expect(el.textContent).toBe('Maximiliane-Charlotte, Lena, Oliver');
    });

    it('shortens a clipped name so the comma follows it (#4345)', () => {
        const clipped = () => {
            const node = element();
            // a 10-letter box: anything longer overflows
            Object.defineProperty(node, 'clientWidth', { get: () => Math.min(node.textContent.length, 10) });
            Object.defineProperty(node, 'scrollWidth', { get: () => node.textContent.length });
            return node;
        };
        const { renderSongWaitNames: render } = evaluate(
            [declaration(src, 'sizeSongWaitBoxes'), declaration(src, 'renderSongWaitNames')],
            '{ renderSongWaitNames }',
            { document: { createElement: clipped } },
        );
        const el = element();
        render(el, ['Wilhelmine Sonnenschein', 'Lena']);
        expect(el.children.map((box) => box.children[0].textContent)).toEqual(['Wilhelmin\u2026', 'Lena']);
    });

    it('wraps the suffix under a long name instead of squeezing it (#4345)', () => {
        const css = readFileSync(new URL('../../css/dashboard.css', import.meta.url), 'utf8');
        expect(css).toMatch(/leaderboard-entry--thinking \.entry-name \{[^}]*flex-wrap: wrap;/);
        expect(css).toMatch(/\.entry-name > \.entry-name-text \{[^}]*max-width: 100%;/);
    });

    it('ellipsises the name, not the "thinking" suffix', () => {
        expect(src).toContain('<span class="entry-name-text">');
        const css = readFileSync(new URL('../../css/dashboard.css', import.meta.url), 'utf8');
        expect(css).toMatch(/\.entry-name > \* \{\s*flex: none;/);
        expect(css).toMatch(/\.entry-name > \.entry-name-text \{[^}]*text-overflow: ellipsis;/);
        expect(css).toMatch(/\.dashboard-song-wait__name \{[^}]*text-overflow: ellipsis;/);
    });
});

describe('#4352: two waiting names share the line', () => {
    const src = readSource('dashboard.js');
    const LINE = 30;

    // One unit per letter. A box is as wide as its text, up to its max-width
    // (or the whole line); the separator takes 2 units out of that.
    const node = () => {
        const self = {
            children: [],
            className: '',
            own: '',
            style: {},
            parent: null,
            appendChild(c) { c.parent = this; this.children.push(c); },
            set textContent(v) { this.own = v; this.children = []; },
            get textContent() { return this.own + this.children.map((c) => c.textContent).join(''); },
            getBoundingClientRect() {
                const max = parseFloat(this.style.maxWidth) || LINE;
                return { width: Math.min(this.textContent.length, max) };
            },
            get scrollWidth() { return this.textContent.length; },
            get clientWidth() {
                const sep = this.parent.children[1] ? this.parent.children[1].textContent.length : 0;
                return Math.min(this.textContent.length, this.parent.getBoundingClientRect().width - sep);
            },
        };
        return self;
    };

    const shown = (names) => {
        const { renderSongWaitNames } = evaluate(
            declaration(src, 'sizeSongWaitBoxes') + '\n' + declaration(src, 'renderSongWaitNames'),
            '{ renderSongWaitNames }',
            { document: { createElement: node } },
        );
        const el = node();
        el.getBoundingClientRect = () => ({ width: LINE });
        renderSongWaitNames(el, names);
        return el.children.map((box) => box.children[0].textContent);
    };

    it('cuts two long names to half the line each', () => {
        // 15 each: the first box also holds ", "
        expect(shown(['Bartholomew-Maximilian', 'Annegret-Friederike']))
            .toEqual(['Bartholomew-\u2026', 'Annegret-Fried\u2026']);
    });

    it('keeps a short name whole and gives the long one the rest', () => {
        expect(shown(['Bartholomew-Maximilian-Ferdinand', 'QA-Two']))
            .toEqual(['Bartholomew-Maximilian-Ferdinand'.slice(0, 21) + '\u2026', 'QA-Two']);
        expect(shown(['QA-Two', 'Bartholomew-Maximilian'])).toEqual(['QA-Two', 'Bartholomew-Maximilian']);
    });

    it('stretches the block to the column so the line does not shrink with the text', () => {
        const css = readFileSync(new URL('../../css/dashboard.css', import.meta.url), 'utf8');
        expect(css).toMatch(/\.dashboard-song-wait \{[^}]*align-self: stretch;/);
    });
});
