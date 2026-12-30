"""#3278: a start Beatify gave up on must not replace the current round's song.

Music Assistant can finish a play request long after Beatify's budget ran out
and the round moved on (Spotify rate limiter, v4.8.6-rc2 live test). The #3101
cancel does not reach a request MA is still resolving, so the abandoned track
landed on the speaker one second after the next round was confirmed and stayed
there through the reveal — the room heard one song and was scored on another.
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.beatify.services.media_player import MediaPlayerService
from custom_components.beatify.services.playback import (
    late_start_guard,
    music_assistant as ma,
)
from custom_components.beatify.services.playback.late_start_guard import GuardState
from custom_components.beatify.services.playback.context import PlayerContext
from custom_components.beatify.services.playback.music_assistant import (
    MusicAssistantStrategy,
)
from tests.conftest import hold_task

ENTITY = "media_player.esszimmer"
SKIPPED = "spotify:track:eSZiUGjU"  # "Bello e impossibile"
CURRENT = "spotify:track:q2h9Au8V"  # "The Riddle"


def _state(state, title, content_id="", stamp="t0", artist="Someone"):
    mock = MagicMock()
    mock.state = state
    mock.attributes = {
        "media_title": title,
        "media_artist": artist,
        "media_content_id": content_id,
        "media_position_updated_at": stamp,
    }
    return mock


def _event(new_state):
    ev = MagicMock()
    ev.data = {"new_state": new_state}
    return ev


class _Harness:
    """A Music Assistant strategy over a mock hass whose state we steer."""

    def __init__(self) -> None:
        self.hass = MagicMock()
        self.hass.services.async_call = AsyncMock()
        self.tasks: list = []
        self.hass.async_create_task = MagicMock(side_effect=self._schedule)
        self.current = _state("idle", "")
        self.hass.states.get = MagicMock(side_effect=lambda _e: self.current)
        self.context = PlayerContext(
            self.hass, ENTITY, platform="music_assistant", provider="spotify"
        )
        self.strategy = MusicAssistantStrategy(self.context)
        self.subs: list = []

    def _schedule(self, coro) -> None:
        self.tasks.append(coro)
        hold_task(coro)

    def track(self, _hass, _entities, cb):
        unsub = MagicMock()
        self.subs.append((cb, unsub))
        return unsub

    async def run_tasks(self) -> None:
        # #3849: the scheduled idle check sleeps before it looks; no real wait.
        with patch.object(ma, "MA_PLAYING_CHECK_DELAY", 0):
            while self.tasks:
                await self.tasks.pop(0)

    def calls(self, domain, service):
        return [
            c
            for c in self.hass.services.async_call.await_args_list
            if c.args[:2] == (domain, service)
        ]


def _reads(first, then):
    """states.get: ``first`` for the pre-call snapshot, ``then`` afterwards."""
    seen = []

    def get(_e):
        seen.append(1)
        return first if len(seen) == 1 else then

    return get


def _song(uri, title, artist="Someone"):
    return {"title": title, "artist": artist, "uri": uri, "_resolved_uri": uri}


async def _skip_then_play(h: _Harness, *, second_title="The Riddle") -> None:
    """Round N+1: the first song times out (abandoned), the next one starts."""
    with patch.object(ma, "MA_PLAYBACK_TIMEOUT", 0.05):
        assert await h.strategy.play(_song(SKIPPED, "Bello e impossibile")) is False
        # The next song confirms on the first read after the request.
        h.hass.states.get = MagicMock(
            side_effect=_reads(
                _state("idle", ""),
                _state(
                    "playing", second_title, f"spotify://track/{CURRENT[-8:]}", "t1"
                ),
            )
        )
        assert await h.strategy.play(_song(CURRENT, second_title)) is True


@pytest.mark.asyncio
async def test_late_abandoned_start_is_replaced_by_the_current_song():
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h)
        guard, _ = h.subs[-1]
        plays_before = len(h.calls("music_assistant", "play_media"))

        # 1 s later MA finishes the abandoned request and swaps the speaker.
        guard(_event(_state("playing", "Bello e impossibile", SKIPPED, "t2")))
        await h.run_tasks()

    plays = h.calls("music_assistant", "play_media")
    assert len(plays) == plays_before + 1
    assert plays[-1].args[2]["media_id"] == CURRENT
    assert plays[-1].args[2]["enqueue"] == "replace"
    # Nothing silenced: the round is meant to be audible.
    assert not h.calls("media_player", "media_stop")[2:]


@pytest.mark.asyncio
async def test_current_song_updates_never_trigger_a_correction():
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h)
        guard, _ = h.subs[-1]
        plays_before = len(h.calls("music_assistant", "play_media"))
        guard(_event(_state("playing", "The Riddle", CURRENT, "t3")))
        guard(_event(_state("paused", "Bello e impossibile", SKIPPED, "t4")))
        await h.run_tasks()
    assert len(h.calls("music_assistant", "play_media")) == plays_before


@pytest.mark.asyncio
async def test_no_guard_without_an_abandoned_start():
    """The normal path subscribes to nothing beyond its own confirmation."""
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        h.hass.states.get = MagicMock(
            side_effect=_reads(
                _state("idle", ""), _state("playing", "The Riddle", CURRENT, "t1")
            )
        )
        assert await h.strategy.play(_song(CURRENT, "The Riddle")) is True
    # Only try_play's own confirmation listener — and it is already gone.
    assert len(h.subs) == 1
    h.subs[0][1].assert_called_once()
    assert not h.strategy._guard.watching


@pytest.mark.asyncio
async def test_correction_while_stopped_is_silenced_again():
    """A late arrival during a sample stop or pause must not leave the old
    song queued for the reveal's resume, nor make the room audible."""
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h)
        guard, _ = h.subs[-1]
        h.context.audio_wanted = False  # shell.stop() — sample stop
        stops_before = len(h.calls("media_player", "media_stop"))

        guard(_event(_state("playing", "Bello e impossibile", SKIPPED, "t2")))
        await h.run_tasks()
        assert h.calls("music_assistant", "play_media")[-1].args[2]["media_id"] == (
            CURRENT
        )
        # The corrected start loads → stopped again.
        guard(_event(_state("playing", "The Riddle", CURRENT, "t3")))
        await h.run_tasks()

    # One stop cuts the landing (#3678), one silences the corrected start.
    assert len(h.calls("media_player", "media_stop")) == stops_before + 2


@pytest.mark.asyncio
async def test_late_start_of_the_same_song_is_left_alone():
    """Another URI candidate of the song being played is the right music."""
    h = _Harness()
    other_uri = "spotify:track:altCand1"
    with patch.object(ma, "async_track_state_change_event", h.track):
        with patch.object(ma, "MA_PLAYBACK_TIMEOUT", 0.05):
            assert await h.strategy.play(_song(other_uri, "The Riddle")) is False
            h.hass.states.get = MagicMock(
                side_effect=_reads(
                    _state("idle", ""), _state("playing", "The Riddle", CURRENT, "t1")
                )
            )
            assert await h.strategy.play(_song(CURRENT, "The Riddle")) is True
    assert not h.strategy._guard.watching


@pytest.mark.asyncio
async def test_game_end_stops_the_guard():
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h)
        guard, unsub = h.subs[-1]
        h.strategy.forget_pending_starts()
        unsub.assert_called_once()
        plays_before = len(h.calls("music_assistant", "play_media"))
        guard(_event(_state("playing", "Bello e impossibile", SKIPPED, "t2")))
        await h.run_tasks()
    assert len(h.calls("music_assistant", "play_media")) == plays_before


@pytest.mark.asyncio
async def test_expired_abandoned_start_is_ignored():
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h)
        guard, _ = h.subs[-1]
        with patch.object(late_start_guard, "MA_STALE_START_WINDOW", -1.0):
            guard(_event(_state("playing", "Bello e impossibile", SKIPPED, "t2")))
        await h.run_tasks()
    assert h.calls("music_assistant", "play_media")[-1].args[2]["media_id"] == CURRENT
    assert len(h.calls("music_assistant", "play_media")) == 2


@pytest.mark.asyncio
async def test_corrections_are_capped():
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h)
        guard, _ = h.subs[-1]
        for i in range(ma.MA_STALE_START_MAX_CORRECTIONS + 2):
            # Each arrival counts once; re-add so the guard sees it again.
            h.strategy._guard.on_abandoned(SKIPPED, "x|y")
            guard(_event(_state("playing", "Bello", SKIPPED, f"t{i + 5}")))
        await h.run_tasks()
    assert len(h.calls("music_assistant", "play_media")) == (
        2 + ma.MA_STALE_START_MAX_CORRECTIONS
    )


@pytest.mark.asyncio
async def test_abandoned_track_arriving_during_the_wait_does_not_confirm():
    """Same artist would pass the #1381 Path 2 gate — the content id says no."""
    h = _Harness()
    with patch.object(ma, "MA_PLAYBACK_TIMEOUT", 0.05):
        assert await h.strategy.play(_song(SKIPPED, "Faith", "George Michael")) is (
            False
        )
        h.hass.states.get = MagicMock(
            side_effect=_reads(
                _state("playing", "Old song", "spotify://track/oldsong", "t0"),
                _state(
                    "playing", "Faith (Remastered)", SKIPPED, "t1", "George Michael"
                ),
            )
        )
        result = await h.strategy.play(
            _song(CURRENT, "Careless Whisper", artist="George Michael")
        )
    assert result is False
    assert h.context.last_failure_reason == "unavailable"


@pytest.mark.asyncio
async def test_stale_track_is_not_accepted_by_the_345_tolerance():
    """Title moved, so #345 would say "continuing anyway" — but it moved to
    the abandoned song, not to ours."""
    h = _Harness()
    with patch.object(ma, "MA_PLAYBACK_TIMEOUT", 0.05):
        assert (
            await h.strategy.play(
                _song(SKIPPED, "Bello e impossibile", "Gianna Nannini")
            )
            is False
        )
        h.hass.states.get = MagicMock(
            side_effect=_reads(
                _state("playing", "Old song", "spotify://track/oldsong", "t0"),
                _state(
                    "playing", "Bello e impossibile", SKIPPED, "t9", "Gianna Nannini"
                ),
            )
        )
        result = await h.strategy.play(_song(CURRENT, "The Riddle", "Nik Kershaw"))
    assert result is False
    assert h.context.last_failure_reason == "unavailable"


@pytest.mark.asyncio
async def test_shell_tracks_whether_audio_is_wanted_and_forgets_on_game_end():
    hass = MagicMock()
    hass.services.async_call = AsyncMock()
    svc = MediaPlayerService(hass, ENTITY, platform="music_assistant")
    assert svc._context.audio_wanted is True
    await svc.stop()
    assert svc._context.audio_wanted is False
    await svc.play()
    assert svc._context.audio_wanted is True

    svc._strategy.forget_pending_starts = MagicMock()
    await svc.restore_queue()
    svc._strategy.forget_pending_starts.assert_called_once()
    svc._strategy.forget_pending_starts.reset_mock()
    svc.snapshot_saved_states()
    svc._strategy.forget_pending_starts.assert_called_once()


@pytest.mark.asyncio
async def test_late_start_of_the_same_song_still_confirms_during_the_wait():
    """Another URI of the song being started, arriving late, is our music."""
    h = _Harness()
    other_uri = "spotify:track:altCand1"
    with patch.object(ma, "MA_PLAYBACK_TIMEOUT", 0.05):
        assert await h.strategy.play(_song(other_uri, "The Riddle")) is False
        h.hass.states.get = MagicMock(
            side_effect=_reads(
                _state("playing", "Old song", "spotify://track/oldsong", "t0"),
                _state("playing", "The Riddle", other_uri, "t1"),
            )
        )
        assert await h.strategy.play(_song(CURRENT, "The Riddle")) is True


async def _abandon_then_land_late(h: _Harness, age: float) -> bool:
    """#3418: an abandoned start lands ``age`` seconds after Beatify gave up."""
    with patch.object(ma, "MA_PLAYBACK_TIMEOUT", 0.05):
        assert (
            await h.strategy.play(
                _song(SKIPPED, "Bello e impossibile", "Gianna Nannini")
            )
            is False
        )
        stamp, key = h.strategy._guard.abandoned_starts[SKIPPED]
        h.strategy._guard.abandoned_starts[SKIPPED] = (stamp - age, key)
        h.hass.states.get = MagicMock(
            side_effect=_reads(
                _state("idle", ""),
                _state(
                    "playing", "Bello e impossibile", SKIPPED, "t9", "Gianna Nannini"
                ),
            )
        )
        return await h.strategy.play(_song(CURRENT, "The Riddle", "Nik Kershaw"))


@pytest.mark.asyncio
async def test_start_abandoned_184s_ago_is_still_recognised_3418():
    """Live test v4.8.8-rc7: the abandoned start landed 184 s later, outside
    the old 120 s window, and #345 'Continuing anyway' accepted it."""
    h = _Harness()
    assert await _abandon_then_land_late(h, 184.0) is False
    assert h.context.last_failure_reason == "unavailable"


@pytest.mark.asyncio
async def test_345_rejects_foreign_track_even_when_the_guard_forgot_3418():
    """Beyond any remembered window the content id still says the speaker
    moved to a track that is neither ours nor similar to ours."""
    h = _Harness()
    assert await _abandon_then_land_late(h, ma.MA_STALE_START_WINDOW + 60) is False
    assert h.context.last_failure_reason == "unavailable"


@pytest.mark.asyncio
async def test_345_still_accepts_a_relinked_copy_of_our_song_3418():
    """Different content id, same title: a relinked copy, not a stale start."""
    h = _Harness()
    with patch.object(ma, "MA_PLAYBACK_TIMEOUT", 0.05):
        h.hass.states.get = MagicMock(
            side_effect=_reads(
                _state("idle", ""),
                _state("playing", "The Riddle", "spotify://track/relinked1", "t9"),
            )
        )
        assert await h.strategy.play(_song(CURRENT, "The Riddle")) is True


@pytest.mark.asyncio
async def test_relinked_abandoned_start_is_replaced_by_the_current_song_3447():
    """Live test v4.8.9-rc4: MA resolved the abandoned Spotify id to another id
    of the same recording. The content id never matched the abandoned URI, so
    the wrong song played for the whole round. Title + artist recognise it."""
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h)
        guard, _ = h.subs[-1]
        plays_before = len(h.calls("music_assistant", "play_media"))

        guard(
            _event(
                _state(
                    "playing",
                    "Bello e impossibile",
                    "spotify--UcpG62CQ://track/0cKk8BKEi7zX",
                    "t2",
                )
            )
        )
        await h.run_tasks()

    plays = h.calls("music_assistant", "play_media")
    assert len(plays) == plays_before + 1
    assert plays[-1].args[2]["media_id"] == CURRENT
    assert SKIPPED not in h.strategy._guard.abandoned_starts


@pytest.mark.asyncio
async def test_unrelated_foreign_track_is_not_a_relinked_abandoned_start_3447():
    """Another id with another title or artist is not the abandoned song."""
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h)
        guard, _ = h.subs[-1]
        plays_before = len(h.calls("music_assistant", "play_media"))
        guard(
            _event(
                _state(
                    "playing",
                    "Bello e impossibile",
                    "spotify://track/otherOne",
                    "t2",
                    "Somebody Else",
                )
            )
        )
        guard(_event(_state("playing", "Another Song", "spotify://track/x2", "t3")))
        await h.run_tasks()
    assert len(h.calls("music_assistant", "play_media")) == plays_before


@pytest.mark.asyncio
async def test_relinked_abandoned_track_is_rejected_by_the_345_tolerance_3447():
    """A relinked copy of the abandoned song landing during the next start is
    not that start — even though its content id is not the abandoned URI.
    (Pin: #3418's foreign-track check already rejects it; this keeps it so.)"""
    h = _Harness()
    with patch.object(ma, "MA_PLAYBACK_TIMEOUT", 0.05):
        assert (
            await h.strategy.play(
                _song(SKIPPED, "Bello e impossibile", "Gianna Nannini")
            )
            is False
        )
        h.hass.states.get = MagicMock(
            side_effect=_reads(
                _state("idle", ""),
                _state(
                    "playing",
                    "Bello e impossibile",
                    "spotify://track/relinkedB",
                    "t9",
                    "Gianna Nannini",
                ),
            )
        )
        assert (
            await h.strategy.play(_song(CURRENT, "The Riddle", "Nik Kershaw")) is False
        )
    assert h.context.last_failure_reason == "unavailable"


@pytest.mark.asyncio
async def test_abandoned_start_landing_while_next_start_pends_is_stopped_3673():
    """No guard is armed between a new start's request and its confirmation."""
    h = _Harness()
    with (
        patch.object(ma, "async_track_state_change_event", h.track),
        patch.object(ma, "MA_PLAYBACK_TIMEOUT", 30.0),
    ):
        # Round N: the first song is abandoned, the next confirms (guard armed).
        await _skip_then_play(h)
        # Round N+1 starts: its guard is torn down, its own wait listener runs.
        h.hass.states.get = MagicMock(return_value=_state("idle", ""))
        subs_before = len(h.subs)
        play = asyncio.ensure_future(
            h.strategy.play(_song("spotify:track:NEXT1234", "Next"))
        )
        await _until_subscribed(h, subs_before)
        wait_listener, _ = h.subs[-1]

        # The abandoned song lands mid-wait: it must be stopped, not re-issued.
        stops_before = len(h.calls("media_player", "media_stop"))
        plays_before = len(h.calls("music_assistant", "play_media"))
        wait_listener(_event(_state("playing", "Bello e impossibile", SKIPPED, "t9")))
        await h.run_tasks()
        assert len(h.calls("media_player", "media_stop")) == stops_before + 1
        assert len(h.calls("music_assistant", "play_media")) == plays_before

        # The real request lands afterwards and still confirms normally.
        h.current = _state("playing", "Next", "spotify://track/NEXT1234", "t10")
        wait_listener(_event(h.current))
        assert await play is True


@pytest.mark.asyncio
async def test_next_song_landing_while_pending_is_not_stopped_3673():
    h = _Harness()
    with (
        patch.object(ma, "async_track_state_change_event", h.track),
        patch.object(ma, "MA_PLAYBACK_TIMEOUT", 30.0),
    ):
        await _skip_then_play(h)
        h.hass.states.get = MagicMock(return_value=_state("idle", ""))
        subs_before = len(h.subs)
        play = asyncio.ensure_future(
            h.strategy.play(_song("spotify:track:NEXT1234", "Next"))
        )
        await _until_subscribed(h, subs_before)
        wait_listener, _ = h.subs[-1]
        stops_before = len(h.calls("media_player", "media_stop"))
        h.current = _state("playing", "Next", "spotify://track/NEXT1234", "t10")
        wait_listener(_event(h.current))
        assert await play is True
        await h.run_tasks()
    assert len(h.calls("media_player", "media_stop")) == stops_before


async def _until_subscribed(h: _Harness, subs_before: int) -> None:
    """Yield to the loop until the pending start has registered its listener.

    #3897: a fixed ``asyncio.sleep(0.02)`` raced the 0.2 s start budget on a
    loaded CI runner; waiting on the event itself has no wall-clock dependency.
    """
    for _ in range(1000):
        if len(h.subs) > subs_before:
            return
        await asyncio.sleep(0)
    raise AssertionError("pending start never subscribed")


def _stops(h):
    return h.calls("media_player", "media_stop")


@pytest.mark.asyncio
async def test_post_confirm_landing_cuts_wrong_song_then_reissues_and_seeks_3678():
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h)
        guard, _ = h.subs[-1]
        stops_before = len(_stops(h))
        plays_before = len(h.calls("music_assistant", "play_media"))

        # The round's song has been playing for 9 s when the dropped one lands.
        h.strategy._guard.on_abandoned(SKIPPED, "a|b")
        t0 = late_start_guard.time.monotonic()
        with patch.object(late_start_guard.time, "monotonic", return_value=t0):
            h.strategy._arm_stale_guard(CURRENT, "x|y")
        guard, _ = h.subs[-1]
        guard(_event(_state("playing", "Bello e impossibile", SKIPPED, "t2")))
        await h.run_tasks()

        # Wrong song cut first, then the round's song re-issued.
        assert len(_stops(h)) == stops_before + 1
        assert len(h.calls("music_assistant", "play_media")) == plays_before + 1
        assert not h.calls("media_player", "media_seek")

        # It loads from 0:00 ~10 s after the confirm: seek to the round's position.
        with patch.object(late_start_guard.time, "monotonic", return_value=t0 + 10.0):
            guard(
                _event(
                    _state(
                        "playing",
                        "The Riddle",
                        f"spotify://track/{CURRENT[-8:]}",
                        "t3",
                    )
                )
            )
        await h.run_tasks()

    seeks = h.calls("media_player", "media_seek")
    assert len(seeks) == 1
    assert seeks[0].args[2]["seek_position"] == pytest.approx(10.0)
    # The seek happens once only.
    assert h.strategy._guard.resume_from is None


@pytest.mark.asyncio
async def test_post_confirm_landing_without_audio_wanted_does_not_seek_3678():
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h)
        guard, _ = h.subs[-1]
        h.context.audio_wanted = False
        guard(_event(_state("playing", "Bello e impossibile", SKIPPED, "t2")))
        await h.run_tasks()
    assert h.strategy._guard.resume_from is None
    assert not h.calls("media_player", "media_seek")


@pytest.mark.asyncio
async def test_post_confirm_landing_after_game_over_does_nothing_3678():
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h)
        guard, _ = h.subs[-1]
        stops_before = len(_stops(h))
        plays_before = len(h.calls("music_assistant", "play_media"))
        h.strategy._guard._state = GuardState.GAME_OVER  # watcher survives
        guard(_event(_state("playing", "Bello e impossibile", SKIPPED, "t2")))
        await h.run_tasks()
    assert len(_stops(h)) == stops_before
    assert len(h.calls("music_assistant", "play_media")) == plays_before
    assert not h.calls("media_player", "media_seek")


@pytest.mark.asyncio
async def test_post_confirm_correction_cap_is_respected_3678():
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h)
        guard, _ = h.subs[-1]
        stops_before = len(_stops(h))
        for i in range(ma.MA_STALE_START_MAX_CORRECTIONS + 2):
            h.strategy._guard.on_abandoned(SKIPPED, "x|y")
            guard(_event(_state("playing", "Bello", SKIPPED, f"t{i + 5}")))
        await h.run_tasks()
    assert len(_stops(h)) == stops_before + ma.MA_STALE_START_MAX_CORRECTIONS


@pytest.mark.asyncio
async def test_abandoned_start_loading_while_idle_is_cut_at_once_3748():
    """The late track shows up as idle + its title before it plays (rc2)."""
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h)
        guard, _ = h.subs[-1]
        stops_before = len(_stops(h))
        plays_before = len(h.calls("music_assistant", "play_media"))

        # Round 4 REVEAL: speaker idle with the abandoned track's title, long
        # before it reports "playing".
        guard(_event(_state("idle", "Bello e impossibile", SKIPPED, "t2")))
        await h.run_tasks()

    assert len(_stops(h)) == stops_before + 1
    plays = h.calls("music_assistant", "play_media")
    assert len(plays) == plays_before + 1
    assert plays[-1].args[2]["media_id"] == CURRENT


@pytest.mark.asyncio
async def test_idle_without_abandoned_track_is_ignored_3748():
    h = _Harness()
    with patch.object(ma, "async_track_state_change_event", h.track):
        await _skip_then_play(h)
        guard, _ = h.subs[-1]
        stops_before = len(_stops(h))
        plays_before = len(h.calls("music_assistant", "play_media"))
        guard(_event(_state("idle", "The Riddle", CURRENT, "t3")))
        guard(_event(_state("idle", "", "", "t4")))
        await h.run_tasks()
    assert len(_stops(h)) == stops_before
    assert len(h.calls("music_assistant", "play_media")) == plays_before
