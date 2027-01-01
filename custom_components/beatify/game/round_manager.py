"""Round lifecycle manager for Beatify (Issue #464).

Owns all per-round state that was previously scattered across
``GameState``: round counter, timer/deadline, current song,
intro-mode logic, and metadata-pending flag.

``GameState`` delegates property access and method calls here so
the public interface stays identical.
"""

from __future__ import annotations

import asyncio
import logging
import random
from typing import TYPE_CHECKING, Any

from custom_components.beatify.const import (
    DEFAULT_ROUND_DURATION,
    INTRO_DURATION_SECONDS,
    ROUND_DURATION_SONG,
    SONG_ROUND_CAP_SECONDS,
    SONG_ROUND_SPEED_REFERENCE_SECONDS,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from homeassistant.core import HomeAssistant

    from .challenges import ChallengeManager
    from .player import PlayerSession
    from .playlist import PlaylistManager
    from .protocols import MediaPlayerProtocol
    from .types import RoundAnalytics

_LOGGER = logging.getLogger(__name__)


def _log_timer_task_failure(task: asyncio.Task) -> None:
    """Surface silent crashes in the round timer task (#816).

    Without this done-callback, an unhandled exception in the timer
    coroutine (or anything it awaits — including end_round and the
    full scoring path) leaves the task in `done with exception` state
    but nobody retrieves the result, so the round stays frozen on
    PLAYING with no diagnostic in the logs. Logging the exception here
    means the next time this happens we have a clear stack trace
    pointing at the actual cause.
    """
    if task.cancelled():
        return  # Cancellation is expected (admin pressed End/Pause/Skip).
    exc = task.exception()
    if exc is not None:
        _LOGGER.error(
            "Round timer task crashed silently — round will stay frozen "
            "on PLAYING. Error: %s",
            exc,
            exc_info=exc,
        )


# Intro mode constraints
_INTRO_MIN_ROUND = 3  # No intro before round 3
_INTRO_MIN_GAP = 2  # At least 2 normal rounds between intros
_INTRO_FORCE_GAP = 5  # Force intro after 5 non-intro rounds
_INTRO_PROBABILITY = 0.20  # ~20 % chance per eligible round
_INTRO_MIN_DURATION_MS = 30_000  # Song must be >= 30 s


class RoundManager:
    """Manages round lifecycle: number, timer, deadline, intro mode, metadata."""

    def __init__(self, time_fn: Callable[[], float]) -> None:
        self._now = time_fn

        # Round tracking
        # #4027: True between the rollback of a round whose song is being
        # replaced and the commit of the replacement.
        self.replacement_pending = False
        self.round: int = 0
        self.total_rounds: int = 0
        self.deadline: int | None = None
        self.current_song: dict[str, Any] | None = None
        self.last_round: bool = False
        self.round_start_time: float | None = None
        # The host's timer. ``round_duration`` reads it through
        # ``round_duration_cap``, which a browser target sets to its 30-second
        # preview length: the clip ends there, so the round does too.
        self._round_duration: float = DEFAULT_ROUND_DURATION
        self.round_duration_cap: float | None = None
        self.song_stopped: bool = False
        self.round_analytics: RoundAnalytics | None = None

        # #3152: the host's "song plays for" setting (0 = the whole round) and
        # the per-round flag that the sample has run out and the speaker was
        # stopped. Distinct from `song_stopped`, which records that the HOST
        # stopped the song on purpose and keeps the reveal silent.
        self.sample_duration: int = 0
        self.sample_stopped: bool = False
        # #4299: a "♪ Song" round ended because its song played out. The
        # reveal's "advance at song end" must not read that same silence as
        # its own song end and skip the reveal two seconds in.
        self.song_ended_in_round: bool = False

        # #2646: the host dropped this round instead of scoring it. Per-round,
        # so `initialize_round` clears it; `voided_rounds` is game-level and is
        # only cleared by `reset()`.
        self.round_voided: bool = False
        self.void_reason: str | None = None
        self.voided_rounds: list[dict[str, Any]] = []

        # Metadata
        self.metadata_pending: bool = False

        # Early reveal (all players submitted)
        self._early_reveal: bool = False

        # Timer tasks
        self._timer_task: asyncio.Task | None = None
        self._intro_stop_task: asyncio.Task | None = None
        self._sample_stop_task: asyncio.Task | None = None  # #3152
        self._metadata_task: asyncio.Task | None = None

        # Intro mode
        self.intro_mode_enabled: bool = False
        self.is_intro_round: bool = False
        self.intro_stopped: bool = False
        self._intro_round_start_time: float | None = None
        self._intro_splash_pending: bool = False
        # #4192: True while the replacement for a failed intro song is loading.
        self.replacement_loading: bool = False
        # Same idea as the intro splash, for TTS: while round-start
        # announcements are still playing the stamped deadline is only a
        # placeholder — the song is not audible yet, so the round has not
        # really begun. start_timer_at_playback() re-stamps it the moment
        # playback is confirmed.
        self._deadline_deferred: bool = False
        # #2875: True while confirm_intro_splash is awaiting the deferred
        # song's playback. The splash flag is already cleared (so a double
        # tap cannot start the song twice, #493), but the deadline is still
        # the placeholder from initialize_round until the await returns.
        self._intro_playback_pending: bool = False
        self._intro_splash_deferred_song: dict[str, Any] | None = None
        self._rounds_since_intro: int = 0

    @property
    def round_duration(self) -> float:
        """The round timer in force: the host's choice, capped by the speaker.

        Only a browser target sets a cap (``BROWSER_PREVIEW_SECONDS``): its
        preview clip is 30 seconds long, and a 45-second round would leave the
        room in silence for the last 15. The host's choice is kept as it was,
        so switching back to a real speaker restores it.

        #4299: the "♪ Song" timer has no countdown. Its deadline is the stall
        guard ``SONG_ROUND_CAP_SECONDS``; the round normally ends earlier, when
        everyone has answered or the song ends (``song_timer``). A browser
        target runs it as its capped 30-second round instead. An intro round
        stays a normal ``INTRO_DURATION_SECONDS`` countdown round on it.
        """
        chosen = self._round_duration
        if chosen == ROUND_DURATION_SONG:
            if self.is_intro_round:
                intro = float(INTRO_DURATION_SECONDS)
                if self.round_duration_cap is not None:
                    return min(intro, self.round_duration_cap)
                return intro
            if self.round_duration_cap is not None:
                return self.round_duration_cap
            return float(SONG_ROUND_CAP_SECONDS)
        if self.round_duration_cap is not None:
            return min(chosen, self.round_duration_cap)
        return chosen

    @round_duration.setter
    def round_duration(self, value: float) -> None:
        self._round_duration = value

    @property
    def song_timer(self) -> bool:
        """True when the round runs on the "♪ Song" timer (#4299).

        False on a browser target: its 30-second preview cannot play a whole
        song, so the round falls back to the capped 30-second countdown
        (#4294), exactly as a 45- or 60-second pick does there. False in an
        intro round too: that one stays a normal 15-second countdown round.
        """
        return (
            self._round_duration == ROUND_DURATION_SONG
            and self.round_duration_cap is None
            and not self.is_intro_round
        )

    @property
    def visible_round_duration(self) -> int:
        """The host's timer as the setting chips show it (#4299).

        Seconds (capped by a browser target), or 0 for "♪ Song". An intro
        round's 15 seconds are not a setting, so they never show here.
        """
        chosen = self._round_duration
        if chosen == ROUND_DURATION_SONG:
            if self.round_duration_cap is None:
                return ROUND_DURATION_SONG
            return int(self.round_duration_cap)
        if self.round_duration_cap is not None:
            return int(min(chosen, self.round_duration_cap))
        return int(chosen)

    @property
    def scoring_round_duration(self) -> float:
        """The round length the speed bonus is measured against (#4299).

        A "♪ Song" round has no fixed length, so the bonus is computed as if
        it lasted ``SONG_ROUND_SPEED_REFERENCE_SECONDS``.
        """
        if self.song_timer:
            return float(SONG_ROUND_SPEED_REFERENCE_SECONDS)
        return self.round_duration

    @property
    def chosen_round_duration(self) -> float:
        """The host's timer without the speaker cap (#4291).

        Anything that writes the timer back (rematch, lobby patch) must read
        this one, or a browser target's 30 seconds replace the host's choice.
        """
        return self._round_duration

    @property
    def visible_round(self) -> int:
        """Round number the screens show (#4027).

        Differs from ``round`` only while a rolled-back round waits for its
        replacement song; the phase stays PLAYING and state is still broadcast.
        """
        return self.round + 1 if self.replacement_pending else self.round

    # ------------------------------------------------------------------
    # Reset
    # ------------------------------------------------------------------

    def reset(self) -> None:
        """Reset all round state for a new game / end-game."""
        self.cancel_timer()
        self._cancel_intro_timer()
        self._cancel_sample_timer()
        self._cancel_metadata_task()

        self.round = 0
        self.replacement_pending = False  # #4027
        self.replacement_loading = False  # #4192
        self.total_rounds = 0
        self.deadline = None
        self.current_song = None
        self.last_round = False
        self.round_start_time = None
        self.round_duration = DEFAULT_ROUND_DURATION
        self.song_stopped = False
        self.sample_duration = 0  # #3152
        self.sample_stopped = False  # #3152
        self.song_ended_in_round = False  # #4299
        self.round_analytics = None
        self.round_voided = False  # #2646
        self.void_reason = None  # #2646
        self.voided_rounds = []  # #2646 — game-level, so only cleared here
        self.metadata_pending = False
        self._early_reveal = False

        self.is_intro_round = False
        self.intro_stopped = False
        self._intro_round_start_time = None
        self._intro_splash_pending = False
        # #2615: the deferral is per-round state like the splash flag above,
        # so it must not survive into the next game. It is otherwise cleared
        # only by start_timer_at_playback and confirm_intro_splash, and a game
        # ended while either was still outstanding (TTS announcements running,
        # or an unconfirmed intro splash) leaves it True. is_deadline_passed()
        # then answers False for every round of the next game, which silently
        # disables force_end_round_if_overdue, the client round watchdogs and
        # the late-guess guard in handle_submit.
        self._deadline_deferred = False
        self._intro_playback_pending = False
        self._intro_splash_deferred_song = None
        self._rounds_since_intro = 0

    # ------------------------------------------------------------------
    # Timer management
    # ------------------------------------------------------------------

    def cancel_timer(self) -> None:
        """Cancel the round timer task if running."""
        if self._timer_task is not None:
            self._timer_task.cancel()
            self._timer_task = None

    def _cancel_intro_timer(self) -> None:
        """Cancel the intro auto-stop task if running."""
        if self._intro_stop_task is not None:
            self._intro_stop_task.cancel()
            self._intro_stop_task = None

    def _cancel_sample_timer(self) -> None:
        """Cancel the sample auto-stop task if running (#3152)."""
        if self._sample_stop_task is not None:
            self._sample_stop_task.cancel()
            self._sample_stop_task = None

    def clear_intro_splash(self) -> None:
        """Drop a still-pending intro splash when its round ends (#3093).

        The splash only exists while the round is PLAYING. If the host skips
        the round before confirming it, the flag (and the deferred song, which
        is only ever consumed by ``confirm_intro_splash`` behind that flag)
        must not leak into REVEAL frames.
        """
        self._intro_splash_pending = False
        self._intro_splash_deferred_song = None

    def _cancel_metadata_task(self) -> None:
        """Cancel the background metadata task if running."""
        if self._metadata_task is not None:
            self._metadata_task.cancel()
            self._metadata_task = None

    @staticmethod
    def _on_metadata_task_done(task: asyncio.Task) -> None:
        """Log unhandled exceptions from background metadata fetch."""
        if task.cancelled():
            return
        exc = task.exception()
        if exc is not None:
            _LOGGER.error("Background metadata fetch failed: %s", exc)

    def defer_deadline(self) -> None:
        """Mark the stamped deadline as not-yet-started (announcements)."""
        self._deadline_deferred = True

    def start_timer_at_playback(
        self, timer_countdown: Any = None, extra_seconds: float = 0.0
    ) -> None:
        """Re-stamp the deadline from NOW, because the song is now audible.

        Round-start announcements run between ``initialize_round`` and the
        first audible note, so a deadline stamped at init hands the players a
        round that is already partly spent. On a 15s round with a spoken
        round number and a countdown that leaves under 7 seconds of music.

        This mirrors ``confirm_intro_splash`` exactly (#1699): cancel the
        placeholder timer, recompute ``deadline`` from the current moment,
        and re-arm the countdown. Idempotent — calling it without a deferral
        pending does nothing, so a provider that never announces is
        unaffected.

        #2543: an intro-splash round must NOT be started here. With intro mode
        and TTS both on, ``_start_round_locked`` defers the deadline for the
        announcements while ``_prepare_intro_round`` also holds playback back
        for the splash. Re-stamping here would arm a real countdown on a round
        whose song has not played yet — a host who takes longer than
        ``round_duration`` to confirm would see the round end in silence, every
        player scored as "missed". The deferral is left standing for
        ``confirm_intro_splash``, which owns the clock for that round.

        ``extra_seconds`` (#2546) keeps the announcement budget the caller
        already computed: the announce_* helpers queue their phrases rather
        than blocking until the speaker is done, so at this point the room may
        still be listening to the round number and the countdown. Without it
        the re-stamp silently discards both the measured announcement cost and
        the user's #1211 "Timer delay" — the very setting that exists to keep
        that time out of the round.
        """
        if self._intro_splash_pending:
            return
        if not self._deadline_deferred:
            return
        self._deadline_deferred = False
        self.cancel_timer()
        now = self._now()
        self.round_start_time = now
        extra_ms = max(0, int(float(extra_seconds) * 1000))
        self.deadline = int(now * 1000) + int(self.round_duration * 1000) + extra_ms
        delay = self.round_duration + (extra_ms / 1000.0)
        countdown = timer_countdown or self._timer_countdown
        self._timer_task = asyncio.create_task(countdown(delay))
        self._timer_task.add_done_callback(_log_timer_task_failure)

    def is_deadline_passed(self) -> bool:
        """Return True if the round deadline has passed."""
        # #1699: while an intro splash is still pending, the deadline stamped by
        # initialize_round is only a placeholder — the round timer has NOT
        # started counting down (that is deferred to confirm_intro_splash, which
        # recomputes the deadline from the moment the deferred song plays). Until
        # then the round has not really begun, so report the deadline as
        # not-passed. This closes the same blind spot in the client watchdog
        # (handle_round_timeout gates on is_deadline_passed): otherwise a splash
        # left unconfirmed past round_duration would let a client nudge end_round
        # on a round whose song never even played.
        if self._intro_splash_pending or self._deadline_deferred:
            return False
        # #2875: the same holds while confirm_intro_splash waits for the
        # deferred song to start — the deadline is re-stamped only after that.
        if self._intro_playback_pending:
            return False
        if self.deadline is None:
            return False
        now_ms = int(self._now() * 1000)
        return now_ms >= self.deadline

    async def _timer_countdown(self, delay_seconds: float) -> None:
        """Sleep for the round timer duration.

        The caller (``GameState._timer_countdown``) wraps this with
        phase-aware ``end_round`` logic.
        """
        await asyncio.sleep(delay_seconds)

    async def _intro_auto_stop(
        self,
        remaining_seconds: float,
        on_round_end: Callable[[], Awaitable[None]] | None,
    ) -> None:
        """Auto-stop the intro after *remaining_seconds*.

        Sets ``intro_stopped = True`` so the frontend switches to the
        guessing UI.  Does **not** stop media playback itself: the speaker
        is silenced by the sample stop (``sample_playback_seconds`` covers
        intro rounds since #3199) and the reveal brings the song back.
        """
        try:
            await asyncio.sleep(remaining_seconds)
            self.intro_stopped = True
            _LOGGER.info("Intro auto-stopped after %.1fs", remaining_seconds)
            if on_round_end:
                await on_round_end()
        except asyncio.CancelledError:
            _LOGGER.debug("Intro auto-stop cancelled")
            raise

    # ------------------------------------------------------------------
    # Song sample (#3152)
    # ------------------------------------------------------------------

    def sample_playback_seconds(self) -> float | None:
        """How long the song plays this round, or None for the whole round.

        The host's ``sample_duration`` applies to every round. An intro round
        plays only its ``INTRO_DURATION_SECONDS`` (#3199) even without a sample;
        when both apply, the shorter one decides how long the song is audible.
        A limit that is not shorter than the round is no limit at all.
        """
        limits: list[float] = []
        # #4299: "♪ Song" plays the whole song. An intro round is a normal
        # 15-second round there (round_duration), so its clip needs no stop.
        if self.sample_duration and self._round_duration != ROUND_DURATION_SONG:
            limits.append(float(self.sample_duration))
        if self.is_intro_round:
            limits.append(float(INTRO_DURATION_SECONDS))
        if not limits:
            return None
        limit = min(limits)
        if limit >= self.round_duration:
            return None
        return limit

    def sample_remaining_seconds(self) -> float | None:
        """Seconds of the sample still to play, measured on the round clock.

        The sample ends when the round has ``round_duration - sample`` left, so
        it follows every re-stamp of ``deadline`` (announcements, the intro
        splash, a pause) without a clock of its own. None when the round has no
        sample or no deadline yet.
        """
        limit = self.sample_playback_seconds()
        if limit is None or self.deadline is None:
            return None
        round_remaining = (self.deadline - int(self._now() * 1000)) / 1000.0
        return round_remaining - (self.round_duration - limit)

    def arm_sample_stop(
        self,
        stop_playback: Callable[[], Awaitable[None]],
        on_round_end: Callable[[], Awaitable[None]] | None,
    ) -> None:
        """(Re)arm the sample auto-stop from the current deadline.

        Idempotent: an earlier task is cancelled first, and a round without a
        sample, or one whose sample already ran out, arms nothing.
        """
        self._cancel_sample_timer()
        if self.sample_stopped:
            return
        remaining = self.sample_remaining_seconds()
        if remaining is None:
            return
        self._sample_stop_task = asyncio.create_task(
            self._sample_auto_stop(max(0.0, remaining), stop_playback, on_round_end)
        )

    async def _sample_auto_stop(
        self,
        remaining_seconds: float,
        stop_playback: Callable[[], Awaitable[None]],
        on_round_end: Callable[[], Awaitable[None]] | None,
    ) -> None:
        """Stop the song after *remaining_seconds*; the round keeps running.

        The sibling of ``_intro_auto_stop``: same sleep, same flag-then-
        broadcast shape. The difference is that this one silences the speaker.
        """
        try:
            await asyncio.sleep(remaining_seconds)
            self.sample_stopped = True
            _LOGGER.info("Song sample ended after %.1fs", remaining_seconds)
            try:
                await stop_playback()
            except Exception as err:  # noqa: BLE001 — a failed stop must not kill the broadcast
                _LOGGER.warning("Sample stop failed: %s (#3152)", err)
            if on_round_end:
                await on_round_end()
        except asyncio.CancelledError:
            _LOGGER.debug("Sample auto-stop cancelled")
            raise

    # ------------------------------------------------------------------
    # Intro round preparation
    # ------------------------------------------------------------------

    def prepare_intro_round(
        self, song: dict[str, Any], hass: HomeAssistant | None
    ) -> bool:
        """Decide whether this round should be an intro round.

        Returns ``True`` if the round will defer playback for an intro
        splash screen (``will_defer_for_splash``).
        """
        self.is_intro_round = False
        self._intro_splash_pending = False
        self._intro_splash_deferred_song = None
        self.intro_stopped = False
        self._intro_round_start_time = None

        if not self.intro_mode_enabled:
            return False

        # Too early in the game
        if self.round < _INTRO_MIN_ROUND:
            return False

        # Song must be long enough
        duration_ms = song.get("duration_ms", 0)
        if duration_ms and duration_ms < _INTRO_MIN_DURATION_MS:
            return False

        # Determine eligibility based on gap since last intro
        self._rounds_since_intro += 1

        if self._rounds_since_intro >= _INTRO_FORCE_GAP:
            selected = True
        elif self._rounds_since_intro >= _INTRO_MIN_GAP:
            selected = random.random() < _INTRO_PROBABILITY
        else:
            selected = False

        if not selected:
            return False

        # This round is an intro round
        self.is_intro_round = True
        self._intro_splash_pending = True
        self._intro_splash_deferred_song = dict(song)
        self._rounds_since_intro = 0

        _LOGGER.info("Round %d selected as intro round", self.round + 1)
        return True

    # ------------------------------------------------------------------
    # Round metadata & initialization
    # ------------------------------------------------------------------

    def build_round_metadata(
        self,
        song: dict[str, Any],
        resolved_uri: str,
        will_defer_for_splash: bool,
        media_player_service: MediaPlayerProtocol | None,
        metadata_coro_factory: Callable[[], Any],
    ) -> dict[str, Any]:
        """Build the initial metadata dict used by ``initialize_round``.

        Args:
            song: Playlist song dict.
            resolved_uri: Provider-resolved URI for playback.
            will_defer_for_splash: True if playback is deferred for intro splash.
            media_player_service: Media player service (may be None).
            metadata_coro_factory: Zero-arg callable that *creates* the async
                album-art fetch coroutine. Invoked lazily — and only when the
                fetch is actually needed (``needs_fetch``). #1402 B2: taking a
                factory rather than an already-created coroutine avoids leaking
                an un-awaited coroutine on intro-splash-deferred rounds (or when
                no media player is configured), where ``metadata_coro`` is None.

        Returns:
            Metadata dict consumed by ``initialize_round``.

        """
        album_art = song.get("album_art", "/beatify/static/img/no-artwork.svg")
        needs_fetch = media_player_service is not None and not will_defer_for_splash
        return {
            "album_art": album_art,
            "metadata_pending": needs_fetch,
            # Only create the coroutine when it will be awaited (#1402 B2).
            "metadata_coro": metadata_coro_factory() if needs_fetch else None,
            "resolved_uri": resolved_uri,
        }

    def initialize_round(
        self,
        song: dict[str, Any],
        metadata: dict[str, Any],
        resolved_uri: str,
        will_defer_for_splash: bool,
        playlist_manager: PlaylistManager | None,
        challenge_manager: ChallengeManager | None,
        players: dict[str, PlayerSession],
        timer_countdown: Callable[[float], Awaitable[None]],
        on_round_end: Callable[[], Awaitable[None]] | None,
        extra_deadline_ms: int = 0,
    ) -> None:
        """Commit all round state for a new round.

        Increments round counter, sets current song, deadline, resets
        per-round player state, generates challenges, marks song as
        played, and starts timer/intro tasks.

        ``extra_deadline_ms`` shifts the deadline forward by that many
        milliseconds. Use this to compensate for TTS playback overhead
        (e.g. Google Home chime + announcement before music resumes) so
        the round timer only starts counting when music actually plays.
        """
        self.round += 1
        self.replacement_pending = False
        self.current_song = dict(song)
        self.song_stopped = False
        # #3152: a new round starts with its song audible.
        self._cancel_sample_timer()
        self.sample_stopped = False
        self.song_ended_in_round = False  # #4299
        # #2646: a new round is never born voided. The flag drives the "this
        # round does not count" card, and a stale True would put it on the
        # reveal of a perfectly good round.
        self.round_voided = False
        self.void_reason = None
        self._early_reveal = False
        self.metadata_pending = metadata.get("metadata_pending", False)
        self.round_analytics = None

        now = self._now()
        self.round_start_time = now
        self.deadline = (
            int(now * 1000) + int(self.round_duration * 1000) + extra_deadline_ms
        )

        # Reset per-round player state
        for player in players.values():
            player.reset_round()

        # Mark song as played in playlist
        if playlist_manager:
            playlist_manager.mark_played(resolved_uri)

        # Generate challenges for this round
        if challenge_manager:
            challenge_manager.init_round(song)

        # #2875: never leave an earlier round's timer running — a stale task
        # would fire end_round() into this round.
        self.cancel_timer()

        # Handle deferred intro splash vs normal timer start
        if will_defer_for_splash:
            # Playback deferred — timer starts on confirm_intro_splash
            _LOGGER.debug("Round %d deferred for intro splash", self.round)
        else:
            delay = (self.deadline - int(self._now() * 1000)) / 1000.0
            self._timer_task = asyncio.create_task(timer_countdown(delay))
            # #816: surface any silent task crash. Without this callback,
            # an unhandled exception inside `timer_countdown` (or anything
            # it awaits, e.g. end_round → scoring) leaves the task in
            # `done with exception` state but nobody calls `task.result()`,
            # so the round stays frozen on PLAYING with no log of what
            # went wrong. Now we always log the failure mode.
            self._timer_task.add_done_callback(_log_timer_task_failure)

            # Start intro auto-stop timer if this is an intro round
            if self.is_intro_round and on_round_end:
                self._intro_round_start_time = now
                self._intro_stop_task = asyncio.create_task(
                    self._intro_auto_stop(INTRO_DURATION_SECONDS, on_round_end)
                )

        # Start background metadata fetch
        self._cancel_metadata_task()
        metadata_coro = metadata.get("metadata_coro")
        if metadata_coro is not None:
            self._metadata_task = asyncio.create_task(metadata_coro)
            self._metadata_task.add_done_callback(self._on_metadata_task_done)

    # ------------------------------------------------------------------
    # Intro splash confirmation
    # ------------------------------------------------------------------

    async def confirm_intro_splash(
        self,
        play_deferred_song: Callable[[dict[str, Any]], Awaitable[bool]],
        on_round_end: Callable[[], Awaitable[None]] | None,
        timer_countdown: Callable[[float], Awaitable[None]] | None = None,
        is_playing: Callable[[], bool] | None = None,
    ) -> bool:
        """Handle admin confirmation of intro splash (Issue #292, #403).

        Plays the deferred song, starts the round timer and the intro
        auto-stop timer.

        #2875: ``is_playing`` reports whether the round is still in PLAYING
        once the song has started. If it is not (the round was ended or the
        game paused/stopped during the await), no new timer is armed.

        #3286: returns False when the deferred song failed to start. No timer
        is armed then and the caller must skip the round like any other
        unplayable song; otherwise the round would run in silence.
        """
        if not self._intro_splash_pending:
            _LOGGER.warning("confirm_intro_splash called but no splash pending")
            return True

        self._intro_splash_pending = False
        # #2543: this method stamps its own deadline below, so any deferral
        # taken out for the round-start announcements is consumed here. Left
        # standing it would make is_deadline_passed() report False for the rest
        # of the round, disabling the client-side round watchdog.
        self._deadline_deferred = False

        song = self._intro_splash_deferred_song
        started = True
        if song:
            # #2875: Music Assistant can take 4-25 s to confirm playback.
            # Until the deadline is re-stamped below, the placeholder from
            # initialize_round (t0 + round_duration) is long past if the host
            # sat on the splash, so hold is_deadline_passed() at False.
            self._intro_playback_pending = True
            try:
                started = await play_deferred_song(song)
            finally:
                self._intro_playback_pending = False

        if is_playing is not None and not is_playing():
            _LOGGER.debug(
                "Round %d left PLAYING while the intro song started; "
                "not arming a round timer",
                self.round,
            )
            return True

        if not started:
            _LOGGER.warning(
                "Round %d: intro song failed to start; no round timer (#3286)",
                self.round,
            )
            return False

        # Cancel any existing timers to prevent leaks on double-tap (#493)
        self.cancel_timer()
        self._cancel_intro_timer()

        # Recalculate deadline from now
        now = self._now()
        self.round_start_time = now
        self.deadline = int(now * 1000) + int(self.round_duration * 1000)
        self._intro_round_start_time = now

        delay = (self.deadline - int(now * 1000)) / 1000.0
        countdown = timer_countdown or self._timer_countdown
        self._timer_task = asyncio.create_task(countdown(delay))
        self._timer_task.add_done_callback(_log_timer_task_failure)

        # Start intro auto-stop
        self._intro_stop_task = asyncio.create_task(
            self._intro_auto_stop(INTRO_DURATION_SECONDS, on_round_end)
        )

        _LOGGER.info("Intro splash confirmed, round timer started")
        return True

    def song_never_started(self) -> bool:
        """Whether the running round's song has not been heard yet (#4192)."""
        return (
            self._intro_splash_pending
            or self._intro_playback_pending
            or self.replacement_pending
        )

    def abort_intro_round(self) -> None:
        """Roll back a round whose deferred intro song never started (#3286).

        Undoes what ``initialize_round`` committed for the round so the next
        song can take its number. The song stays marked as played.
        """
        self.cancel_timer()
        self._cancel_intro_timer()
        # #4027: screens keep the number while the next song loads.
        if self.round > 0:
            self.replacement_pending = True
        self.round = max(0, self.round - 1)
        self.is_intro_round = False
        self._intro_splash_pending = False
        self._intro_splash_deferred_song = None
        self._intro_round_start_time = None
        # #3293: the round is gone, so is its clock. The phase stays PLAYING
        # while the next song starts (up to a full Music Assistant timeout),
        # and the placeholder deadline stamped by initialize_round had long
        # passed: the server backstop then ended the previous round again and
        # revealed the song that never played. initialize_round stamps a fresh
        # one for the next song.
        self.deadline = None
