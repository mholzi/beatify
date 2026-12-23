"""#4058: an abandoned start that lands on an error-paused game must be stopped.

v5.1.4-rc11 live test: two starts were abandoned under Spotify rate limiting,
the game paused with ``media_player_error``, and four seconds later the
abandoned track started playing and went on until the game was ended.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from custom_components.beatify.game.state import GamePhase
from custom_components.beatify.services.media_player import MediaPlayerService
from custom_components.beatify.services.playback import music_assistant as ma
from tests.conftest import make_game_state, make_songs
from tests.unit.test_ma_late_start_after_end_4033 import _landing, _stops
from tests.unit.test_ma_stale_start_3278 import (
    ENTITY,
    SKIPPED,
    _Harness,
    _skip_then_play,
)


def _game(h: _Harness):
    """A running game whose player service uses the harness' MA strategy."""
    service = MediaPlayerService(h.hass, ENTITY, platform="music_assistant")
    service._strategy = h.strategy
    game_state = make_game_state()
    game_state.create_game(
        playlists=["p.json"],
        songs=make_songs(5),
        media_player=ENTITY,
        base_url="http://ha.local:8123",
    )
    game_state._media_player_service = service
    game_state._set_phase(GamePhase.REVEAL, restore=True)
    return game_state


@pytest.mark.asyncio
async def test_abandoned_start_landing_on_the_paused_game_is_stopped():
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h)
        game_state = _game(h)
        assert await game_state.pause_game("media_player_error") is True
        watch, unsub = h.subs[-1]
        h.hass.services.async_call.reset_mock()
        watch(_landing("Bello e impossibile", "Someone", SKIPPED))
        await h.run_tasks()
    unsub.assert_not_called()
    assert _stops(h) == [ENTITY]


@pytest.mark.asyncio
async def test_resume_drops_the_watch_and_keeps_the_abandoned_list():
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h)
        game_state = _game(h)
        await game_state.pause_game("media_player_error")
        _, unsub = h.subs[-1]
        assert await game_state.resume_game() is True
    unsub.assert_called_once()
    assert not h.strategy._guard.endgame_watching
    # The next start and an end of the game still know about the old request.
    assert SKIPPED in h.strategy._guard.live_starts()
    assert not h.strategy._guard.game_over


@pytest.mark.asyncio
async def test_other_pause_reasons_arm_nothing():
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h)
        game_state = _game(h)
        before = len(h.subs)
        h.hass.services.async_call.reset_mock()
        await game_state.pause_game("admin_disconnected")
    assert len(h.subs) == before
    assert _stops(h) == []


@pytest.mark.asyncio
async def test_error_pause_with_nothing_abandoned_arms_nothing():
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        game_state = _game(h)
        await game_state.pause_game("media_player_error")
    assert h.subs == []
    assert h.hass.services.async_call.await_count == 0


@pytest.mark.asyncio
async def test_failing_silence_does_not_block_the_pause():
    h = _Harness()
    h.strategy.silence_late_starts = MagicMock(side_effect=RuntimeError("boom"))
    game_state = _game(h)
    assert await game_state.pause_game("media_player_error") is True
    assert game_state.phase == GamePhase.PAUSED
