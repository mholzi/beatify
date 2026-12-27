"""#4131: the drawn song is already the track loaded on the speaker.

Title and content id cannot change then, so the start was never confirmed: the
room waited out the budget and the song was dropped while it was playing. The
restart (playing again, near 0:00) is the proof.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from custom_components.beatify.services.media_player import MediaPlayerService
from tests.unit.test_ma_same_title_different_track_2616 import (
    _instant_timeout,
    _state_with_content_id,
)
from tests.unit.test_media_player import _make_hass

URI = "spotify:track:7iXYRR70wewzVYzWScm99j"
TITLE = "Gonna Fly Now"


def _state(state: str, position: float, stamp: int):
    return _state_with_content_id(
        URI,
        state=state,
        media_title=TITLE,
        media_position=position,
        media_position_updated_at=f"2020-01-01T00:00:{stamp:02d}+00:00",
    )


async def _play(before, after) -> bool:
    hass = _make_hass(before.state, media_title=TITLE)
    svc = MediaPlayerService(hass, "media_player.test", platform="music_assistant")
    hass.states.get = MagicMock(side_effect=[before, after, after])
    with patch(
        "custom_components.beatify.services.media_player.asyncio.wait_for",
        new=_instant_timeout,
    ):
        return await svc._strategy.try_play(URI, TITLE, "Bill Conti")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("state_before", "position_before"),
    [("idle", 0), ("paused", 2), ("paused", 90), ("playing", 90)],
)
async def test_restart_of_the_loaded_track_confirms(state_before, position_before):
    before = _state(state_before, position_before, 0)
    after = _state("playing", 0, 3)

    assert await _play(before, after) is True


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("state_before", "position_before", "position_after"),
    [
        # #2333: the prior track just keeps running.
        ("playing", 1, 4),
        # Resumed where it stood, not restarted.
        ("paused", 90, 90),
    ],
)
async def test_loaded_track_without_a_restart_is_rejected(
    state_before, position_before, position_after
):
    before = _state(state_before, position_before, 0)
    after = _state("playing", position_after, 3)

    assert await _play(before, after) is False
