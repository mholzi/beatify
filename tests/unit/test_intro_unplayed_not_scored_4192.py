"""#4192 — an intro round whose song never started must not be scored."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.beatify.game.state import GamePhase
from custom_components.beatify.server.ws_handlers.admin import (
    admin_confirm_intro_splash,
)
from tests.unit.test_intro_failed_start_counter_3293 import (
    _cleanup,
    _game,
    _intro_selection,
    _service,
)


def _guess(gs, year=1990):
    player = gs.get_player("Alice")
    player.current_guess = year
    player.submitted = True
    player.submission_time = gs.current_time()
    return player


async def test_round_end_while_replacement_loads_scores_nothing():
    svc = _service()
    gs = _game(svc)
    seen: dict = {}

    async def play(song):
        # 1: the failing deferred intro song. 2: its replacement, during which
        # everybody guesses and the host taps Next and "drop round".
        play.calls += 1
        if play.calls == 1:
            return False
        player = _guess(gs)
        await gs.trigger_early_reveal_if_complete()
        await gs.end_round()
        seen["voided"] = await gs.void_round()
        seen["skip"] = await gs.skip_song()
        seen["phase"] = gs.phase
        seen["score"] = player.score
        return True

    play.calls = 0
    svc.play_song = AsyncMock(side_effect=play)
    handler = MagicMock()
    handler.broadcast = AsyncMock()
    handler.broadcast_state = AsyncMock()

    try:
        with patch.object(
            gs,
            "_prepare_intro_round",
            side_effect=_intro_selection(gs, [True, False]),
        ):
            assert await gs.start_round() is True
            await admin_confirm_intro_splash(handler, MagicMock(), {}, gs)

        assert seen["phase"] == GamePhase.PLAYING
        assert seen["score"] == 0
        assert seen["voided"] is False
        assert seen["skip"] is not None
        gs._on_round_end.assert_not_awaited()
        # The replacement round runs normally, and the phones are told to
        # reset the guess the server just cleared.
        assert gs.round == 1
        assert gs.get_player("Alice").submitted is False
        handler.broadcast.assert_awaited_once_with({"type": "song_skipped", "round": 1})
        _guess(gs)
        await gs.end_round()
        assert gs.phase == GamePhase.REVEAL
        assert gs.round_voided is False
    finally:
        _cleanup(gs)


async def test_next_on_unconfirmed_splash_drops_the_round():
    gs = _game(_service())
    try:
        with patch.object(
            gs, "_prepare_intro_round", side_effect=_intro_selection(gs, [True])
        ):
            assert await gs.start_round() is True
        player = _guess(gs, gs.current_song["year"])

        # All guesses in does not end a round whose song is not playing yet.
        await gs.trigger_early_reveal_if_complete()
        assert gs.phase == GamePhase.PLAYING

        await gs.end_round()

        assert gs.phase == GamePhase.REVEAL
        assert gs.round_voided is True
        assert gs.intro_splash_pending is False
        assert player.score == 0
        assert player.rounds_played == 0
    finally:
        _cleanup(gs)


async def test_next_while_intro_song_starts_drops_and_silences_it():
    svc = _service()
    gs = _game(svc)

    async def play(song):
        _guess(gs, song["year"])
        await gs.end_round()
        svc.stop.reset_mock()
        return True

    svc.play_song = AsyncMock(side_effect=play)
    try:
        with patch.object(
            gs, "_prepare_intro_round", side_effect=_intro_selection(gs, [True])
        ):
            assert await gs.start_round() is True
            await gs.confirm_intro_splash()

        assert gs.phase == GamePhase.REVEAL
        assert gs.round_voided is True
        assert gs.get_player("Alice").score == 0
        svc.stop.assert_awaited()
        assert gs._round_manager._timer_task is None
    finally:
        _cleanup(gs)
