/**
 * #3900 (KISS 6A): one host control bar instead of two.
 *
 * admin.html carried six controls (Pause, Stop, Down, Up, Next, End) and the
 * host's phone five (Stop, Down, Up, Next, End) with Pause in the drawer. A
 * host who switches between the two pages learnt two layouts, and on both the
 * red End sat right next to Next.
 *
 * Now both bars carry the same four keys in the same order: Pause, Down, Up,
 * Next. Stop and End moved to each page's "more": the drawer on the phone,
 * the header ⋯ menu on admin.html. They keep their ids, so the handlers that
 * already own them still apply.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { doc, el } from './helpers/mini-dom.js';
import { syncHostMenuGameItems } from '../admin/host-menu.js';

// host-guests.js pulls in player-utils.js, which reaches for browser globals at
// module scope — stub them before the import (same as host-pause-2645.test.js).
global.window = global.window || {
    BeatifyUtils: { t: (key) => key },
    matchMedia: () => ({ matches: true, addEventListener: () => {} }),
    location: { search: '', href: 'http://localhost/beatify/player' },
};
global.document = global.document || {
    getElementById: () => null,
    querySelector: () => null,
    createElement: () => ({ classList: { add() {}, remove() {}, toggle() {} } }),
};
const { insertDrawerRow } = await import('../player-game/host-guests.js');

const __dirname = dirname(fileURLToPath(import.meta.url));
const WWW = join(__dirname, '..', '..');
const PLAYER_HTML = readFileSync(join(WWW, 'player.html'), 'utf8');
const ADMIN_HTML = readFileSync(join(WWW, 'admin.html'), 'utf8');

/** The markup of the element with this id, up to its matching close tag. */
function block(html, id, tag = 'div') {
    const start = html.indexOf(`id="${id}"`);
    expect(start, `#${id} missing`).toBeGreaterThan(-1);
    const open = html.lastIndexOf(`<${tag}`, start);
    let depth = 0;
    const re = new RegExp(`<${tag}\\b|</${tag}>`, 'g');
    re.lastIndex = open;
    let m;
    while ((m = re.exec(html))) {
        depth += m[0].startsWith('</') ? -1 : 1;
        if (depth === 0) return html.slice(open, m.index + m[0].length);
    }
    throw new Error(`unclosed #${id}`);
}

/** The i18n keys of the bar's buttons, in order. */
function barKeys(html) {
    const bar = block(html, 'admin-control-bar');
    return [...bar.matchAll(/class="control-label" data-i18n="([^"]+)"/g)].map((m) => m[1]);
}

describe('#3900 one control bar for both host surfaces', () => {
    it('gives admin.html and the phone the same keys in the same order', () => {
        expect(barKeys(ADMIN_HTML)).toEqual(['admin.pauseGame', 'admin.volDown', 'admin.volUp', 'admin.next']);
        expect(barKeys(PLAYER_HTML)).toEqual(barKeys(ADMIN_HTML));
    });

    it('keeps Stop and End out of both bars', () => {
        const adminBar = block(ADMIN_HTML, 'admin-control-bar');
        const playerBar = block(PLAYER_HTML, 'admin-control-bar');
        expect(adminBar).not.toContain('id="admin-stop-song"');
        expect(adminBar).not.toContain('id="admin-end-game-playing"');
        expect(playerBar).not.toContain('id="stop-song-btn"');
        expect(playerBar).not.toContain('id="end-game-btn"');
        expect(playerBar).not.toContain('control-btn--danger');
    });

    it('puts Stop first and End last in the phone drawer', () => {
        const body = block(PLAYER_HTML, 'host-drawer-body');
        const stop = body.indexOf('id="stop-song-btn"');
        const end = body.indexOf('id="end-game-btn"');
        expect(stop).toBeGreaterThan(-1);
        expect(end).toBeGreaterThan(stop);
    });

    it('keeps the hooks the phone state handlers write into', () => {
        for (const id of ['stop-song-btn', 'end-game-btn']) {
            const btn = block(PLAYER_HTML, id, 'button');
            expect(btn).toContain('control-icon');
            expect(btn).toContain('control-label');
        }
    });

    it('puts Stop into the admin ⋯ menu, next to End game', () => {
        const menu = block(ADMIN_HTML, 'host-menu');
        expect(menu).toContain('id="admin-stop-song"');
        expect(menu).toContain('id="home-end-game"');
        const stop = block(ADMIN_HTML, 'admin-stop-song', 'button');
        expect(stop).toContain('control-icon');
        expect(stop).toContain('control-label');
    });
});

describe('#3900 the admin ⋯ menu follows the phase', () => {
    function page() {
        const stop = el('admin-stop-song');
        const end = el('home-end-game');
        stop.classList.add('hidden');
        end.classList.add('hidden');
        return doc({ 'admin-stop-song': stop, 'home-end-game': end });
    }
    const shown = (d, id) => !d.elements[id].classList.contains('hidden');

    it.each(['PLAYING', 'REVEAL'])('offers Stop and End game in %s', (phase) => {
        const d = page();
        syncHostMenuGameItems(phase, d);
        expect(shown(d, 'admin-stop-song')).toBe(true);
        expect(shown(d, 'home-end-game')).toBe(true);
    });

    it('offers End game but not Stop while paused', () => {
        const d = page();
        syncHostMenuGameItems('PAUSED', d);
        expect(shown(d, 'admin-stop-song')).toBe(false);
        expect(shown(d, 'home-end-game')).toBe(true);
    });

    it.each(['LOBBY', 'END', undefined])('hides both in %s', (phase) => {
        const d = page();
        syncHostMenuGameItems('PLAYING', d);
        syncHostMenuGameItems(phase, d);
        expect(shown(d, 'admin-stop-song')).toBe(false);
        expect(shown(d, 'home-end-game')).toBe(false);
    });
});

describe('#3900 rendered drawer rows go above End', () => {
    it('inserts before End when End is in the body', () => {
        const body = el('host-drawer-body');
        const end = el('end-game-btn');
        end.parentNode = body;
        const inserted = [];
        body.insertBefore = (row, ref) => { inserted.push([row, ref]); return row; };
        global.document = doc({ 'host-drawer-body': body, 'end-game-btn': end });

        const row = el('host-drawer-sudden-death');
        insertDrawerRow(body, row);

        expect(inserted).toEqual([[row, end]]);
        expect(body.appended).toEqual([]);
    });

    it('appends when there is no End in the body', () => {
        const body = el('host-drawer-body');
        global.document = doc({ 'host-drawer-body': body });
        const row = el('host-drawer-guests');
        insertDrawerRow(body, row);
        expect(body.appended).toEqual([row]);
    });
});
