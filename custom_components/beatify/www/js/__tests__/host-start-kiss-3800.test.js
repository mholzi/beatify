/**
 * #3800 — KISS screen 5, option A: the host start page has one primary action.
 *
 * Before: nine tap targets around the QR (Finish setup pill, 📲, 📊, ⟲, Edit
 * setup, End game, Join as player, Start game, TV link), two pink buttons, two
 * ways into setup and two ways to end, plus a "Beatify party" heading and the
 * spelled-out join link.
 *
 * After: Stats, Install app, End game and Reset sit in one ⋯ menu in the
 * header; the setup line is the tappable way into setup ("Finish setup" takes
 * its place after an aborted wizard); Join as player is secondary, Start game
 * is the only pink button. Five targets: ⋯, setup line, TV link, Join, Start.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { readSource, locale, block, evaluate, WWW_DIR } from './helpers/js-source.js';
import { setupHostMenu } from '../admin/host-menu.js';

const HTML = readSource('../admin.html');
const ADMIN = readSource('admin.js');
const CSS = readFileSync(join(WWW_DIR, 'css', 'styles.css'), 'utf8');
const MIN = readFileSync(join(WWW_DIR, 'css', 'styles.min.css'), 'utf8');
const LOCALES = ['en', 'de', 'es', 'fr', 'it', 'nl'];

const stripComments = (s) => s.replace(/<!--[\s\S]*?-->/g, '');
const header = stripComments(HTML.slice(HTML.indexOf('<header class="admin-header">'), HTML.indexOf('</header>')));
const homeStart = HTML.indexOf('<section id="home-view"');
const homeView = stripComments(HTML.slice(homeStart, HTML.indexOf('</section>', homeStart)));
const menuList = header.slice(header.indexOf('id="host-menu"'));

/** Opening tags of everything a finger can hit: buttons and links. */
const targets = (src) => [...src.matchAll(/<(button|a)\b[^>]*>/g)].map((m) => m[0]);
const idOf = (tag) => (tag.match(/\bid="([^"]+)"/) || [])[1];

describe('#3800 header: one ⋯ menu', () => {
    it('shows a single tap target next to the wordmark', () => {
        const outsideMenu = header.slice(0, header.indexOf('id="host-menu"'));
        expect(targets(outsideMenu).map(idOf)).toEqual(['host-menu-btn']);
    });

    it('holds Stats, Install app, End game and Reset in the menu, ids unchanged', () => {
        // #3900: plus the in-game Stop, moved here from the control bar.
        expect(targets(menuList).map(idOf)).toEqual(['analytics-link', 'pwa-install-btn', 'admin-stop-song', 'home-end-game', 'reset-btn']);
        for (const tag of targets(menuList)) expect(tag).toContain('role="menuitem"');
    });

    it('no longer has the Finish setup pill in the header', () => {
        expect(header).not.toContain('finish-setup-pill');
    });
});

describe('#3800 home view', () => {
    it('drops the "Beatify party" heading and the spelled-out join link', () => {
        expect(homeView).not.toContain('admin.home.party');
        expect(homeView).not.toContain('home-headline');
        expect(homeView).not.toContain('home-join-url');
        expect(ADMIN).not.toContain('home-join-url');
    });

    it('has one way into setup: the setup line itself', () => {
        const edit = homeView.match(/<button[^>]*id="home-edit-setup"[^>]*>([\s\S]*?)<\/button>/);
        expect(edit).not.toBeNull();
        expect(edit[1]).toContain('id="home-meta"');
        expect(homeView).not.toContain('data-i18n="admin.home.editSetup"');
    });

    it('puts "Finish setup" right before the setup line, and CSS shows only one of them', () => {
        const pill = homeView.indexOf('id="finish-setup-pill"');
        const edit = homeView.indexOf('id="home-edit-setup"');
        expect(pill).toBeGreaterThan(-1);
        const between = homeView.slice(pill, edit);
        expect(between.match(/<button/g)).toHaveLength(1);
        for (const src of [CSS, MIN]) {
            expect(src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\s+/g, ''))
                .toContain('.finish-setup-pill:not(.hidden)+.home-meta-edit{display:none');
        }
    });

    it('has exactly one pink button per mode: Start game (or Start setup when unconfigured)', () => {
        const primary = targets(homeView).filter((t) => /class="[^"]*\bbtn-primary\b/.test(t)).map(idOf);
        expect(primary).toEqual(['home-start-game', 'home-start-setup']);
        const joinTag = targets(homeView).find((t) => idOf(t) === 'home-join-player');
        expect(joinTag).toMatch(/\bbtn-ghost\b/);
    });

    it('no longer carries Edit setup or End game in the CTA bar', () => {
        const ids = targets(homeView).map(idOf);
        expect(ids).toEqual([
            'finish-setup-pill', 'home-edit-setup', 'home-dashboard-url',
            'home-join-player', 'home-start-game', 'home-start-setup',
        ]);
        // ⋯ + setup line (or Finish setup) + TV + Join + Start = five.
        const configured = 1 + ids.filter((id) => !['finish-setup-pill', 'home-start-setup'].includes(id)).length;
        expect(configured).toBe(5);
    });
});

/** Minimal element stub: a class set and attributes. */
function el(classes = []) {
    const set = new Set(classes);
    return {
        classList: {
            add: (c) => set.add(c),
            remove: (c) => set.delete(c),
            toggle: (c, on) => (on ?? !set.has(c)) ? set.add(c) : set.delete(c),
            contains: (c) => set.has(c),
        },
        dataset: {},
        setAttribute() {},
        has: (c) => set.has(c),
    };
}

describe('#3800 renderSession keeps Start game the one pink button', () => {
    const fn = 'function ' + block(ADMIN, 'renderSession(gameData) {');

    it('does not demote Start to a ghost while Join as player is showing', () => {
        const els = {
            'home-qr-loading': el(),
            'home-start-game': el(['btn', 'btn-primary', 'home-cta-start']),
            'home-join-player': el(['btn', 'btn-ghost', 'home-cta-join', 'hidden']),
            'home-end-game': el(['hidden']),
        };
        const document = { getElementById: (id) => els[id] || null };
        const adminState = { isPlaying: false };
        const renderSession = evaluate([fn], 'renderSession', { document, adminState });
        renderSession.call({ renderPlayers() {} }, {
            phase: 'LOBBY', join_url: 'http://ha/beatify/play?game=x', players: [],
        });
        expect(els['home-join-player'].has('hidden')).toBe(false);
        expect(els['home-join-player'].has('btn-primary')).toBe(false);
        expect(els['home-start-game'].has('btn-primary')).toBe(true);
        expect(els['home-start-game'].has('btn-ghost')).toBe(false);
    });
});

/** A tiny event-capable DOM for the menu. */
function menuDom() {
    const docHandlers = {};
    const mk = (id, classes = [], parent = null) => {
        const node = el(classes);
        const handlers = {};
        const attrs = {};
        Object.assign(node, {
            id, parent, children: [], focused: false,
            setAttribute: (k, v) => { attrs[k] = String(v); },
            getAttribute: (k) => attrs[k] ?? null,
            addEventListener: (t, h) => { (handlers[t] ||= []).push(h); },
            focus() { doc.active = node; },
            contains(other) { for (let n = other; n; n = n.parent) if (n === node) return true; return false; },
            closest(sel) {
                for (let n = node; n; n = n.parent) if (sel === '[role="menuitem"]' && n.role === 'menuitem') return n;
                return null;
            },
            querySelectorAll: () => node.children.filter((c) => c.role === 'menuitem'),
        });
        node.fire = (type, extra = {}) => {
            const e = { target: node, key: extra.key, stopPropagation() { e.stopped = true; } };
            for (let n = node; n && !e.stopped; n = n.parent) (n._h?.[type] || []).forEach((h) => h(e));
            if (!e.stopped) (docHandlers[type] || []).forEach((h) => h(e));
        };
        node._h = handlers;
        if (parent) parent.children.push(node);
        return node;
    };
    const doc = {
        active: null,
        addEventListener: (t, h) => { (docHandlers[t] ||= []).push(h); },
        keydown: (key) => (docHandlers.keydown || []).forEach((h) => h({ key })),
    };
    const btn = mk('host-menu-btn');
    const list = mk('host-menu', ['hidden']);
    const item = (id, hidden) => Object.assign(mk(id, hidden ? ['hidden'] : [], list), { role: 'menuitem' });
    const items = {
        stats: item('analytics-link'),
        install: item('pwa-install-btn', true),
        end: item('home-end-game', true),
        reset: item('reset-btn'),
    };
    const outside = mk('home-start-game');
    const byId = { 'host-menu-btn': btn, 'host-menu': list };
    doc.getElementById = (id) => byId[id] || null;
    return { doc, btn, list, items, outside };
}

describe('#3800 ⋯ menu opens and gets out of the way', () => {
    it('opens on the button and focuses the first visible item', () => {
        const { doc, btn, list, items } = menuDom();
        setupHostMenu(doc);
        expect(list.has('hidden')).toBe(true);
        btn.fire('click');
        expect(list.has('hidden')).toBe(false);
        expect(btn.getAttribute('aria-expanded')).toBe('true');
        expect(doc.active).toBe(items.stats);
    });

    it('closes after an item is tapped, so the item does its own job', () => {
        const { doc, btn, list, items } = menuDom();
        setupHostMenu(doc);
        btn.fire('click');
        items.reset.fire('click');
        expect(list.has('hidden')).toBe(true);
        expect(btn.getAttribute('aria-expanded')).toBe('false');
    });

    it('closes on a tap outside and on Escape, focus back on the button', () => {
        const { doc, btn, list, outside } = menuDom();
        setupHostMenu(doc);
        btn.fire('click');
        outside.fire('click');
        expect(list.has('hidden')).toBe(true);
        btn.fire('click');
        doc.keydown('Escape');
        expect(list.has('hidden')).toBe(true);
        expect(doc.active).toBe(btn);
    });

    it('a second tap on the button closes it again', () => {
        const { doc, btn, list } = menuDom();
        setupHostMenu(doc);
        btn.fire('click');
        btn.fire('click');
        expect(list.has('hidden')).toBe(true);
    });

    it('does nothing when the markup is missing', () => {
        expect(setupHostMenu({ getElementById: () => null })).toBeNull();
    });
});

describe('#3800 strings', () => {
    const get = (dict, key) => key.split('.').reduce((n, p) => (n && typeof n === 'object' ? n[p] : undefined), dict);
    const keys = [...(header + homeView).matchAll(/data-i18n(?:-aria-label)?="([^"]+)"/g)].map((m) => m[1]);

    it.each(LOCALES)('%s has every key the header and home view use, admin.moreActions included', (lang) => {
        const dict = locale(lang);
        expect(keys).toContain('admin.moreActions');
        for (const key of keys) expect(typeof get(dict, key), `${lang}: ${key}`).toBe('string');
    });
});
