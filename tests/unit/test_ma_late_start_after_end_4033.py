"""#4033: an abandoned start landed after end-game and the watch stayed silent.

v5.1.4-rc7 live test (Spotify rate limited): "Land Of Confusion" was given up
on during the game and started 20 s after end-game, reported by Music Assistant
as "Land Of Confusion (Remastered 2007)". The post-game watch compared title and
artist exactly, so it did nothing.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from custom_components.beatify.services.playback import music_assistant as ma
from tests.unit.test_ma_stale_start_3278 import (
    CURRENT,
    ENTITY,
    SKIPPED,
    _event,
    _Harness,
    _skip_then_play,
    _state,
)

OTHER_ID = "spotify--abc://track/relinked"
SONG = {"title": "Land Of Confusion", "artist": "Genesis", "uri": SKIPPED}


def _stops(h: _Harness) -> list[str]:
    return [c.args[2]["entity_id"] for c in h.calls("media_player", "media_stop")]


def _landing(title: str, artist: str, content_id: str):
    state = _state("playing", title, content_id, "t9")
    state.attributes["media_artist"] = artist
    event = _event(state)
    event.data["entity_id"] = ENTITY
    return event


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("title", "artist", "content_id"),
    [
        ("Bello e impossibile (Remastered 2007)", "Someone", OTHER_ID),
        ("Bello e impossibile", "", "library://track/77"),
    ],
)
async def test_abandoned_start_under_another_name_is_stopped(title, artist, content_id):
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h)
        await h.strategy.silence_late_starts()
        h.strategy.forget_pending_starts()
        watch, _ = h.subs[-1]
        h.hass.services.async_call.reset_mock()
        watch(_landing(title, artist, content_id))
        await h.run_tasks()
    assert _stops(h) == [ENTITY]


@pytest.mark.asyncio
async def test_game_ending_while_a_start_is_in_flight_keeps_watching():
    """Given up only after end-game: it must still be on the watch's list."""
    h = _Harness()

    async def _game_ends_mid_start(*_args, **_kwargs):
        await h.strategy.silence_late_starts()  # nothing abandoned yet
        h.strategy.forget_pending_starts()
        h.strategy.last_failure_reason = "rate_limited"
        return False

    with patch.object(ma, "async_track_state_change_event", h.track):
        with patch.object(h.strategy, "try_play", side_effect=_game_ends_mid_start):
            assert await h.strategy.play(SONG) is False
        assert h.subs, "no post-game watch armed"
        watch, unsub = h.subs[-1]
        unsub.assert_not_called()
        h.hass.services.async_call.reset_mock()
        watch(_landing("Land Of Confusion (Remastered 2007)", "Genesis", OTHER_ID))
        await h.run_tasks()
    assert _stops(h) == [ENTITY]


@pytest.mark.asyncio
async def test_a_second_late_give_up_keeps_the_earlier_songs():
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h)
        await h.strategy.silence_late_starts()
        h.strategy.forget_pending_starts()
        h.strategy._watch_start_after_game(CURRENT, "genesis|land of confusion")
        watch, _ = h.subs[-1]
        h.hass.services.async_call.reset_mock()
        watch(_landing("Bello e impossibile", "Someone", SKIPPED))
        await h.run_tasks()
    assert _stops(h) == [ENTITY]
