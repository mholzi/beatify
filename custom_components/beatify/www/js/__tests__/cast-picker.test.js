import { describe, expect, it, vi } from 'vitest';
import { readSource, locale, declaration, evaluate } from './helpers/js-source.js';

async function openPicker(fetch) {
    const elements = {};
    const document = {
        getElementById(id) {
            return elements[id] ||= {dataset: {}, querySelectorAll: () => []};
        },
    };
    const window = {
        t: key => key,
        BeatifyAuth: {getAccessToken: async () => 'host'},
    };
    const src = readSource('cast.js');
    const init = new Function('document', 'window', 'fetch',
        src.slice(src.indexOf('    var _t ='), src.indexOf('    // Keep the existing links')) +
        '\nreturn initCastPicker;')(document, window, fetch);
    await init();
    return elements['cast-status'].textContent;
}

describe('Beatify Cast discovery', () => {
    it('recognises the HTML shell served by an older running backend', async () => {
        const response = new Response('<title>Home Assistant</title>', {
            headers: {'Content-Type': 'text/html; charset=utf-8'},
        });
        expect(await openPicker(async () => response)).toBe('dashboard.cast_restart');
        expect(response.bodyUsed).toBe(false);
    });

    it.each([[401, 'signin'], [403, 'signin'], [404, 'restart'], [405, 'restart'], [500, 'failed']])(
        'reports HTTP %i separately', async (status, key) => {
            const fetch = vi.fn(async () => new Response(null, {status}));
            expect(await openPicker(fetch)).toBe('dashboard.cast_' + key);
            expect(fetch).toHaveBeenCalledTimes(1);
            expect(fetch.mock.calls[0][0]).toBe('/beatify/api/cast');
        });

    it('distinguishes no displays from a network failure', async () => {
        expect(await openPicker(async () => Response.json({players: []}))).toBe('dashboard.cast_unavailable');
        expect(await openPicker(async () => { throw new TypeError(); })).toBe('dashboard.cast_connection');
    });

    it.each(['en', 'de', 'fr', 'nl', 'es', 'it'])('has guidance in %s', lang => {
        expect(locale(lang).dashboard.cast_restart).toContain('Home Assistant');
        expect(locale(lang).dashboard.cast_connection).toBeTruthy();
    });
});

describe('Native Cast receiver', () => {
    const src = readSource('dashboard.js');
    it('never asks for a gesture on the receiver, even when sound is blocked', () => {
        const getElementById = vi.fn();
        const gates = evaluate(
            ['_showWakeBanner', '_syncSoundGate'].map(name => declaration(src, name)),
            '[_showWakeBanner, _syncSoundGate]',
            {nativeCast: true, document: {getElementById}, _tvClipWaiting: true}
        );
        gates.forEach(fn => fn());
        expect(getElementById).not.toHaveBeenCalled();
    });

    it('honors only the parent Cast receiver and restores the corner only while joining is open', () => {
        const parent = {};
        const origin = 'https://cast.home-assistant.io';
        const classes = new Set(['join-corner-open']);
        const toggle = (name, on) => on ? classes.add(name) : classes.delete(name);
        let hidden = false;
        const document = {
            body: {classList: {toggle}},
            getElementById: () => ({classList: {contains: () => hidden}}),
        };
        const apply = evaluate(declaration(src, 'applyCastSettings'), 'applyCastSettings',
            {window: {parent}, document});
        const data = {type: 'beatify:qr', visible: false};
        apply({source: {}, origin, data});
        apply({source: parent, origin: 'https://example.com', data});
        expect([...classes]).toEqual(['join-corner-open']);
        apply({source: parent, origin, data});
        expect([...classes]).toEqual(['cast-hide-qr']);
        data.visible = true;
        apply({source: parent, origin, data});
        expect([...classes]).toEqual(['join-corner-open']);
        hidden = true;
        apply({source: parent, origin, data});
        expect(classes.size).toBe(0);
    });
});
