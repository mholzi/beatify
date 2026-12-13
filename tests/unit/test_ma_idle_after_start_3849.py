"""#3849: a start Music Assistant accepted but the speaker never sounds.

v5.1.3-rc5 live test: play_media was accepted, the speaker stayed ``idle`` with
the round's content loaded, and the round ran in silence. A confirmed start is
now checked once, a few seconds later, off the hot path; an idle speaker with
the round's track loaded gets the round's play request once more.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from custom_components.beatify.services.playback import music_assistant as ma
from tests.unit.test_ma_stale_start_3278 import (
    CURRENT,
    _Harness,
    _reads,
    _skip_then_play,
    _state,
)

TITLE = "The Riddle"


async def _started(h: _Harness) -> None:
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h, second_title=TITLE)


async def _run_check(h: _Harness) -> None:
    with patch.object(ma, "MA_PLAYING_CHECK_DELAY", 0):
        await h.run_tasks()


def _plays(h: _Harness) -> int:
    return len(h.calls("music_assistant", "play_media"))


@pytest.mark.asyncio
async def test_idle_speaker_with_the_round_loaded_gets_play_once_more():
    h = _Harness()
    await _started(h)
    before = _plays(h)
    h.hass.states.get = MagicMock(side_effect=lambda _e: _state("idle", TITLE))
    await _run_check(h)
    assert _plays(h) == before + 1


@pytest.mark.asyncio
async def test_playing_speaker_is_left_alone():
    h = _Harness()
    await _started(h)
    before = _plays(h)
    h.hass.states.get = MagicMock(side_effect=lambda _e: _state("playing", TITLE))
    await _run_check(h)
    assert _plays(h) == before


@pytest.mark.asyncio
async def test_idle_speaker_with_other_content_is_left_alone():
    h = _Harness()
    await _started(h)
    before = _plays(h)
    h.hass.states.get = MagicMock(side_effect=lambda _e: _state("idle", "Zzz Qqq"))
    await _run_check(h)
    assert _plays(h) == before


@pytest.mark.asyncio
async def test_no_recovery_when_the_room_is_meant_to_be_silent():
    h = _Harness()
    await _started(h)
    before = _plays(h)
    h.context.audio_wanted = False
    h.hass.states.get = MagicMock(side_effect=lambda _e: _state("idle", TITLE))
    await _run_check(h)
    assert _plays(h) == before


@pytest.mark.asyncio
async def test_no_recovery_after_the_game_is_over():
    h = _Harness()
    await _started(h)
    before = _plays(h)
    h.strategy.forget_pending_starts()
    h.hass.states.get = MagicMock(side_effect=lambda _e: _state("idle", TITLE))
    await _run_check(h)
    assert _plays(h) == before


@pytest.mark.asyncio
async def test_check_does_not_block_the_start():
    """The round start only schedules the check; it never awaits it."""
    h = _Harness()
    h.hass.states.get = MagicMock(
        side_effect=_reads(
            _state("idle", ""),
            _state("playing", TITLE, f"spotify://track/{CURRENT[-8:]}", "t1"),
        )
    )
    with patch.object(ma, "async_track_state_change_event", h.track):
        from tests.unit.test_ma_stale_start_3278 import _song

        assert await h.strategy.play(_song(CURRENT, TITLE)) is True
    assert len(h.tasks) == 1  # scheduled, not awaited
    h.tasks[0].close()
