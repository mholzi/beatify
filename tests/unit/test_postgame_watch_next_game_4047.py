"""#4047: a finished game's post-game watch must not stop the next game's song.

The watch (#3628) runs for about 5 minutes on the guard of the finished game's
player service. A new game builds a new service, which knew nothing about it.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from custom_components.beatify.game.state import GameState
from custom_components.beatify.services.factories import ha_service_factories
from custom_components.beatify.services.playback import music_assistant as ma
from tests.conftest import make_songs
from tests.unit.test_ma_late_start_after_end_4033 import _landing, _stops
from tests.unit.test_ma_stale_start_3278 import SKIPPED, _Harness, _skip_then_play


def _new_game(game_state: GameState) -> None:
    game_state.create_game(
        playlists=["p.json"],
        songs=make_songs(5),
        media_player="media_player.esszimmer",
        base_url="http://ha.local:8123",
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("how", ["new_game", "rematch"])
async def test_next_game_cancels_the_post_game_watch(how):
    game_state = GameState(service_factories=ha_service_factories(MagicMock()))
    _new_game(game_state)
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h)
        await h.strategy.silence_late_starts()
        h.strategy.forget_pending_starts()
        watch, unsub = h.subs[-1]

        if how == "new_game":
            _new_game(game_state)
        else:
            game_state.rematch_game()

        # The new game draws the abandoned song. Home Assistant only calls a
        # listener that is still subscribed.
        h.hass.services.async_call.reset_mock()
        if not unsub.called:
            watch(_landing("Bello e impossibile", "Someone", SKIPPED))
            await h.run_tasks()
    assert _stops(h) == []


@pytest.mark.asyncio
async def test_old_game_cannot_arm_a_watch_after_the_next_one_started():
    """A start of the old game given up only now must not watch the new one."""
    game_state = GameState(service_factories=ha_service_factories(MagicMock()))
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h)
        h.strategy.forget_pending_starts()
        _new_game(game_state)
        before = len(h.subs)
        h.strategy._watch_start_after_game(SKIPPED, "someone|bello e impossibile")
    assert len(h.subs) == before
