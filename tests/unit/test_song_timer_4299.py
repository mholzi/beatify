"""#4299 / #4294: the "♪ Song" round timer and the preview-speaker cap.

"♪ Song" (``ROUND_DURATION_SONG`` = 0) has no countdown: the round ends once
everyone has answered (the existing early reveal), when the song ends, or at the
``SONG_ROUND_CAP_SECONDS`` stall guard. The speed bonus is measured against
``SONG_ROUND_SPEED_REFERENCE_SECONDS``, sabotage never rolls "Timer cut", and a
preview speaker ("TV screen", "This phone") runs the pick as its 30 s round.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.beatify.const import (
    BROWSER_PREVIEW_SECONDS,
    INTRO_DURATION_SECONDS,
    ROUND_DURATION_SONG,
    SABOTAGE_EFFECTS,
    SABOTAGE_FORCED_BET,
    SABOTAGE_FREEZE,
    SABOTAGE_TIMER_CUT,
    SONG_ROUND_CAP_SECONDS,
    SONG_ROUND_SPEED_REFERENCE_SECONDS,
)
from custom_components.beatify.game.config import GameOptions, is_valid_round_duration
from custom_components.beatify.game.round_manager import RoundManager
from custom_components.beatify.game.scoring import calculate_speed_multiplier
from custom_components.beatify.game.serializers import GameStateSerializer
from custom_components.beatify.game.state import GamePhase
from custom_components.beatify.server.saved_start import start_body_from_setup
from custom_components.beatify.services.browser_player import PLATFORM_BROWSER
from tests.conftest import make_game_state, make_songs
from tests.unit.test_round_settings_2586 import (
    _errors,
    _host,
    _playing_game,
    _reveal,
    _send,
)
from tests.unit.test_stop_song_keeps_the_reveal_2690 import (
    _game_in_reveal,
    _TickingSleep,
)


def _song_options(**overrides) -> GameOptions:
    return GameOptions(round_duration=ROUND_DURATION_SONG, **overrides)


# ---------------------------------------------------------------------------
# Validation: the new value is accepted everywhere options are validated
# ---------------------------------------------------------------------------


class TestValidation:
    def test_song_timer_is_a_valid_round_duration(self):
        assert is_valid_round_duration(ROUND_DURATION_SONG)
        assert _song_options().validate() == []

    @pytest.mark.parametrize("value", [1, 14, 61, -1, True, "0", None, 0.5])
    def test_other_values_outside_the_range_stay_invalid(self, value):
        assert not is_valid_round_duration(value)

    def test_a_shorter_song_sample_is_refused_with_song(self):
        # "Song plays" is locked to "All" while the song timer is picked.
        errors = _song_options(sample_duration=10).validate()
        assert [e.message_key for e in errors] == ["SAMPLE_DURATION_TOO_LONG"]

    def test_create_game_accepts_song(self):
        state = make_game_state()
        state.create_game(
            playlists=["t.json"],
            songs=make_songs(3),
            media_player="media_player.x",
            base_url="http://h",
            options=_song_options(),
        )
        assert state.song_timer is True
        assert state.round_duration == SONG_ROUND_CAP_SECONDS

    def test_lobby_patch_accepts_and_validates_song(self):
        state = make_game_state()
        state.create_game(
            playlists=["t.json"],
            songs=make_songs(3),
            media_player="media_player.x",
            base_url="http://h",
            round_duration=45,
        )
        patched, changed = GameOptions.patched(state, {"round_duration": 0})
        assert changed == ["round_duration"]
        assert patched.validate() == []
        assert state.apply_lobby_options(patched)
        assert state.song_timer is True

    def test_rematch_snapshot_carries_song(self):
        state = make_game_state()
        state.create_game(
            playlists=["t.json"],
            songs=make_songs(3),
            media_player="media_player.x",
            base_url="http://h",
            options=_song_options(),
        )
        assert GameOptions.capture(state).round_duration == ROUND_DURATION_SONG
        state.rematch_game()
        assert state.song_timer is True

    def test_saved_setup_carries_song(self):
        body = start_body_from_setup(
            {"game_settings": {"duration": 0, "sampleDuration": 10}}, {}
        )
        assert body["round_duration"] == ROUND_DURATION_SONG
        assert body["sample_duration"] == 0

    async def test_round_settings_handler_accepts_song(self):
        gs = await _playing_game()
        await _reveal(gs)
        handler, host = await _host(gs)

        await _send(handler, host, timer=ROUND_DURATION_SONG)

        assert _errors(host) == []
        assert gs.next_round_settings()["round_duration"] == ROUND_DURATION_SONG
        gs.apply_pending_round_settings()
        assert gs.song_timer is True
        assert gs.round_settings_notice == {"round_duration": ROUND_DURATION_SONG}

    async def test_round_settings_handler_still_rejects_other_values(self):
        gs = await _playing_game()
        await _reveal(gs)
        handler, host = await _host(gs)

        await _send(handler, host, timer=1)

        assert _errors(host)


# ---------------------------------------------------------------------------
# RoundManager: the timer in force
# ---------------------------------------------------------------------------


class TestRoundManager:
    def _rm(self) -> RoundManager:
        rm = RoundManager(time_fn=lambda: 1000.0)
        rm.round_duration = ROUND_DURATION_SONG
        return rm

    def test_song_runs_on_the_stall_guard(self):
        rm = self._rm()
        assert rm.song_timer is True
        assert rm.round_duration == SONG_ROUND_CAP_SECONDS
        assert rm.visible_round_duration == ROUND_DURATION_SONG
        assert rm.chosen_round_duration == ROUND_DURATION_SONG

    def test_speed_reference_is_sixty_seconds(self):
        rm = self._rm()
        assert rm.scoring_round_duration == SONG_ROUND_SPEED_REFERENCE_SECONDS
        rm.round_duration = 45
        assert rm.scoring_round_duration == 45

    def test_song_plays_whole(self):
        rm = self._rm()
        rm.sample_duration = 10  # a stale pick must not cut the song short
        assert rm.sample_playback_seconds() is None

    def test_intro_round_is_a_normal_fifteen_second_round(self):
        # Approved design: "Intro round stays at 15 s, also with this setting".
        rm = self._rm()
        rm.sample_duration = 10  # a stale pick must not cut the intro short
        rm.is_intro_round = True
        assert rm.song_timer is False
        assert rm.round_duration == INTRO_DURATION_SECONDS
        assert rm.scoring_round_duration == INTRO_DURATION_SECONDS
        assert rm.sample_playback_seconds() is None  # the round itself is 15 s
        # The setting the chips show is still "♪ Song".
        assert rm.visible_round_duration == ROUND_DURATION_SONG
        assert rm.chosen_round_duration == ROUND_DURATION_SONG

    def test_intro_round_on_a_preview_speaker_is_fifteen_seconds(self):
        rm = self._rm()
        rm.round_duration_cap = float(BROWSER_PREVIEW_SECONDS)
        rm.is_intro_round = True
        assert rm.round_duration == INTRO_DURATION_SECONDS

    def test_intro_round_with_a_seconds_timer_is_unchanged(self):
        rm = self._rm()
        rm.round_duration = 45
        rm.is_intro_round = True
        assert rm.round_duration == 45
        assert rm.sample_playback_seconds() == INTRO_DURATION_SECONDS

    def test_preview_speaker_falls_back_to_thirty(self):
        rm = self._rm()
        rm.round_duration_cap = float(BROWSER_PREVIEW_SECONDS)
        assert rm.song_timer is False
        assert rm.round_duration == BROWSER_PREVIEW_SECONDS
        assert rm.visible_round_duration == BROWSER_PREVIEW_SECONDS
        assert rm.chosen_round_duration == ROUND_DURATION_SONG


# ---------------------------------------------------------------------------
# Preview speakers (#4294)
# ---------------------------------------------------------------------------


class TestPreviewSpeakerCap:
    @pytest.mark.parametrize("pick", [45, 60, ROUND_DURATION_SONG])
    def test_longer_picks_run_thirty_seconds(self, pick):
        state = make_game_state()
        state.create_game(
            playlists=["t.json"],
            songs=make_songs(3),
            media_player="beatify_browser.tv",
            base_url="http://h",
            round_duration=pick,
            platform=PLATFORM_BROWSER,
        )
        assert state.round_duration == BROWSER_PREVIEW_SECONDS
        assert state.song_timer is False
        payload = GameStateSerializer.serialize(state)
        assert payload["song_timer"] is False
        assert payload["round_duration"] == BROWSER_PREVIEW_SECONDS
        # The host's pick comes back with a real speaker.
        state.platform = "sonos"
        assert state.chosen_round_duration == pick


# ---------------------------------------------------------------------------
# Speed bonus
# ---------------------------------------------------------------------------


class TestSpeedBonus:
    async def test_song_round_is_scored_as_a_sixty_second_round(self):
        gs = await _playing_game(options=_song_options())
        assert gs.song_timer is True
        assert gs.scoring_round_duration == SONG_ROUND_SPEED_REFERENCE_SECONDS

        player = gs.get_player("Host")
        player.submitted = True
        player.current_guess = gs.current_song["year"]
        player.submission_time = (
            gs.round_start_time + SONG_ROUND_SPEED_REFERENCE_SECONDS
        )
        gs.get_player("Guest").submitted = True
        gs.get_player("Guest").current_guess = gs.current_song["year"]
        gs.get_player("Guest").submission_time = gs.round_start_time
        await gs.end_round()

        # At the reference length the bonus has run out, as at a 60 s deadline;
        # against the 360 s stall guard it would still be at its maximum.
        assert gs.get_player("Host").speed_multiplier == pytest.approx(1.0)
        assert (
            calculate_speed_multiplier(
                SONG_ROUND_SPEED_REFERENCE_SECONDS, SONG_ROUND_CAP_SECONDS
            )
            > 1.0
        )
        assert gs.get_player("Guest").speed_multiplier > 1.0


# ---------------------------------------------------------------------------
# Sabotage: Timer cut is replaced
# ---------------------------------------------------------------------------


class TestSabotageTimerCut:
    def _game(self, round_duration):
        state = make_game_state()
        state.create_game(
            playlists=["t.json"],
            songs=make_songs(3),
            media_player="media_player.x",
            base_url="http://h",
            round_duration=round_duration,
        )
        for name in ("Alice", "Bob"):
            ws = MagicMock()
            ws.closed = False
            state.add_player(name, ws)
        state.get_player("Alice").sabotage_available = True
        state.phase = GamePhase.PLAYING
        return state

    def _pool_seen(self, state):
        """Run ``GameState.use_sabotage`` and record the pool the roll saw."""
        seen: list[tuple[str, ...]] = []
        real = state._powerup_manager.use_sabotage

        def roll(pool):
            seen.append(tuple(pool))
            return pool[0]

        def with_recorded_roll(*args, **kwargs):
            return real(*args, effect_roll=roll, **kwargs)

        with patch.object(
            state._powerup_manager, "use_sabotage", side_effect=with_recorded_roll
        ):
            result = state.use_sabotage("Alice", "Bob")
        return result, seen[0]

    def test_song_timer_never_rolls_timer_cut(self):
        state = self._game(ROUND_DURATION_SONG)
        result, pool = self._pool_seen(state)
        assert SABOTAGE_TIMER_CUT not in pool
        assert set(pool) == {SABOTAGE_FORCED_BET, SABOTAGE_FREEZE}
        assert result["effect"] in (SABOTAGE_FORCED_BET, SABOTAGE_FREEZE)

    def test_seconds_timer_keeps_all_three(self):
        state = self._game(45)
        _result, pool = self._pool_seen(state)
        assert pool == SABOTAGE_EFFECTS

    def test_title_artist_song_round_lands_a_freeze(self):
        state = self._game(ROUND_DURATION_SONG)
        pm = state._powerup_manager
        result = pm.use_sabotage(
            "Alice",
            "Bob",
            state.players,
            state.phase,
            state._now(),
            effect_roll=lambda pool: (
                (_ for _ in ()).throw(AssertionError) if len(pool) != 1 else pool[0]
            ),
            forced_bet_allowed=False,
            timer_cut_allowed=False,
        )
        assert result["effect"] == SABOTAGE_FREEZE


# ---------------------------------------------------------------------------
# Round end: everyone answered, or the song ended
# ---------------------------------------------------------------------------


class TestSongRoundEnd:
    async def test_all_answered_ends_the_round(self):
        gs = await _playing_game(options=_song_options())
        for name in ("Host", "Guest"):
            player = gs.get_player(name)
            player.submitted = True
            player.current_guess = gs.current_song["year"]
            player.submission_time = gs.round_start_time
        await gs.trigger_early_reveal_if_complete()
        assert gs.phase == GamePhase.REVEAL

    async def test_one_missing_answer_keeps_the_round_open(self):
        gs = await _playing_game(options=_song_options())
        player = gs.get_player("Host")
        player.submitted = True
        player.current_guess = gs.current_song["year"]
        player.submission_time = gs.round_start_time
        await gs.trigger_early_reveal_if_complete()
        assert gs.phase == GamePhase.PLAYING

    async def _countdown(self, gs, states, delay=SONG_ROUND_CAP_SECONDS):
        gs._media_player_service.get_playback_state = MagicMock(side_effect=states)
        ticks = _TickingSleep()
        with patch(
            "custom_components.beatify.game.state_reveal_transition.asyncio.sleep",
            ticks,
        ):
            await gs._song_round_countdown(delay)
        return ticks

    async def test_song_end_ends_the_round(self):
        gs = await _playing_game(options=_song_options())
        # playing, playing, then the track runs out.
        states = ["playing", "playing", "playing", "idle", "idle", "idle"]
        ticks = await self._countdown(gs, states + ["idle"] * 10)
        assert gs._round_manager.song_ended_in_round is True
        assert ticks.ticks < 10

    async def test_timer_task_ends_the_round_at_song_end(self):
        gs = await _playing_game(options=_song_options())
        gs._media_player_service.get_playback_state = MagicMock(
            side_effect=["playing", "playing"] + ["idle"] * 20
        )
        gs.announce_time_up = AsyncMock()
        with patch(
            "custom_components.beatify.game.state_reveal_transition.asyncio.sleep",
            _TickingSleep(),
        ):
            await gs._timer_countdown(SONG_ROUND_CAP_SECONDS)
        assert gs.phase == GamePhase.REVEAL
        # No clock ran out, so there is no "time's up".
        gs.announce_time_up.assert_not_awaited()

    async def test_silent_speaker_is_no_song_end(self):
        gs = await _playing_game(options=_song_options())
        gs._audio_seen_round = None
        ticks = await self._countdown(gs, ["idle"] * 400, delay=20)
        assert gs._round_manager.song_ended_in_round is False
        assert ticks.reveal_seconds == 20  # ran to the cap it was given

    async def test_host_stop_is_no_song_end(self):
        gs = await _playing_game(options=_song_options())
        gs._round_manager.song_stopped = True
        ticks = await self._countdown(gs, ["playing"] + ["idle"] * 400, delay=20)
        assert gs._round_manager.song_ended_in_round is False
        assert ticks.reveal_seconds == 20

    async def test_intro_round_counts_down_fifteen_seconds(self):
        gs = await _playing_game(options=_song_options())
        gs._round_manager.is_intro_round = True
        gs._media_player_service.get_playback_state = MagicMock(return_value="idle")
        gs.announce_time_up = AsyncMock()
        sleep = AsyncMock()
        with patch("custom_components.beatify.game.round_manager.asyncio.sleep", sleep):
            await gs._timer_countdown(gs.round_duration)
        # A plain countdown: no song-end polling, time's up as in any round.
        sleep.assert_awaited_once_with(INTRO_DURATION_SECONDS)
        gs._media_player_service.get_playback_state.assert_not_called()
        gs.announce_time_up.assert_awaited_once()
        assert gs.phase == GamePhase.REVEAL
        assert gs._round_manager.song_ended_in_round is False

    async def test_start_round_gives_an_intro_round_a_fifteen_second_deadline(self):
        gs = await _playing_game(options=_song_options())
        rm = gs._round_manager

        def pick_intro(_song, _hass):
            rm.is_intro_round = True
            return False  # no splash: the timer starts straight away

        gs.phase = GamePhase.REVEAL
        with patch.object(rm, "prepare_intro_round", side_effect=pick_intro):
            assert await gs.start_round() is True
        assert gs.is_intro_round is True
        assert gs.song_timer is False
        seconds = (gs.deadline - int(gs._now() * 1000)) / 1000.0
        assert seconds == pytest.approx(INTRO_DURATION_SECONDS, abs=1)
        gs.cancel_timer()

    async def test_intro_round_ends_early_when_all_answered(self):
        gs = await _playing_game(options=_song_options())
        gs._round_manager.is_intro_round = True
        for name in ("Host", "Guest"):
            player = gs.get_player(name)
            player.submitted = True
            player.current_guess = gs.current_song["year"]
            player.submission_time = gs.round_start_time
        await gs.trigger_early_reveal_if_complete()
        assert gs.phase == GamePhase.REVEAL

    async def test_intro_round_keeps_the_song_setting_for_the_next_round(self):
        gs = await _playing_game(options=_song_options())
        gs._round_manager.is_intro_round = True
        assert gs.next_round_settings()["round_duration"] == ROUND_DURATION_SONG
        gs.set_round_settings(timer=ROUND_DURATION_SONG)
        gs.apply_pending_round_settings()
        assert gs.round_settings_notice is None

    async def test_seconds_timer_does_not_poll_the_speaker(self):
        gs = await _playing_game(options=GameOptions(round_duration=30))
        assert gs.song_timer is False
        gs._media_player_service.get_playback_state = MagicMock(return_value="idle")
        sleep = AsyncMock()
        with patch("custom_components.beatify.game.round_manager.asyncio.sleep", sleep):
            await gs._timer_countdown(30)
        sleep.assert_awaited_once_with(30)
        gs._media_player_service.get_playback_state.assert_not_called()

    async def test_reveal_after_a_song_end_is_not_skipped(self):
        # "advance at song end": the silence that ended the round is not the
        # reveal's own song end, so the reveal keeps its normal dwell.
        state = _game_in_reveal(round_duration=ROUND_DURATION_SONG)
        state._audio_seen_round = state.round
        state._round_manager.song_ended_in_round = True
        ticks = _TickingSleep()
        with patch(
            "custom_components.beatify.game.state_auto_advance.asyncio.sleep", ticks
        ):
            await state._reveal_auto_advance(0)
        assert ticks.reveal_seconds >= 15
        state.start_round.assert_awaited_once()


# ---------------------------------------------------------------------------
# What the screens get
# ---------------------------------------------------------------------------


class TestSerialization:
    async def test_playing_state_says_song(self):
        gs = await _playing_game(options=_song_options())
        payload = GameStateSerializer.serialize(gs)
        assert payload["song_timer"] is True

    async def test_intro_round_shows_a_normal_countdown(self):
        # No ♪, "No rush" or "Waiting for": every screen keys off song_timer.
        gs = await _playing_game(options=_song_options())
        gs._round_manager.is_intro_round = True
        payload = GameStateSerializer.serialize(gs)
        assert payload["song_timer"] is False
        assert payload["round_duration"] == INTRO_DURATION_SECONDS

    async def test_seconds_timer_is_unchanged(self):
        gs = await _playing_game(options=GameOptions(round_duration=45))
        payload = GameStateSerializer.serialize(gs)
        assert payload["song_timer"] is False
        assert payload["round_duration"] == 45
