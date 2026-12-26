"""#4095: a start given up in game A must stay guarded after game B was created.

v5.1.5-rc1 live test (Spotify rate limited): game A gave up on "Words" and
ended, game B was created and ended a second later, and 40 s after that the old
request played with no game running. Creating B had dropped A's post-game watch
(#4047) and nothing else knew about the request.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from custom_components.beatify.game.state import GameState
from custom_components.beatify.services.factories import ha_service_factories
from custom_components.beatify.services.playback import music_assistant as ma
from tests.unit.test_ma_late_start_after_end_4033 import _landing, _stops
from tests.unit.test_ma_stale_start_3278 import (
    CURRENT,
    SKIPPED,
    _Harness,
    _reads,
    _skip_then_play,
    _song,
    _state,
)
from tests.unit.test_postgame_watch_next_game_4047 import _new_game


class _Speaker:
    """One speaker shared by several games: only live listeners hear it."""

    def __init__(self) -> None:
        self.listeners: list = []

    def track(self, _hass, _entities, cb):
        self.listeners.append(cb)

        def _unsub() -> None:
            if cb in self.listeners:
                self.listeners.remove(cb)

        return _unsub

    async def land(self, games: list[_Harness]) -> list[str]:
        """The abandoned song starts now; return who got stopped."""
        for h in games:
            h.hass.services.async_call.reset_mock()
        for cb in list(self.listeners):
            cb(_landing("Bello e impossibile", "Someone", SKIPPED))
        for h in games:
            await h.run_tasks()
        return [entity for h in games for entity in _stops(h)]


async def _end(h: _Harness) -> None:
    await h.strategy.silence_late_starts()
    h.strategy.forget_pending_starts()


async def _play(h: _Harness, uri: str, title: str) -> None:
    h.hass.states.get = MagicMock(
        side_effect=_reads(
            _state("idle", ""),
            _state("playing", title, f"spotify://track/{uri[-8:]}", "t1"),
        )
    )
    assert await h.strategy.play(_song(uri, title)) is True


async def _game_a(game_state: GameState) -> _Harness:
    """Game A abandons SKIPPED and ends."""
    _new_game(game_state)
    a = _Harness()
    await _skip_then_play(a)
    await _end(a)
    return a


@pytest.mark.asyncio
@pytest.mark.parametrize("b_plays", [False, True])
async def test_late_playback_after_the_next_game_ended_is_stopped(b_plays):
    game_state = GameState(service_factories=ha_service_factories(MagicMock()))
    speaker = _Speaker()
    with patch.object(ma, "async_track_state_change_event", speaker.track):
        a = await _game_a(game_state)
        _new_game(game_state)
        b = _Harness()
        if b_plays:
            await _play(b, CURRENT, "The Riddle")
        await _end(b)
        assert await speaker.land([a, b])


@pytest.mark.asyncio
async def test_next_game_may_play_the_abandoned_song_itself():
    """#4047: the song the new game asks for is never stopped or replaced."""
    game_state = GameState(service_factories=ha_service_factories(MagicMock()))
    speaker = _Speaker()
    with patch.object(ma, "async_track_state_change_event", speaker.track):
        a = await _game_a(game_state)
        _new_game(game_state)
        b = _Harness()
        await _play(b, SKIPPED, "Bello e impossibile")
        assert await speaker.land([a, b]) == []
        assert b.calls("music_assistant", "play_media") == []  # no "correction"
        await _end(b)
        assert await speaker.land([a, b]) == []
