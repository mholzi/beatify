"""#3638 / #3641: playback leaks at the end of a game.

#3638: the #3628 late-start silence watch only armed from ``end_game()``. A game
that reached the podium on its own had no watch, and an abandoned start landing
there was re-issued by the #3278 guard, so the speakers played it for ~2 s.

#3641: after end-game the restored (pre-game) track read ``playing`` for ~2 s
because the first pause only went out after seek/shuffle/repeat.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.beatify.game.state import GamePhase, GameState
from custom_components.beatify.services.media_player import MediaPlayerService
from custom_components.beatify.services.playback import late_start_guard
from custom_components.beatify.services.playback import music_assistant as ma
from custom_components.beatify.services.playback import queue_restore
from custom_components.beatify.services.playback.queue_restore import MaQueueRestorer
from tests.unit.test_ma_stale_start_3278 import (
    CURRENT,
    ENTITY,
    SKIPPED,
    _event,
    _Harness,
    _skip_then_play,
    _state,
)


def _calls(h, domain, service):
    return h.calls(domain, service)


@pytest.mark.asyncio
async def test_guard_never_reissues_once_the_game_is_over_3638():
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h)
        guard, _ = h.subs[-1]
        h.strategy.forget_pending_starts()  # what END does
        # Even an abandoned start still on the books must not be re-issued.
        h.strategy._guard.abandoned_starts[SKIPPED] = (
            late_start_guard.time.monotonic(),
            "x|y",
        )
        h.hass.services.async_call.reset_mock()
        guard(_event(_state("playing", "Bello e impossibile", SKIPPED, "t9")))
        await h.run_tasks()
    assert _calls(h, "music_assistant", "play_media") == []


@pytest.mark.asyncio
async def test_a_start_confirmed_after_the_game_ended_arms_no_guard_3638():
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h)
        h.strategy.forget_pending_starts()
        before = len(h.subs)
        h.strategy._guard.abandoned_starts[SKIPPED] = (
            late_start_guard.time.monotonic(),
            "x|y",
        )
        h.strategy._last_play_request = {"media_id": CURRENT}
        h.strategy._arm_stale_guard(CURRENT, "a|b")
    assert len(h.subs) == before


@pytest.mark.asyncio
async def test_natural_end_arms_the_silence_watch_3638():
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h)
        svc = MediaPlayerService(MagicMock(), ENTITY, platform="music_assistant")
        svc._strategy = h.strategy
        gs = GameState()
        gs._media_player_service = svc
        gs.phase = GamePhase.REVEAL
        gs.announce_winner = AsyncMock()
        await gs.advance_to_end()
        watch, _ = h.subs[-1]
        h.hass.services.async_call.reset_mock()
        watch(_event(_state("playing", "Bello e impossibile", SKIPPED, "t9")))
        await h.run_tasks()
    stops = [c.args[2]["entity_id"] for c in _calls(h, "media_player", "media_stop")]
    assert stops == [ENTITY]
    assert _calls(h, "music_assistant", "play_media") == []


@pytest.mark.asyncio
async def test_end_without_abandoned_starts_adds_nothing_3638():
    """Off path: a clean game arms nothing and issues no extra calls."""
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        svc = MediaPlayerService(MagicMock(), ENTITY, platform="music_assistant")
        svc._strategy = h.strategy
        assert await svc.silence_after_game() is False
    assert h.subs == []
    assert h.hass.services.async_call.await_count == 0


@pytest.mark.asyncio
async def test_new_play_clears_the_game_over_flag_3638():
    h = _Harness()
    h.strategy.forget_pending_starts()
    with patch.object(ma, "MA_PLAYBACK_TIMEOUT", 0.05):
        await h.strategy.play({"title": "X", "artist": "Y", "uri": CURRENT})
    assert not h.strategy._guard.game_over


@pytest.mark.asyncio
async def test_restored_track_is_paused_before_it_is_seeked_3641(monkeypatch):
    monkeypatch.setattr(queue_restore, "MA_QUEUE_RESTORE_WAIT", 0.2)
    monkeypatch.setattr(queue_restore, "MA_QUEUE_RESTORE_POLL", 0.01)
    monkeypatch.setattr(queue_restore, "MA_PAUSE_POLL", 0.01)
    monkeypatch.setattr(queue_restore, "MA_PAUSE_SETTLE_HOLD", 0.05)
    monkeypatch.setattr(queue_restore, "MA_PAUSE_CONFIRM_WAIT", 0.05)
    hass = MagicMock()
    order: list[str] = []
    state = MagicMock()
    state.state = "playing"
    hass.states.get = MagicMock(return_value=state)

    async def _call(domain, service, data=None, **kwargs):
        order.append(service)
        if service == "media_pause":
            state.state = "idle"

    hass.services.async_call = AsyncMock(side_effect=_call)
    queue = {
        "uri": "spotify:track:host",
        "name": "Host",
        "elapsed_time": 42,
        "shuffle": False,
        "repeat_mode": "off",
    }
    assert await MaQueueRestorer(hass).restore_on(ENTITY, queue) is True
    assert order.index("media_pause") < order.index("media_seek")
    assert order.index("media_pause") < order.index("shuffle_set")
