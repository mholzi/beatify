"""#3747: a round nobody played must not carry a praise/comparison payload."""

from __future__ import annotations

from unittest.mock import MagicMock

from custom_components.beatify.game.serializers import GameStateSerializer
from custom_components.beatify.game.state import GamePhase
from tests.conftest import make_game_state, make_songs

PERF = {
    "current_avg": 20.9,
    "all_time_avg": 0.0,
    "difference": 20.9,
    "is_above_average": True,
    "is_new_record": False,
    "is_first_game": False,
    "message": {"type": "strong", "message": "Excellent! 20.9 pts above average"},
}


def _reveal_game():
    gs = make_game_state()
    gs.create_game(
        playlists=["test.json"],
        songs=make_songs(3),
        media_player="media_player.test",
        base_url="http://localhost:8123",
    )
    gs.phase = GamePhase.REVEAL
    gs.current_song = {"title": "Hey Jude", "artist": "The Beatles", "year": 1968}
    gs.get_game_performance = MagicMock(return_value=PERF)
    return gs


def test_idle_reveal_has_no_game_performance():
    gs = _reveal_game()
    gs.round_had_engagement = MagicMock(return_value=False)
    state = GameStateSerializer.serialize(gs)
    assert state["idle_halt"] is True
    assert "game_performance" not in state


def test_engaged_reveal_keeps_game_performance():
    gs = _reveal_game()
    gs.round_had_engagement = MagicMock(return_value=True)
    state = GameStateSerializer.serialize(gs)
    assert state["game_performance"] == PERF
