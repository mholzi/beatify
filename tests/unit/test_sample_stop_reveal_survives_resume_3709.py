"""#3709: a sample-stopped round's reveal must not be skipped while the resume lands.

`_resume_sample_playback` fires a non-blocking media_play; the next 2s poll read
the still-idle speaker as "song finished" and pulled the next round (#3152
sample rounds, #3199 intro rounds). Same family as #2690 / #3520.
"""

from __future__ import annotations

import time
from unittest.mock import patch

from tests.unit.test_stop_song_keeps_the_reveal_2690 import (
    _game_in_reveal,
    _TickingSleep,
)


async def _resumed_game(**kwargs):
    state = _game_in_reveal(**kwargs)
    state._round_manager.sample_stopped = True
    state._media_player_service.play = _async_noop()
    await state._resume_sample_playback()
    return state


def _async_noop():
    from unittest.mock import AsyncMock

    return AsyncMock()


async def test_idle_right_after_resume_is_not_a_song_end():
    state = await _resumed_game()
    state._media_player_service.play.assert_awaited_once()
    assert state._song_finished() is False


async def test_confirmed_playing_clears_flag_and_real_end_counts():
    state = await _resumed_game()
    state._media_player_service.get_playback_state.return_value = "playing"
    assert state._song_finished() is False
    state._media_player_service.get_playback_state.return_value = "idle"
    assert state._song_finished() is True  # song truly ran out afterwards


async def test_dead_speaker_falls_through_after_grace():
    state = await _resumed_game()
    assert state._song_finished() is False
    state._sample_resume_until = time.monotonic() - 1  # grace over
    assert state._song_finished() is True


async def test_no_sample_stop_means_no_exemption():
    state = _game_in_reveal()
    await state._resume_sample_playback()
    assert state._song_finished() is True


async def test_reveal_survives_first_poll_after_sample_stop():
    state = await _resumed_game(reveal_auto_advance=0)
    sleep = _TickingSleep()
    with patch("asyncio.sleep", new=sleep):
        await state._reveal_auto_advance(0)
    # grace is wall-clock, ticks are instant: the reveal must outlast tick 1
    assert sleep.ticks > 1
    state.start_round.assert_awaited_once()


async def test_dead_speaker_still_reaches_configured_dwell():
    state = await _resumed_game(reveal_auto_advance=20)
    sleep = _TickingSleep()
    with patch("asyncio.sleep", new=sleep):
        await state._reveal_auto_advance(20)
    assert sleep.reveal_seconds <= 20
    state.start_round.assert_awaited_once()
