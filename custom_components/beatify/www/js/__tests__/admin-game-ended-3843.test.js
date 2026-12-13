/**
 * Regression test for #3843: a game ended from elsewhere (REST end-game,
 * force-reset, another client) only broadcasts `{type:'game_ended'}`. The
 * admin page ignored it and kept the old lobby plus an enabled Start button.
 */
import { describe, it, expect, vi } from 'vitest';

describe('#3843 admin handles game_ended', () => {
    it('routes game_ended to deps.onGameEnded', async () => {
        vi.resetModules();
        globalThis.window = { location: { protocol: 'https:', host: 'ha.local' } };
        const api = await import('../admin/api.js?ts=' + Math.random());
        const onGameEnded = vi.fn();
        const handleAdminStateUpdate = vi.fn();
        api.initAdminApi({ onGameEnded, handleAdminStateUpdate });

        api.handleAdminWsMessage({ type: 'game_ended' });

        expect(onGameEnded).toHaveBeenCalledTimes(1);
        expect(handleAdminStateUpdate).not.toHaveBeenCalled();
    });
});
