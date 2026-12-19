/**
 * #3947 — the three host controls the phone had and the admin page did not.
 *
 * Design option A: every control at its moment, built from the phone's own
 * renderers.
 *
 *  A1 Reveal (Title & Artist): close-call cards with the tally and "Host
 *     decides · Accept · Reject", plus the countdown ring. No section when
 *     there is nothing to decide. A host who also plays does not vote on their
 *     own close call but still decides it.
 *  A2 Round running: the party-lights line, collapsible, only when lights are
 *     configured; a step sends the phone's `set_party_lights`.
 *  A3 Game end: the phone's playlist picker between podium and the one pink
 *     button, which names the playlist; "Start New Game" is a quiet link.
 *
 * The renderers are driven through a small element stub; the page layout is
 * held by markup assertions on admin.html.
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const HERE = dirname(fileURLToPath(import.meta.url));
const WWW = join(HERE, '..', '..');
const ADMIN_HTML = readFileSync(join(WWW, 'admin.html'), 'utf8');
const ADMIN_JS = readFileSync(join(WWW, 'js', 'admin.js'), 'utf8');
const LOCALES = ['en', 'de', 'es', 'fr', 'it', 'nl'];
const locale = (code) => JSON.parse(readFileSync(join(WWW, 'i18n', `${code}.json`), 'utf8'));
const lookup = (obj, key) =>
    key.split('.').reduce((n, p) => (n && typeof n === 'object' ? n[p] : undefined), obj);

// i18n: English, with {placeholders} filled, and the key itself on a miss —
// the real BeatifyI18n contract (#1402-B8).
const EN = locale('en');
function t(key, params) {
    let v = lookup(EN, key);
    if (typeof v !== 'string') return key;
    for (const [k, val] of Object.entries(params || {})) v = v.replace(`{${k}}`, val);
    return v;
}

// ---- the smallest DOM these renderers need --------------------------------
function makeEl(id) {
    const classes = new Set();
    const listeners = {};
    const attrs = {};
    return {
        id,
        innerHTML: '',
        textContent: '',
        hidden: false,
        disabled: false,
        dataset: {},
        children: [],
        style: { setProperty() {} },
        classList: {
            add: (c) => classes.add(c),
            remove: (c) => classes.delete(c),
            contains: (c) => classes.has(c),
            toggle: (c, force) => {
                const want = force === undefined ? !classes.has(c) : !!force;
                if (want) classes.add(c); else classes.delete(c);
                return want;
            },
        },
        setAttribute: (k, v) => { attrs[k] = String(v); },
        getAttribute: (k) => (k in attrs ? attrs[k] : null),
        removeAttribute: (k) => { delete attrs[k]; },
        addEventListener: (type, fn) => { listeners[type] = fn; },
        fire: (type, ev) => listeners[type] && listeners[type](ev),
        querySelectorAll: () => [],
    };
}

let els;
function setDom(ids) {
    els = {};
    ids.forEach((id) => { els[id] = makeEl(id); });
}
global.document = { getElementById: (id) => (els && els[id]) || null };
global.window = { BeatifyI18n: { t }, BeatifyUtils: { t } };

const {
    renderAdminCloseCalls, setupAdminCloseCalls, renderAdminPartyLights, setupAdminPartyLights,
} = await import('../admin/sections/host-controls.js');

// ---------------------------------------------------------------------------
// A1
// ---------------------------------------------------------------------------

const TA_IDS = ['admin-ta-voting', 'admin-ta-voting-cards', 'admin-ta-voting-title', 'admin-ta-voting-countdown'];

function revealFrame(ta, extra = {}) {
    return { phase: 'REVEAL', title_artist_mode: true, title_artist_challenge: ta, ...extra };
}

function makeTa(overrides = {}) {
    return {
        correct_title: 'Take On Me',
        correct_artist: 'a-ha',
        near_misses: [
            { id: 'Jonas:title', player: 'Jonas', field: 'title', guess: 'Take on Mee', votes_yes: 3, votes_no: 1 },
            { id: 'Lea:artist', player: 'Lea', field: 'artist', guess: 'Aha', votes_yes: 1, votes_no: 2 },
        ],
        voting_open: true,
        vote_seconds_remaining: 18,
        ...overrides,
    };
}

describe('#3947 A1 — close calls on the admin reveal', () => {
    beforeEach(() => {
        vi.useFakeTimers();
        setDom(TA_IDS);
        els['admin-ta-voting'].classList.add('hidden');
    });
    afterEach(() => {
        renderAdminCloseCalls(null);  // stop the ring
        vi.useRealTimers();
    });

    it('draws every close call with its tally and the host row', () => {
        expect(renderAdminCloseCalls(revealFrame(makeTa()))).toBe(true);
        const html = els['admin-ta-voting-cards'].innerHTML;
        expect(els['admin-ta-voting'].classList.contains('hidden')).toBe(false);
        expect(html).toContain('Jonas');
        expect(html).toContain('Take on Mee');
        expect(html).toContain('👍 3');
        expect(html).toContain('👎 1');
        // Host decides · Accept · Reject on each card.
        expect(html.match(/ta-override-actions/g)).toHaveLength(2);
        expect(html).toContain(t('titleArtist.hostOverride'));
        expect(html).toContain('data-nearmiss-id="Jonas:title" data-accept="1"');
        expect(html).toContain(t('titleArtist.accept'));
        expect(html).toContain(t('titleArtist.reject'));
    });

    it('offers no 👍/👎: the admin socket has no vote of its own', () => {
        renderAdminCloseCalls(revealFrame(makeTa()));
        expect(els['admin-ta-voting-cards'].innerHTML).not.toContain('ta-vote-btn');
    });

    it('runs the countdown ring from the server remaining', () => {
        renderAdminCloseCalls(revealFrame(makeTa()));
        expect(els['admin-ta-voting-countdown'].textContent).toBe('18');
        vi.advanceTimersByTime(3000);
        expect(els['admin-ta-voting-countdown'].textContent).toBe('15');
        expect(els['admin-ta-voting-title'].textContent).toBe(t('titleArtist.voteHeader'));
    });

    it('a host who also plays: own card says others decide, the host row stays', () => {
        renderAdminCloseCalls(revealFrame(makeTa()), { myName: 'Jonas' });
        const html = els['admin-ta-voting-cards'].innerHTML;
        const cards = html.split(/<div class="ta-vote-card(?=[ "])/);
        const own = cards.find((c) => c.includes('data-nearmiss-id="Jonas:title"'));
        const other = cards.find((c) => c.includes('data-nearmiss-id="Lea:artist"'));
        expect(own).toContain('ta-vote-card--mine');
        expect(own).toContain(t('titleArtist.yourCloseCall'));
        expect(own).toContain('ta-override-actions');
        expect(other).not.toContain('ta-vote-card--mine');
        expect(other).not.toContain(t('titleArtist.yourCloseCall'));
    });

    it.each([
        ['no Title & Artist challenge', revealFrame(null)],
        ['no close calls', revealFrame(makeTa({ near_misses: [] }))],
        ['a race round', revealFrame(makeTa({ race: { title_winner: 'Mia' } }))],
        ['Title & Artist off', revealFrame(makeTa(), { title_artist_mode: false })],
        ['another phase', revealFrame(makeTa(), { phase: 'PLAYING' })],
        ['no frame', null],
    ])('is absent with %s', (_label, frame) => {
        renderAdminCloseCalls(revealFrame(makeTa()));
        expect(renderAdminCloseCalls(frame)).toBe(false);
        expect(els['admin-ta-voting'].classList.contains('hidden')).toBe(true);
        expect(els['admin-ta-voting-cards'].innerHTML).toBe('');
    });

    it('shows how each close call was decided once voting closed', () => {
        const ta = makeTa({
            voting_open: false,
            near_misses: [],
            near_miss_outcomes: [
                { player: 'Jonas', field: 'title', guess: 'Take on Mee', accepted: true, points: 5, votes_yes: 3, votes_no: 1 },
            ],
        });
        expect(renderAdminCloseCalls(revealFrame(ta))).toBe(true);
        expect(els['admin-ta-voting-title'].textContent).toBe(t('titleArtist.closeCallsDecided'));
        expect(els['admin-ta-voting-cards'].innerHTML).toContain('✓ +5');
        expect(els['admin-ta-voting-cards'].innerHTML).not.toContain('ta-override-actions');
    });

    it('Accept sends the phone\'s title_artist_override over the admin socket', () => {
        const sent = [];
        setupAdminCloseCalls((msg) => sent.push(msg));
        const card = { querySelectorAll: () => [] };
        const btn = makeEl('accept');
        btn.setAttribute('data-nearmiss-id', 'Lea:artist');
        btn.setAttribute('data-accept', '0');
        btn.closest = (sel) => (sel === '.ta-vote-card' ? card : null);
        els['admin-ta-voting-cards'].fire('click', {
            target: { closest: (sel) => (sel === '.ta-override-btn' ? btn : null) },
        });
        expect(sent).toEqual([{ type: 'title_artist_override', nearmiss_id: 'Lea:artist', accept: false }]);
        expect(btn.classList.contains('is-chosen')).toBe(true);
    });
});

// ---------------------------------------------------------------------------
// A2
// ---------------------------------------------------------------------------

const LIGHT_IDS = ['admin-party-lights', 'admin-party-lights-line', 'admin-party-lights-text',
    'admin-party-lights-panel', 'admin-party-lights-seg', 'admin-party-lights-sub'];

const LIGHTS = {
    configured: true, active: true, intensity: 'party',
    entity_ids: ['light.a', 'light.b', 'light.c', 'light.d', 'light.e', 'light.f'],
};

describe('#3947 A2 — party lights while a round runs', () => {
    beforeEach(() => {
        setDom(LIGHT_IDS);
        els['admin-party-lights'].classList.add('hidden');
    });

    it('is absent when lights were never configured — no setup hint', () => {
        expect(renderAdminPartyLights({ party_lights: null })).toBe(false);
        expect(renderAdminPartyLights({ party_lights: { configured: false } })).toBe(false);
        expect(els['admin-party-lights'].classList.contains('hidden')).toBe(true);
    });

    it('says what the lights do, collapsed by default', () => {
        expect(renderAdminPartyLights({ party_lights: LIGHTS })).toBe(true);
        expect(els['admin-party-lights'].classList.contains('hidden')).toBe(false);
        expect(els['admin-party-lights-text'].innerHTML).toBe('6 lights flash on every reveal');
        expect(els['admin-party-lights-line'].getAttribute('aria-expanded')).toBe('false');
        expect(els['admin-party-lights-panel'].hidden).toBe(true);
    });

    it('names the rooms while they fit, and says when the lights are off', () => {
        renderAdminPartyLights({ party_lights: { ...LIGHTS, entity_ids: ['light.flur'] } });
        expect(els['admin-party-lights-text'].innerHTML).toContain('<b>Flur</b>');
        renderAdminPartyLights({ party_lights: { ...LIGHTS, active: false } });
        expect(els['admin-party-lights-text'].innerHTML).toBe(t('admin.lightsLineOff'));
    });

    it('marks the current step in the Off / Subtle / Full show switch', () => {
        renderAdminPartyLights({ party_lights: { ...LIGHTS, intensity: 'subtle' } });
        const seg = els['admin-party-lights-seg'].innerHTML;
        expect(seg).toContain(t('admin.lightsOff'));
        expect(seg).toContain(t('admin.lightsFull'));
        expect(seg).toMatch(/is-on" data-light-step="subtle"/);
        expect(els['admin-party-lights-sub'].textContent).toBe(t('admin.lightsSubtleSub'));
    });

    it('the line opens and closes the switch', () => {
        setupAdminPartyLights(() => {});
        renderAdminPartyLights({ party_lights: LIGHTS });
        els['admin-party-lights-line'].fire('click', {});
        expect(els['admin-party-lights-line'].getAttribute('aria-expanded')).toBe('true');
        expect(els['admin-party-lights-panel'].hidden).toBe(false);
        // A new frame keeps it open.
        renderAdminPartyLights({ party_lights: LIGHTS });
        expect(els['admin-party-lights-panel'].hidden).toBe(false);
        els['admin-party-lights-line'].fire('click', {});
        expect(els['admin-party-lights-panel'].hidden).toBe(true);
    });

    it('a step sends the phone\'s set_party_lights and moves at once', () => {
        const sent = [];
        setupAdminPartyLights((msg) => sent.push(msg));
        renderAdminPartyLights({ party_lights: LIGHTS });
        const pick = (step) => els['admin-party-lights-seg'].fire('click', {
            target: { closest: () => ({ getAttribute: () => step }) },
        });

        pick('off');
        expect(sent[0]).toEqual({ type: 'admin', action: 'set_party_lights', enabled: false });
        expect(els['admin-party-lights-text'].innerHTML).toBe(t('admin.lightsLineOff'));

        // Back on: the entity list goes with it, or "off" is a one-way door.
        pick('subtle');
        expect(sent[1]).toEqual({
            type: 'admin', action: 'set_party_lights', enabled: true,
            entity_ids: LIGHTS.entity_ids, intensity: 'subtle',
        });
        expect(els['admin-party-lights-seg'].innerHTML).toMatch(/is-on" data-light-step="subtle"/);
    });
});

// ---------------------------------------------------------------------------
// A3
// ---------------------------------------------------------------------------

describe('#3947 A3 — the picker names the admin page\'s own button', () => {
    it('labels admin-rematch "Go with <playlist>" and hands it back', async () => {
        const picker = await import('../player-next-playlist.js');
        setDom(['admin-rematch', 'next-playlist-grid']);
        // The grid is drawn with createElement; this test is about the button.
        els['next-playlist-grid'] = null;
        picker.setGoButtonId('admin-rematch');
        picker.setPickerState({
            suggested: [
                { paths: ['80s.json'], name: '80s Party', reason: 'current', extra: 0, song_count: 80 },
                { paths: ['90s.json'], name: '90s Hits', reason: 'recent', extra: 0, song_count: 120 },
            ],
            all: [],
            current: ['80s.json'],
        });
        picker.refreshPicker();
        expect(els['admin-rematch'].textContent).toBe('Go with 80s Party');
        // The just-played playlist is the historic rematch: no playlists field.
        expect(picker.selectedPlaylists()).toBeNull();

        picker.pickerState().selected = ['90s.json'];
        picker.refreshPicker();
        expect(els['admin-rematch'].textContent).toBe('Go with 90s Hits');
        expect(picker.selectedPlaylists()).toEqual(['90s.json']);

        picker.markGoButtonBusy();
        els['admin-rematch'].textContent = '⏳';
        picker.releaseGoButtonOnError();
        expect(els['admin-rematch'].textContent).toBe('Go with 90s Hits');
        expect(els['admin-rematch'].disabled).toBe(false);
        picker.setGoButtonId(null);
    });
});

describe('#3947 admin.html — each control at its moment', () => {
    const section = (id) => {
        const start = ADMIN_HTML.indexOf(`id="${id}"`);
        const next = ADMIN_HTML.indexOf('<!-- END phase view', start);
        return ADMIN_HTML.slice(start, next > start ? next : undefined);
    };

    it('A1: the close calls sit in the reveal, right under the song', () => {
        const reveal = section('admin-reveal-section');
        const at = reveal.indexOf('id="admin-ta-voting"');
        expect(at).toBeGreaterThan(reveal.indexOf('reveal-song-hero'));
        expect(at).toBeLessThan(reveal.indexOf('id="admin-reveal-guesses"'));
        expect(reveal).toContain('id="admin-ta-voting-countdown"');
    });

    it('A2: the lights line sits above the round header, as a button', () => {
        const playing = ADMIN_HTML.slice(ADMIN_HTML.indexOf('id="admin-playing-section"'));
        expect(playing.indexOf('id="admin-party-lights"'))
            .toBeLessThan(playing.indexOf('class="game-header-compact"'));
        expect(ADMIN_HTML).toMatch(/<button[^>]*id="admin-party-lights-line"[^>]*aria-expanded="false"/);
    });

    it('A3: podium, picker, the one pink button, the hint, a quiet link, then the leaderboard', () => {
        const end = ADMIN_HTML.slice(ADMIN_HTML.indexOf('id="admin-end-section"'), ADMIN_HTML.indexOf('</main>'));
        const order = [
            'id="admin-podium"',
            'data-i18n="leaderboard.nextTitle"',
            'id="next-playlist-grid"',
            'id="admin-rematch"',
            'data-i18n="leaderboard.nextEveryoneStays"',
            'data-i18n="admin.rematchHint"',
            'id="admin-new-game"',
            'id="admin-end-leaderboard"',
        ].map((needle) => end.indexOf(needle));
        order.forEach((pos) => expect(pos).toBeGreaterThan(-1));
        expect([...order].sort((a, b) => a - b)).toEqual(order);
        // One pink button per screen.
        expect(end.match(/btn-primary/g)).toHaveLength(1);
        // "Start New Game" is the quiet link the phone uses, not a second button.
        expect(end).toMatch(/id="admin-new-game" class="next-playlist-admin-link"/);
    });

    it('the rematch confirmation dialog is gone: the button starts what it names', () => {
        expect(ADMIN_HTML).not.toContain('id="rematch-modal"');
        expect(ADMIN_JS).not.toContain('showRematchModal');
        expect(ADMIN_JS).toMatch(/setGoButtonId\('admin-rematch'\)/);
    });

    it('A3: the button carries the picked playlist to the server', () => {
        const fn = ADMIN_JS.match(/async function startNextGame\(\)[\s\S]*?\n}\n/);
        expect(fn).not.toBeNull();
        expect(fn[0]).toContain('selectedPlaylists()');
        expect(fn[0]).toContain("action: 'rematch_game'");
        expect(fn[0]).toContain('markGoButtonBusy()');
    });
});

describe('#3947 copy exists in every locale', () => {
    // Every string the three controls show; no new ones were added.
    const KEYS = [
        'titleArtist.voteHeader', 'titleArtist.closeCallsDecided', 'titleArtist.hostOverride',
        'titleArtist.accept', 'titleArtist.reject', 'titleArtist.yourCloseCall',
        'titleArtist.artistLabel', 'titleArtist.titleLabel', 'titleArtist.voteCountdown',
        'titleArtist.voteClosed',
        'admin.lightsOff', 'admin.lightsSubtle', 'admin.lightsFull',
        'admin.lightsOffSub', 'admin.lightsSubtleSub', 'admin.lightsFullSub',
        'admin.lightsLineOff', 'admin.lightsLineOnRooms', 'admin.lightsLineOnCount',
        'leaderboard.nextTitle', 'leaderboard.nextGo', 'leaderboard.nextJustPlayed',
        'leaderboard.nextSongCount', 'leaderboard.nextMorePlaylists', 'leaderboard.nextSearchAll',
        'leaderboard.nextSearchSub', 'leaderboard.nextSearchPlaceholder', 'leaderboard.nextNoResults',
        'leaderboard.nextEveryoneStays', 'admin.rematchHint', 'admin.rematch',
        'admin.startNewGame', 'admin.startRematchFailed',
    ];

    it.each(LOCALES)('%s carries every key', (code) => {
        const data = locale(code);
        for (const k of KEYS) {
            expect(lookup(data, k), `${k} missing in ${code}`).toBeTruthy();
        }
    });
});
