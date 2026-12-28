"""#4194 — a speaker error on the tie-break start must not end the game."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from custom_components.beatify.game.state import GamePhase
from tests.unit.test_finale_1725 import (
    _add_live_player,
    _make_game,
    _reveal_with_scores,
)
from tests.unit.test_intro_failed_start_counter_3293 import _intro_selection


async def _tie_in_reveal(*, songs=5):
    gs = _make_game(["Alice", "Bob"], songs=songs, finale_tiebreaker_enabled=True)
    _add_live_player(gs, "Cara")
    await gs.start_round()
    _reveal_with_scores(gs, {"Alice": 50, "Bob": 50, "Cara": 10})
    return gs


def _spectators(gs):
    return [p.name for p in gs.players.values() if p.playoff_spectator]


def _cleanup(gs):
    gs.cancel_timer()
    gs._round_manager._cancel_intro_timer()


async def test_dead_speaker_pauses_and_the_tiebreak_can_be_retried():
    gs = await _tie_in_reveal()
    service = gs._media_player_service
    try:
        service.is_available.return_value = False

        # True: the caller does not finalize the game.
        assert await gs.maybe_start_finale_playoff() is True
        assert gs.phase == GamePhase.PAUSED
        assert _spectators(gs) == []
        assert gs._finale_playoff_active is False
        assert gs._finale_playoff_rounds == 0

        service.is_available.return_value = True
        assert await gs.resume_game() is True
        assert gs.phase == GamePhase.REVEAL
        assert await gs.maybe_start_finale_playoff() is True
        assert gs.phase == GamePhase.PLAYING
        assert _spectators(gs) == ["Cara"]
    finally:
        _cleanup(gs)


async def test_no_song_left_after_the_failure_is_a_shared_win():
    gs = await _tie_in_reveal(songs=2)
    service = gs._media_player_service
    service.last_failure_reason = "unavailable"
    service.play_song = AsyncMock(return_value=False)
    try:
        assert await gs.maybe_start_finale_playoff() is False
        assert gs.phase == GamePhase.END
        assert _spectators(gs) == []
        assert {p.name for p in gs.compute_winners()[0]} == {"Alice", "Bob"}
    finally:
        _cleanup(gs)


async def test_failed_intro_tiebreak_song_releases_the_spectators():
    gs = await _tie_in_reveal(songs=2)
    service = gs._media_player_service
    service.last_failure_reason = "unavailable"
    gs._on_game_end = AsyncMock()
    try:
        with patch.object(
            gs, "_prepare_intro_round", side_effect=_intro_selection(gs, [True])
        ):
            assert await gs.maybe_start_finale_playoff() is True
        service.play_song = AsyncMock(return_value=False)

        await gs.confirm_intro_splash()

        assert gs.phase == GamePhase.END
        assert _spectators(gs) == []
        gs._on_game_end.assert_awaited_once()
    finally:
        _cleanup(gs)
