"""#4220: the end screen compares against the same average as the last reveal."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from custom_components.beatify.game.state import GameState
from custom_components.beatify.services.stats import StatsService


@pytest.mark.asyncio
async def test_end_difference_equals_last_reveal_after_record(tmp_path):
    hass = MagicMock()
    hass.config.path = lambda *parts: str(tmp_path.joinpath(*parts))
    stats = StatsService(hass)
    stats._stats["all_time"].update(
        games_played=4, total_weighted_score=2000.0, total_weight=100
    )
    stats.async_flush = _noop

    state = GameState()
    state.set_stats_service(stats)
    state.game_id = "g1"
    state.round = 10
    for name, score in (("a", 150), ("b", 152)):
        state.players[name] = MagicMock(score=score)
        state.players[name].name = name

    reveal = state.get_game_performance()
    state.set_recorded_comparison(await stats.record_game(state.finalize_game()))
    end = state.get_game_performance()

    assert end["difference"] == reveal["difference"]
    assert end["all_time_avg"] == reveal["all_time_avg"]

    # A new game (rematch) compares against the fresh average again.
    state.game_id = "g2"
    assert state.get_game_performance()["all_time_avg"] == round(stats.all_time_avg, 2)


async def _noop() -> None:
    return None
