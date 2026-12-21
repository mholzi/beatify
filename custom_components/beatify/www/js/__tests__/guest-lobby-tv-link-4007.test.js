/**
 * #4007: the guest lobby hint matched nothing on screen ("QR code or URL
 * above") and "Cast to TV" was offered to guests. The link is host-only now.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { declaration, evaluate, readSource, locale, WWW_DIR } from './helpers/js-source.js';
import { el, doc } from './helpers/mini-dom.js';

const SRC = readSource('player-lobby.js');
const HTML = readFileSync(`${WWW_DIR}/player.html`, 'utf8');

function lobby(players) {
    const link = el('player-dashboard-url');
    link.classList.add('hidden');
    const elements = {
        'admin-controls': el('admin-controls'),
        'lobby-status': el('lobby-status'),
        'player-dashboard-url': link,
    };
    const run = evaluate(declaration(SRC, 'updateAdminControls', 'player-lobby.js'), 'updateAdminControls', {
        document: doc(elements),
        state: { playerName: 'me' },
    });
    run(players);
    return link;
}

describe('#4007 guest lobby', () => {
    it('hides the TV link from a guest', () => {
        const link = lobby([{ name: 'me', is_admin: false }, { name: 'host', is_admin: true }]);
        expect(link.classList.contains('hidden')).toBe(true);
    });

    it('shows the TV link to the host', () => {
        const link = lobby([{ name: 'me', is_admin: true }]);
        expect(link.classList.contains('hidden')).toBe(false);
    });

    it('starts hidden in the markup', () => {
        expect(HTML).toMatch(/id="player-dashboard-url" class="dashboard-link hidden"/);
    });

    it('hint no longer promises a URL, in every locale', () => {
        for (const l of ['en', 'de', 'es', 'fr', 'it', 'nl']) {
            const hint = locale(l).lobby.scanQrHint;
            expect(hint).toBeTruthy();
            expect(hint).not.toMatch(/URL|indirizzo/i);
        }
    });
});
