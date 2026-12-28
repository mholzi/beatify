"""#4159 — after a speaker switch mid-start only the new speaker plays.

The start used to wait for the old speaker's ``play_song`` (up to half a
minute) before it moved on, and the stop it then sent ran unawaited, so a
failure surfaced as a Home Assistant ERROR.
"""

from __future__ import annotations

import asyncio
import logging
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.beatify.services.media_player import MediaPlayerService
from tests.unit.test_speaker_switch_mid_start_4151 import (
    NEW,
    OLD,
    _game,
    _switch_speaker,
)


@pytest.mark.asyncio
async def test_the_start_does_not_wait_for_the_old_speaker():
    gs, built = _game()
    cancelled = asyncio.Event()

    async def hang(_song):
        _switch_speaker(gs)
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            cancelled.set()
            raise
        return True

    built[0].play_song = AsyncMock(side_effect=hang)

    async with asyncio.timeout(5):
        assert await gs.start_round()

    old, new = built
    assert cancelled.is_set()
    old.abandon_start.assert_awaited_once_with(NEW)
    new.play_song.assert_awaited_once()
    gs.cancel_timer()


@pytest.mark.asyncio
async def test_switching_back_drops_the_watch_on_that_speaker():
    gs, built = _game()
    old = built[0]
    gs._retired_speakers[OLD] = old

    assert await gs.start_round()

    old.end_late_start_watch.assert_called_once()
    gs.cancel_timer()


def _hass(call):
    hass = MagicMock()
    hass.services.async_call = AsyncMock(side_effect=call)
    hass.states.get.return_value = None
    return hass


@pytest.mark.asyncio
@pytest.mark.parametrize("platform", ["music_assistant", "sonos"])
async def test_a_failed_stop_is_awaited_and_only_warned(platform, caplog):
    calls = []

    async def call(domain, service, data, **kwargs):
        calls.append((service, data["entity_id"], kwargs.get("blocking")))
        raise RuntimeError("no reply within 10s")

    service = MediaPlayerService(_hass(call), OLD, platform=platform)

    await service.abandon_start(NEW)

    assert calls == [("media_stop", OLD, True)]
    assert "no reply within 10s" in caplog.text
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]


@pytest.mark.asyncio
async def test_a_request_music_assistant_still_holds_is_watched():
    calls = []

    async def call(domain, service, data, **kwargs):
        calls.append((service, data["entity_id"]))

    service = MediaPlayerService(_hass(call), OLD, platform="music_assistant")
    strategy = service._strategy
    strategy._last_play_request = {"media_id": "spotify://track/abc"}
    strategy._guard.current_song_key = "artist|title"
    strategy._guard._hooks.track_state = MagicMock(return_value=MagicMock())
    strategy.forget_pending_starts()  # what the release does first

    await service.abandon_start(NEW)

    assert calls == [("media_stop", OLD), ("clear_playlist", OLD)]
    assert strategy._guard.endgame_watching
    assert strategy._guard._hooks.track_state.call_args.args[0] == [OLD]
    service.end_late_start_watch()
    assert not strategy._guard.endgame_watching
