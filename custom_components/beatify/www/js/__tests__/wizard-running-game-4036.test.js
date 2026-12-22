/**
 * #4036: a wizard left mid-way reopened on the next admin load, on top of a
 * running game, hiding Next and End.
 */
import { describe, it, expect } from 'vitest';
import { block, declaration, evaluate, readSource } from './helpers/js-source.js';

const SRC = readSource('wizard.js');

async function boot(activeGame) {
    const calls = [];
    const names = ['shouldTrigger'];
    if (SRC.includes('function isPartyUnderWay')) names.push('isPartyUnderWay');
    const localStorage = { getItem: (k) => (k === 'beatify_wizard_state' ? 'step4' : null) };
    const init = evaluate(
        [
            ...names.map((n) => declaration(SRC, n, 'wizard.js')),
            block(SRC, 'export async function init(', 'wizard.js').replace(/^export\s+/, ''),
        ],
        'init',
        {
            _safeGet: (ls, k) => ls.getItem(k),
            LS_WIZARD_STATE: 'beatify_wizard_state',
            LS_SELECTED_PLAYER: 'beatify_last_player',
            _backGuard: true,
            window: { localStorage },
            document: { getElementById: () => null },
            show: () => calls.push('show'),
            _updatePill: () => calls.push('pill'),
        },
    );
    await init({ activeGame });
    return calls;
}

describe('#4036 wizard vs. running game', () => {
    it.each(['PLAYING', 'REVEAL', 'PAUSED'])('stays closed during %s', async (phase) => {
        expect(await boot({ phase, players: [] })).toEqual(['pill']);
    });

    it('stays closed over a lobby with guests', async () => {
        expect(await boot({ phase: 'LOBBY', players: [{ name: 'Anna' }] })).toEqual(['pill']);
    });

    it.each([
        ['no game', null],
        ['an empty lobby', { phase: 'LOBBY', players: [] }],
        ['a finished game', { phase: 'END', players: [{ name: 'Anna' }] }],
    ])('still resumes with %s', async (_label, game) => {
        expect(await boot(game)).toEqual(['show']);
    });

    it('admin boot hands the running game to the wizard', () => {
        const admin = readSource('admin.js');
        expect(admin).toContain('seedActiveGame = seedStatus.active_game;');
        expect(admin).toContain('BeatifyWizard.init({ activeGame: seedActiveGame })');
    });
});
