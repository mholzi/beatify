/**
 * #3796: the host page says what TV and phones already say while the next song
 * loads or fails, keeps Next off while the start is pending, and shows Stop.
 *
 * The fake DOM reproduces refusals too: a disabled button swallows a click, and
 * the control guard re-enables Next on every state frame (the bug).
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { createSongNotice } from '../admin/song-notice.js';
import { createControlGuard } from '../admin/control-guard.js';

const WWW = resolve(__dirname, '../..');

function makeEl(id, classes) {
    const set = new Set(classes || []);
    const kids = {};
    return {
        id,
        disabled: false,
        textContent: '',
        classList: {
            add: (c) => set.add(c),
            remove: (c) => set.delete(c),
            contains: (c) => set.has(c),
        },
        querySelector: (sel) => kids[sel] || null,
        _kids: kids,
    };
}

function makeDoc() {
    const els = {};
    const add = (id, classes) => (els[id] = makeEl(id, classes));
    add('admin-reveal-section');
    add('admin-reveal-song-hint', ['hidden']);
    add('admin-reveal-song-hint-text');
    add('admin-next-round');
    add('admin-skip-round');
    const stop = add('admin-stop-song');
    stop._kids['.control-icon'] = makeEl('i');
    stop._kids['.control-label'] = makeEl('l');
    stop._kids['.control-icon'].textContent = '⏹️';
    stop._kids['.control-label'].textContent = 'Stop Song';
    return { els, getElementById: (id) => els[id] || null };
}

const STRINGS = {
    'game.songLoading': 'Next song is loading…',
    'game.songStartFailed': "That song didn't start. Trying another one…",
    'game.stopped': 'Stopped',
    'admin.stopSong': 'Stop Song',
};

describe('createSongNotice (#3796)', () => {
    let doc, notice, guard;
    // admin.js: a state frame releases the guard first, then syncs the notice.
    const stateFrame = (data) => { guard.releaseAll(); notice.sync(data); };
    // A tap on a disabled button does nothing, like the browser.
    const tapNext = () => {
        const btn = doc.els['admin-next-round'];
        if (btn.disabled) return false;
        return guard.run('next_round', ['admin-next-round', 'admin-skip-round'], () => true, 4000);
    };

    beforeEach(() => {
        doc = makeDoc();
        notice = createSongNotice({ doc, t: (k) => STRINGS[k] });
        guard = createControlGuard({ doc, setTimeout: () => 0, clearTimeout: () => {} });
    });

    it('shows the loading text and disables Next', () => {
        notice.showStart('loading');
        expect(doc.els['admin-reveal-song-hint'].classList.contains('hidden')).toBe(false);
        expect(doc.els['admin-reveal-song-hint-text'].textContent).toBe('Next song is loading…');
        expect(doc.els['admin-next-round'].disabled).toBe(true);
        expect(doc.els['admin-skip-round'].disabled).toBe(true);
    });

    it('shows the failed text', () => {
        notice.showStart('failed');
        expect(doc.els['admin-reveal-song-hint-text'].textContent)
            .toBe("That song didn't start. Trying another one…");
    });

    it('keeps Next disabled across a state frame that stays on REVEAL', () => {
        tapNext();
        notice.showStart('loading');
        stateFrame({ phase: 'REVEAL' });
        expect(doc.els['admin-next-round'].disabled).toBe(true);
        expect(tapNext()).toBe(false);
    });

    it('without the notice the guard re-enables Next on an unchanged reveal (the bug)', () => {
        tapNext();
        guard.releaseAll();
        expect(doc.els['admin-next-round'].disabled).toBe(false);
    });

    it('the next non-REVEAL state hides the notice and re-enables Next', () => {
        notice.showStart('loading');
        stateFrame({ phase: 'PLAYING' });
        expect(doc.els['admin-reveal-song-hint'].classList.contains('hidden')).toBe(true);
        expect(doc.els['admin-next-round'].disabled).toBe(false);
    });

    it('ignores a notice while the reveal is not on screen', () => {
        doc.els['admin-reveal-section'].classList.add('hidden');
        notice.showStart('loading');
        expect(doc.els['admin-reveal-song-hint'].classList.contains('hidden')).toBe(true);
        expect(doc.els['admin-next-round'].disabled).toBe(false);
    });

    it('song_stopped marks Stop as done and keeps it so across a state frame', () => {
        notice.showStopped();
        const stop = doc.els['admin-stop-song'];
        expect(stop.disabled).toBe(true);
        expect(stop._kids['.control-label'].textContent).toBe('Stopped');
        guard.releaseAll();
        notice.sync({ phase: 'PLAYING', song_stopped: true });
        expect(stop.disabled).toBe(true);
    });

    it('a new round restores Stop', () => {
        notice.showStopped();
        notice.sync({ phase: 'PLAYING', song_stopped: false });
        const stop = doc.els['admin-stop-song'];
        expect(stop.disabled).toBe(false);
        expect(stop._kids['.control-label'].textContent).toBe('Stop Song');
        expect(stop._kids['.control-icon'].textContent).toBe('⏹️');
    });
});

describe('admin WS routing (#3796)', () => {
    it('routes the three frames to the host callbacks', async () => {
        vi.resetModules();
        globalThis.window = { location: { protocol: 'https:', host: 'x' } };
        const api = await import('../admin/api.js?ts=' + Math.random());
        const onSongStartNotice = vi.fn();
        const onSongStopped = vi.fn();
        api.initAdminApi({ onSongStartNotice, onSongStopped });
        api.handleAdminWsMessage({ type: 'song_starting' });
        api.handleAdminWsMessage({ type: 'song_start_failed' });
        api.handleAdminWsMessage({ type: 'song_stopped' });
        expect(onSongStartNotice.mock.calls).toEqual([['loading'], ['failed']]);
        expect(onSongStopped).toHaveBeenCalledTimes(1);
    });
});

describe('wiring (#3796)', () => {
    it('admin.html carries the banner inside the reveal section, reusing existing strings', () => {
        const html = readFileSync(resolve(WWW, 'admin.html'), 'utf8');
        const reveal = html.indexOf('id="admin-reveal-section"');
        const hint = html.indexOf('id="admin-reveal-song-hint"');
        expect(hint).toBeGreaterThan(reveal);
        expect(hint).toBeLessThan(html.indexOf('id="admin-end-section"'));
    });

    it('admin.js syncs the notice right after releasing the control guard', () => {
        const src = readFileSync(resolve(WWW, 'js/admin.js'), 'utf8');
        expect(src).toMatch(/releaseAllAdminControls\(\);[\s\S]{0,300}_songNotice\.sync\(data\)/);
        expect(src).toContain('onSongStartNotice: (mode) => _songNotice.showStart(mode)');
    });

    it('every string it uses exists in all locales (no new keys)', () => {
        for (const lang of ['en', 'de', 'es', 'fr', 'it', 'nl']) {
            const j = JSON.parse(readFileSync(resolve(WWW, `i18n/${lang}.json`), 'utf8'));
            for (const k of ['songLoading', 'songStartFailed', 'stopped']) {
                expect(typeof j.game[k]).toBe('string');
            }
            expect(typeof j.admin.stopSong).toBe('string');
        }
    });
});

describe('pending start survives the timed control release (#3811)', () => {
    afterEach(() => vi.useRealTimers());

    it('keeps Next and Skip disabled past the guard timeout, End Game stays', () => {
        vi.useFakeTimers();
        const doc = makeDoc();
        doc.els['admin-end-game'] = makeEl('admin-end-game');
        const notice = createSongNotice({ doc, t: (k) => k });
        const guard = createControlGuard({
            doc, isHeld: (id) => notice.isHeld(id),
        });
        const click = (id) => { const b = doc.els[id]; if (b.disabled) return false; b.clicked = true; return true; };

        expect(guard.run('next_round', ['admin-next-round', 'admin-skip-round'], () => true, 4000)).toBe(true);
        notice.showStart('loading');
        vi.advanceTimersByTime(5000);

        expect(doc.els['admin-next-round'].disabled).toBe(true);
        expect(doc.els['admin-skip-round'].disabled).toBe(true);
        expect(click('admin-next-round')).toBe(false);
        expect(click('admin-skip-round')).toBe(false);
        expect(click('admin-end-game')).toBe(true);

        notice.sync({ phase: 'PLAYING' });
        expect(doc.els['admin-next-round'].disabled).toBe(false);
    });
});
