"""#4027: the screens keep the round number while a song is being replaced."""

from __future__ import annotations

from unittest.mock import AsyncMock

from custom_components.beatify.game.state import GamePhase
from tests.conftest import make_game_state
from tests.unit.test_skip_song_3261 import _start_game


async def test_round_does_not_drop_while_the_replacement_fails_to_start():
    gs = await _start_game(make_game_state(), ["Ann", "Ben"])
    await gs.end_round()
    assert await gs.start_round() is True
    assert gs.round == 2

    seen: list[int] = []

    async def play_song(song):
        # A broadcast while the start is in flight sees this.
        state = gs.get_state()
        assert state["phase"] == GamePhase.PLAYING.value
        seen.append(state["round"])
        return len(seen) > 1  # first candidate times out

    gs._media_player_service.play_song = AsyncMock(side_effect=play_song)
    gs._media_player_service.last_failure_reason = "error"

    assert await gs.skip_song() is None

    assert seen == [2, 2]
    assert gs.round == 2
    assert gs.get_state()["round"] == 2
    assert gs.visible_round == 2
