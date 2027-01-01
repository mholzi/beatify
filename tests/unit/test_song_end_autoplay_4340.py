"""#4340: a "♪ Song" round ends when the queue moves on to another track.

Music Assistant's "Don't stop the music" keeps the speaker ``playing``, so the
old song-end signal (it stopped) never came and the 360 s cap ended the round.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.beatify.services.media_player import MediaPlayerService
from custom_components.beatify.services.playback.track_watch import TrackWatch
from tests.unit.test_stop_song_keeps_the_reveal_2690 import (
    _game_in_reveal,
    _TickingSleep,
)

URI = "spotify:track:abc123"
SONG = {"title": "Saturday Night", "artist": "Bay City Rollers", "uri": URI}


def _state(
    title="Saturday Night",
    artist="Bay City Rollers",
    content_id="library://track/1",
    position=0,
    state="playing",
):
    return MagicMock(
        state=state,
        attributes={
            "media_title": title,
            "media_artist": artist,
            "media_content_id": content_id,
            "media_position": position,
        },
    )


def _other(**overrides):
    values = {
        "title": "Bend It",
        "artist": "Dave Dee",
        "content_id": "library://track/2",
    }
    values.update(overrides)
    return _state(**values)


def _watch() -> TrackWatch:
    watch = TrackWatch()
    watch.start(SONG, URI)
    return watch


class TestTrackWatch:
    def test_next_track_is_noticed(self):
        watch = _watch()
        assert watch.left_track(_state()) is False
        assert watch.left_track(_state(position=100)) is False
        assert watch.left_track(_other()) is True

    def test_without_content_id(self):
        watch = _watch()
        watch.left_track(_state(content_id=None))
        assert watch.left_track(_other(content_id=None)) is True

    def test_stale_previous_song_says_nothing(self):
        watch = _watch()
        assert watch.left_track(_other()) is False
        assert watch.left_track(_state()) is False
        assert watch.left_track(_other()) is True

    def test_respelled_id_or_title_is_the_same_track(self):
        watch = _watch()
        watch.left_track(_state())
        assert watch.left_track(_state(content_id="spotify://track/abc123")) is False
        assert watch.left_track(_state(title="Saturday Night - Remaster")) is False
        assert watch.left_track(_state(title="")) is False

    def test_restart_of_the_same_track(self):
        watch = _watch()
        watch.left_track(_state())
        watch.left_track(_state(position=170))
        assert watch.left_track(_state(position=1)) is True

    def test_restart_after_beatify_resumed_is_not_an_end(self):
        watch = _watch()
        watch.left_track(_state(position=60))
        watch.hold_position()
        assert watch.left_track(_state(position=0)) is False

    def test_idle_is_left_to_the_playback_state(self):
        watch = _watch()
        watch.left_track(_state())
        assert watch.left_track(_other(state="idle")) is False


def _service(states: list) -> MediaPlayerService:
    hass = MagicMock()
    hass.services.async_call = AsyncMock()
    hass.states.get = MagicMock(side_effect=lambda _entity: states[0])
    service = MediaPlayerService(hass, "media_player.esszimmer", "music_assistant")
    service._strategy = MagicMock(playback_method="uri")
    service._strategy.play = AsyncMock(return_value=True)
    return service


async def _playing_service() -> tuple[MediaPlayerService, list]:
    states = [_state()]
    service = _service(states)
    assert await service.play_song(dict(SONG)) is True
    return service, states


class TestService:
    async def test_play_song_records_the_track(self):
        service, states = await _playing_service()
        states[0] = _other()
        assert service.has_left_track() is True


class TestSongRound:
    async def test_round_ends_and_speaker_is_stopped(self):
        gs = _game_in_reveal()
        service, states = await _playing_service()
        states[0] = _other()
        gs._media_player_service = service
        rm = gs._round_manager
        with (
            patch.object(type(rm), "song_timer", property(lambda _self: True)),
            patch.object(rm, "is_intro_round", False),
            patch.object(rm, "sample_stopped", False),
            patch("asyncio.sleep", _TickingSleep()),
        ):
            await gs._song_round_countdown(360)

        assert rm.song_ended_in_round is True
        service._hass.services.async_call.assert_any_call(
            "media_player", "media_stop", {"entity_id": "media_player.esszimmer"}
        )

    async def test_announcement_is_not_a_song_end(self):
        gs = _game_in_reveal()
        service, states = await _playing_service()
        states[0] = _other()
        gs._media_player_service = service
        with patch.object(gs, "announcement_busy_seconds", lambda: 3.0):
            assert gs._song_finished() is False
        assert gs._song_finished() is True

    @pytest.mark.parametrize("seconds", [0, 30])
    async def test_reveal_stops_the_unrelated_track(self, seconds):
        gs = _game_in_reveal()
        service, states = await _playing_service()
        states[0] = _other()
        gs._media_player_service = service
        gs._round_manager.song_ended_in_round = False
        gs.start_round = AsyncMock(return_value=True)
        sleeper = _TickingSleep()
        with patch("asyncio.sleep", sleeper):
            await gs._reveal_auto_advance(seconds)

        gs.start_round.assert_awaited_once()
        service._hass.services.async_call.assert_any_call(
            "media_player", "media_stop", {"entity_id": "media_player.esszimmer"}
        )
