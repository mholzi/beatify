/**
 * #4210 — the admin page replaced the settings of a lobby opened through the API.
 *
 * The page now says which of its requests are its own: the create it sends, the
 * pushes that only mirror the saved setup, and the finished wizard. The home
 * card shows an API lobby's own settings.
 */
import { describe, it, expect, vi } from 'vitest';
import { readSource, block, evaluate } from './helpers/js-source.js';
import { buildHomeMeta, roundDurationLabel, activeSampleDuration } from '../admin/util.js';
import { speakerLabelFor } from '../admin/setup-sync.js';

const ADMIN = readSource('admin.js');

async function persist(opts) {
    const fetch = vi.fn(async () => ({}));
    const fn = evaluate(
        [block(ADMIN, 'async function persistSetupToServer(', 'admin.js')],
        'persistSetupToServer',
        {
            localSetupWriteAt: 0,
            localStorage: { getItem: () => '{}' },
            STORAGE_LAST_PLAYER: 'p', STORAGE_GAME_SETTINGS: 's',
            BeatifyAuth: { fetch },
            window: { BeatifyAuth: { fetch } },
            adminState: { selectedPlaylists: [], playlistData: [] },
            buildLobbyPlaylistsPayload: () => null,
            buildGameOptionsPayload: () => ({}),
        },
    );
    await fn(opts);
    const push = fetch.mock.calls.find(([url]) => url.endsWith('update-lobby'));
    return JSON.parse(push[1].body);
}

describe('#4210 what the admin page sends', () => {
    it('marks the saved-setup mirror as setup_sync', async () => {
        const body = await persist();
        expect(body.setup_sync).toBe(true);
        expect(body.setup_edited).toBeUndefined();
    });

    it('marks the finished wizard as setup_edited', async () => {
        const body = await persist({ edited: true });
        expect(body.setup_edited).toBe(true);
        expect(body.setup_sync).toBeUndefined();
        expect(readSource('wizard.js')).toContain('BeatifyPersistSetup({ edited: true })');
    });

    it('marks its create and its push before start', () => {
        expect(block(ADMIN, 'async function startGame(', 'admin.js')).toContain('from_admin_page: true');
        expect(block(ADMIN, 'async function startGameplayInner(', 'admin.js')).toContain('setup_sync: true');
    });
});

function homeLine(currentGame) {
    const meta = { textContent: '' };
    const home = evaluate(
        [`const home = { ${block(ADMIN, 'refresh() {\n            try {', 'admin.js')} };`],
        'home',
        {
            localStorage: {
                getItem: (k) => (k === 's' ? JSON.stringify({
                    selectedPlaylists: [{ path: 'a.json' }, { path: 'b.json' }, { path: 'c.json' }],
                    difficulty: 'normal', language: 'en',
                }) : 'media_player.saved'),
            },
            STORAGE_GAME_SETTINGS: 's', STORAGE_LAST_PLAYER: 'p',
            adminState: { currentGame, selectedDuration: 15, mediaPlayers: [], playlistData: [] },
            tr: (_k, fallback, params) => fallback.replace(/\{(\w+)\}/g, (_m, n) => (params || {})[n]),
            buildHomeMeta, roundDurationLabel, activeSampleDuration, speakerLabelFor,
            document: { getElementById: () => meta },
        },
    );
    home.refresh();
    return meta.textContent;
}

describe('#4210 the home card of an API lobby', () => {
    it('shows the settings the lobby will play', () => {
        const line = homeLine({
            phase: 'LOBBY', round_duration: 30, difficulty: 'hard', language: 'de',
            own_setup: { playlists: ['italian-hits.json'], media_player: 'media_player.kitchen', provider: 'spotify', reveal_auto_advance: 0 },
        });
        expect(line).toContain('Kitchen');
        expect(line).toContain('italian hits');
        expect(line).toContain('30s');
        expect(line).not.toContain('15s');
    });

    it('still shows the saved setup for a lobby of the admin page', () => {
        const line = homeLine({ phase: 'LOBBY', round_duration: 15 });
        expect(line).toContain('Saved');
        expect(line).toContain('15s');
    });
});
