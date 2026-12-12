"""#3831: a guest who joins during REVEAL is flagged so the client hides the
"missed it" verdict. Scoring (missed_round) is unchanged."""

from __future__ import annotations

from custom_components.beatify.game.serializers import GameStateSerializer
from custom_components.beatify.game.state import GamePhase
from tests.conftest import make_game_state, make_songs


def _game():
    gs = make_game_state()
    gs.create_game(
        playlists=["test.json"],
        songs=make_songs(3),
        media_player="media_player.test",
        base_url="http://localhost:8123",
    )
    gs.add_player("Alice", None)
    return gs


def _row(gs, name):
    rows = GameStateSerializer.get_reveal_players_state(gs)
    return next(r for r in rows if r["name"] == name)


def test_reveal_joiner_flagged_playing_joiner_not():
    gs = _game()
    gs.phase = GamePhase.PLAYING
    gs.round = 1
    gs.add_player("Midround", None)
    gs.phase = GamePhase.REVEAL
    gs.add_player("Revealer", None)

    assert _row(gs, "Alice")["joined_after_round"] is False
    assert _row(gs, "Midround")["joined_after_round"] is False
    assert _row(gs, "Revealer")["joined_after_round"] is True


def test_flag_expires_next_round():
    gs = _game()
    gs.phase = GamePhase.REVEAL
    gs.round = 1
    gs.add_player("Revealer", None)
    gs.round = 2
    assert _row(gs, "Revealer")["joined_after_round"] is False
