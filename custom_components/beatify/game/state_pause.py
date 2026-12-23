"""Pause / resume subsystem for :class:`GameState`.

Issue #1271 next-increment extraction (stacked on the round-lifecycle cut
:class:`~custom_components.beatify.game.state_lifecycle.RoundLifecycleMixin`):
the **pause / resume** cluster is pulled out of the ``game/state.py``
God-Object into this ``PauseResumeMixin``.

The cluster is the "freeze the game and thaw it back to where it was" pair: a
game pause (typically an admin disconnect, but also any server-side pause such
as ``media_player_error`` / ``no_songs_available``) snapshots the live phase,
stops the timers + media playback, and flips to ``PAUSED``; the resume restores
the snapshotted phase, restarts the round/intro timers against the *remaining*
deadline and resumes media playback. It is **behavior-preserving**: it carries
the exact same methods that previously lived on ``GameState``, so its public API
and every caller / test are unchanged.

* ``pause_game`` — the PLAYING/REVEAL→PAUSED gate. Stores the live phase in
  ``_previous_phase`` for the resume, records the ``pause_reason`` and (for any
  reason, #790) the disconnected admin's name so a later admin-WS drop stays
  recoverable, supersedes the unattended REVEAL auto-advance (#1012), and — only
  when pausing out of PLAYING — snapshots the time left in the round (#2883),
  cancels the round + intro timers (#23) and stops media playback before
  flipping to ``PAUSED`` through the single ``_set_phase`` chokepoint (#1273).
* ``resume_game`` — the PAUSED→(previous phase) restore. Re-stamps the deadline
  as ``now + time left at pause`` (#2883: the pause does not count against the
  round), restarts the round timer from it (and the #416/#496 intro-stop timer
  against actual playing time) and resumes media playback when resuming to
  PLAYING; if the round had no time left when it was paused it restores the
  phase and ends the round immediately. The phase write always routes through
  ``_set_phase(restore=True)`` so a resume-to-REVEAL does **not** re-stamp
  ``reveal_started_at`` (the auto-advance countdown must not restart, #1273).

Why the cut stops here: the ``_set_phase`` transition chokepoint (#1273) stays
on ``GameState`` — pause/resume only *call* it. ``_timer_countdown``,
``_cancel_auto_advance``, ``cancel_timer`` and ``end_round`` stay on
``GameState`` too (the round-end / REVEAL path); this mixin references them via
``self`` and moves none of them.

The mixin relies on attributes / methods the host class owns and that live on
``self`` at runtime:

* ``self.phase`` / ``self._set_phase`` — phase read + the single transition
  chokepoint (``restore=True`` resume write); stays on ``GameState``.
* ``self._previous_phase`` / ``self.pause_reason`` /
  ``self.disconnected_admin_name`` — the pause snapshot, initialised in
  ``create_game`` and owned by ``GameState``; read/written across the pair.
* ``self.players`` — the admin-name capture loop in ``pause_game``.
* ``self._cancel_auto_advance`` / ``self.cancel_timer`` — supersede the pending
  REVEAL auto-advance and the round timer on pause; stay on ``GameState``.
* ``self._timer_countdown`` / ``self.end_round`` — round-end callbacks the
  resume restarts / triggers; stay on ``GameState`` (REVEAL coupling).
* ``self._round_manager`` — the :class:`RoundManager` whose intro timer is
  cancelled on pause and whose round/intro timer tasks are restarted on resume.
* ``self._media_player_service`` — playback stop on pause / play on resume.
* ``self.deadline`` / ``self.current_song`` / ``self.is_intro_round`` /
  ``self.intro_stopped`` / ``self._now`` — round state read across the resume
  timer-restore math.

It carries no state of its own. ``GamePhase`` is imported lazily inside the
methods that need it (``# noqa: PLC0415``) to avoid a top-level circular import
back into ``state.py``; ``_log_timer_task_failure`` is likewise imported lazily
inside ``resume_game`` (matching the original).
"""

from __future__ import annotations

import asyncio
import logging

from custom_components.beatify.const import INTRO_DURATION_SECONDS

from .state_contract import GameStateBase

_LOGGER = logging.getLogger(__name__)


class PauseResumeMixin(GameStateBase):
    """Pause / resume behavior for :class:`GameState`.

    Carries the PLAYING/REVEAL→PAUSED pause gate plus the PAUSED→(previous
    phase) resume restore (#1271 extraction). See the module docstring for the
    full attribute / method contract this mixin expects on ``self`` at runtime.
    """

    async def pause_game(self, reason: str) -> bool:
        """
        Pause the game (typically due to admin disconnect).

        Args:
            reason: Pause reason code (e.g., "admin_disconnected")

        Returns:
            True if successfully paused, False if already paused/ended

        """
        from .state import GamePhase  # noqa: PLC0415 — avoid circular import

        if self.phase == GamePhase.PAUSED:
            return False  # Already paused
        if self.phase == GamePhase.END:
            return False  # Can't pause ended game

        # Store current phase for resume
        self._previous_phase = self.phase
        self.pause_reason = reason

        # Store admin name for rejoin verification (Story 7-2). #790: capture
        # this for ANY pause reason, not just "admin_disconnected" — when the
        # pause is triggered server-side (media_player_error, no_songs_available)
        # the admin's WS may still be open, but if it later drops they need a
        # path back. Without this, ws_handlers.py:113 rejects all admin claims
        # during non-LOBBY phases and the game becomes unrecoverable.
        for player in self.players.values():
            if player.is_admin:
                self.disconnected_admin_name = player.name
                break

        # #1371: snapshot the open title/artist vote window BEFORE cancelling.
        # _cancel_auto_advance() cancels the vote-window task, whose
        # CancelledError handler async-resets _title_artist_voting_open /
        # _title_artist_vote_deadline before resume_game() runs — so resume
        # cannot trust the live flags. Capture them here so a resume-to-REVEAL
        # can re-arm the window (or finalize it if its deadline elapsed).
        self._paused_vote_open = self._title_artist_voting_open
        self._paused_vote_deadline = self._title_artist_vote_deadline

        # #1012: a pause stops the unattended REVEAL auto-advance too.
        self._cancel_auto_advance()

        was_playing = self.phase == GamePhase.PLAYING

        # #2883: freeze the round clock. Cancelling the timer task alone left
        # ``deadline`` running, so a pause longer than the time left ended the
        # round on resume and scored everyone who had not guessed as missed.
        self._paused_round_remaining_ms = None
        self._paused_at = None
        self._paused_clock_unstarted = False
        if was_playing:
            self._snapshot_round_clock()

        # #1402 B2: flip to PAUSED BEFORE the media stop() await below.
        # The stop() await is the only suspension point inside pause_game; if
        # the phase were still PLAYING across it, a concurrent early-reveal
        # (end_round / _trigger_early_reveal) could run to completion during the
        # await — flipping PLAYING->REVEAL — and then pause_game would resume and
        # stamp PAUSED, leaving _previous_phase=PLAYING while the round had in
        # fact already revealed. resume_game would then restore PLAYING and
        # restart the round timer on an already-revealed round (corrupt pause
        # snapshot). _previous_phase is snapshotted above (pre-flip), so the
        # resume target stays correct; flipping here first means any early-reveal
        # that runs during stop() sees phase=PAUSED and its `phase != PLAYING`
        # guard makes it a no-op. _set_phase is synchronous (no await), so this
        # flip + snapshot is atomic relative to the stop() suspension.
        # (clears reveal_started_at + notifies, #1273)
        self._set_phase(GamePhase.PAUSED)

        # Stop timer + media if we were PLAYING when the pause arrived.
        if was_playing:
            self.cancel_timer()
            # Issue #23: Cancel intro timer if running
            self._round_manager._cancel_intro_timer()
            # #3152: and the sample stop; resume_game re-arms what is left.
            self._round_manager._cancel_sample_timer()
            # Stop media playback
            # #2886: not while confirm_intro_splash is still waiting for the
            # intro song to start. A media_stop that reaches Music Assistant
            # before the stream is up either gets ignored (the intro then
            # plays through the pause) or kills the start (the round after
            # resume runs in silence). confirm_intro_splash stops the song
            # itself once the start has settled, and resume_game restarts it.
            if self._media_player_service and not self._paused_clock_unstarted:
                await self._media_player_service.stop()

        # #4058: the pause after abandoned starts. Music Assistant may still
        # deliver one of them seconds later, and no other watcher is armed.
        if reason == "media_player_error" and self._media_player_service:
            service = self._media_player_service
            try:
                await service.silence_late_starts()
                if self.phase != GamePhase.PAUSED:  # resumed during the await
                    service.end_late_start_watch()
            except Exception as err:  # noqa: BLE001 — must never break the pause
                _LOGGER.warning("Late-start watch on pause failed: %s (#4058)", err)

        _LOGGER.info("Game paused: %s", reason)

        return True

    async def resume_game(self) -> bool:
        """
        Resume game from PAUSED state.

        Returns:
            True if successfully resumed, False if not paused

        """
        from .state import GamePhase  # noqa: PLC0415 — avoid circular import

        if self.phase != GamePhase.PAUSED:
            return False
        if self._previous_phase is None:
            _LOGGER.error("Cannot resume: no previous phase stored")
            return False

        previous = self._previous_phase

        # #4058: the game is running again, drop the silence watch of the pause.
        if self._media_player_service:
            self._media_player_service.end_late_start_watch()

        # #2883: consume the round-clock snapshot on every resume path.
        remaining_snapshot = self._paused_round_remaining_ms
        paused_at = self._paused_at
        clock_unstarted = self._paused_clock_unstarted
        self._paused_round_remaining_ms = None
        self._paused_at = None
        self._paused_clock_unstarted = False

        # #1699: a round paused while its intro splash was still pending has NOT
        # started its round timer or begun playback — initialize_round flips to
        # PLAYING and stamps a placeholder deadline but defers BOTH the timer and
        # the play() to confirm_intro_splash. The generic resume path below sees
        # previous==PLAYING with a truthy deadline and would (a) start the round
        # timer and (b) call play() — un-pausing whatever was last on the speaker
        # rather than the deferred song, and counting down a round the host never
        # confirmed. So short-circuit here: restore the PLAYING phase but leave
        # the round waiting for confirm_intro_splash to start the timer + play
        # the deferred song.
        if self.intro_splash_pending:
            self._set_phase(previous, restore=True)
            self.pause_reason = None
            self.disconnected_admin_name = None
            self._previous_phase = None
            _LOGGER.info(
                "Game resumed to phase %s — intro splash still pending, timer "
                "and playback deferred to confirm_intro_splash",
                previous.value,
            )
            return True

        # #2886: the pause fell into the window where confirm_intro_splash was
        # still waiting for the intro song to start. That round has not had
        # its song yet: confirm_intro_splash stopped it right after the start
        # (or the start failed), so a bare play() would either do nothing (MA
        # ignores it while the song is still playing) or resume nothing.
        if clock_unstarted and previous == GamePhase.PLAYING:
            self._restamp_round_clock(
                self._now(),
                paused_at,
                int(self._round_manager.round_duration * 1000),
                True,
            )
            self._set_phase(previous, restore=True)
            self.pause_reason = None
            self.disconnected_admin_name = None
            self._previous_phase = None
            if self._round_manager._intro_playback_pending:
                # Resumed before the start settled: the pending
                # confirm_intro_splash sees PLAYING again and arms the round
                # itself, so there is nothing to start here.
                _LOGGER.info(
                    "Game resumed while the intro song is still starting; "
                    "confirm_intro_splash will start the round"
                )
                return True
            # Hand the round back to confirm_intro_splash, which plays the
            # deferred song from the start and arms the round clock and the
            # intro auto-stop once it is audible, same as the first time.
            _LOGGER.info("Game resumed; restarting the intro song from the start")
            self._round_manager._intro_splash_pending = True
            await self.confirm_intro_splash()
            return True

        # Restart timer if resuming to PLAYING and the round has time left.
        # #2883: the time left is the snapshot taken at pause, not
        # ``deadline - now`` — the pause does not count against the round.
        if previous == GamePhase.PLAYING and (
            remaining_snapshot is not None or self.deadline
        ):
            now = self._now()
            now_ms = int(now * 1000)
            if remaining_snapshot is not None:
                remaining_ms = remaining_snapshot
                if remaining_ms > 0:
                    self._restamp_round_clock(
                        now, paused_at, remaining_ms, clock_unstarted
                    )
            else:
                # No snapshot (the phase was set to PAUSED without going
                # through pause_game): fall back to the wall-clock deadline.
                remaining_ms = (self.deadline or 0) - now_ms

            if remaining_ms > 0:
                remaining_seconds = remaining_ms / 1000.0
                # Local import to avoid module-level cycle.
                from custom_components.beatify.game.round_manager import (  # noqa: PLC0415
                    _log_timer_task_failure,
                )

                self._round_manager._timer_task = asyncio.create_task(
                    self._timer_countdown(remaining_seconds)
                )
                self._round_manager._timer_task.add_done_callback(
                    _log_timer_task_failure
                )
                _LOGGER.info("Timer restarted with %.1fs remaining", remaining_seconds)

                # Issue #416: Restart intro stop timer if this was an intro round
                # Issue #496: Use actual playing time (excludes pause duration)
                if (
                    self.is_intro_round
                    and not self.intro_stopped
                    and self._round_manager._intro_round_start_time is not None
                ):
                    elapsed_intro = (
                        self._round_manager.round_duration - remaining_seconds
                    )
                    remaining_intro = INTRO_DURATION_SECONDS - elapsed_intro
                    if remaining_intro > 0:
                        self._round_manager._intro_stop_task = asyncio.create_task(
                            self._round_manager._intro_auto_stop(
                                remaining_intro, self._on_round_end
                            )
                        )
                        _LOGGER.info(
                            "Intro stop timer restarted with %.1fs remaining",
                            remaining_intro,
                        )

                # #3152: a round with a song sample resumes only what is left
                # of it. Once the sample has run out the round goes on in
                # silence, exactly as it did before the pause.
                sample_left = self._round_manager.sample_remaining_seconds()
                if sample_left is not None and sample_left <= 0:
                    self._round_manager.sample_stopped = True
                sample_over = self._round_manager.sample_stopped
                if not sample_over:
                    self._arm_sample_stop()

                # Resume media playback if it was stopped
                if sample_over:
                    _LOGGER.info("Song sample already over; resuming in silence")
                elif self._media_player_service and self.current_song:
                    await self._media_player_service.play()
                    _LOGGER.info("Media playback resumed")
            else:
                # No time left: the round's clock had already run out when
                # the pause arrived (#2883: a long pause alone no longer gets
                # here) — end the round immediately.
                # #1273: resume *restores* a saved phase rather than making a
                # forward transition, so it routes through _set_phase with
                # restore=True — that writes the phase + notifies but leaves
                # reveal_started_at untouched, so a resume-to-REVEAL does NOT
                # re-stamp it (the auto-advance countdown must not restart).
                _LOGGER.info("Timer expired during pause, ending round")
                self._set_phase(previous, restore=True)
                self.pause_reason = None
                self.disconnected_admin_name = None
                self._previous_phase = None
                await self.end_round()
                return True

        # Restore previous phase via _set_phase(restore=True) — see the
        # timer-expired branch above and the _set_phase ``restore`` docstring:
        # a resume must not re-stamp reveal_started_at on a resume-to-REVEAL.
        self._set_phase(previous, restore=True)
        self.pause_reason = None
        self.disconnected_admin_name = None
        self._previous_phase = None

        # #1371: a resume-to-REVEAL must re-arm the REVEAL task that pause_game()
        # cancelled — otherwise the auto-advance / idle-halt / title-artist
        # vote-window silently never fires and the game stalls on REVEAL forever
        # (the very admin-disconnect pause unattended mode is meant to survive).
        # The phase is now REVEAL again, so the re-armed tasks' phase-checks pass.
        if previous == GamePhase.REVEAL:
            await self._rearm_reveal_after_resume()

        _LOGGER.info("Game resumed to phase: %s", previous.value)

        return True

    def _snapshot_round_clock(self) -> None:
        """Record how much of the round is left at the moment of a pause (#2883).

        Skipped while an intro splash is still pending: that round has not
        started its clock at all and ``resume_game`` hands it back to
        ``confirm_intro_splash`` untouched (#1699).

        While ``confirm_intro_splash`` is awaiting the deferred song
        (``_intro_playback_pending``, #2875) the deadline is still the
        placeholder from ``initialize_round``; the round clock starts only once
        the song plays. A pause in that window therefore freezes a full round.
        """
        rm = self._round_manager
        if rm._intro_splash_pending:
            return
        now = self._now()
        if rm._intro_playback_pending:
            self._paused_round_remaining_ms = int(rm.round_duration * 1000)
            self._paused_clock_unstarted = True
        elif self.deadline is not None:
            self._paused_round_remaining_ms = max(0, self.deadline - int(now * 1000))
        else:
            return
        self._paused_at = now

    def _restamp_round_clock(
        self,
        now: float,
        paused_at: float | None,
        remaining_ms: int,
        clock_unstarted: bool,  # noqa: FBT001
    ) -> None:
        """Move the round's clock past the pause on resume (#2883).

        ``deadline`` becomes ``now + remaining``, which the state broadcast after
        the resume carries to the clients' countdown and the ``round_timeout``
        watchdog. The round's start stamps move by the length of the pause, and
        so do the submission times of guesses banked before it, so the speed
        bonus and the intro cutoff measure playing time, not wall time.
        """
        rm = self._round_manager
        self.deadline = int(now * 1000) + remaining_ms
        if clock_unstarted:
            # The pause fell into the intro-playback window (#2875): the round
            # clock never started, so it starts now.
            rm.round_start_time = now
            if self.is_intro_round:
                rm._intro_round_start_time = now
            return
        if paused_at is None:
            return
        shift = now - paused_at
        if shift <= 0:
            return
        if rm.round_start_time is not None:
            rm.round_start_time += shift
        if rm._intro_round_start_time is not None:
            rm._intro_round_start_time += shift
        for player in self.players.values():
            if player.submitted and player.submission_time is not None:
                player.submission_time += shift

    async def _rearm_reveal_after_resume(self) -> None:
        """Re-arm the REVEAL task cancelled by the pause (#1371).

        ``pause_game`` cancels whichever REVEAL task was running
        (``_reveal_auto_advance`` / ``_reveal_idle_halt`` / the title-artist
        ``_title_artist_vote_window``). ``resume_game`` restores the REVEAL
        phase but, before this, never rescheduled any of them — so the
        auto-advance died and an open vote window stayed ``voting_open`` with an
        elapsed deadline, rendering a 0s window forever and never scoring.

        Using the pause snapshot (``_paused_vote_*`` — the live flags are
        unreliable, see ``pause_game``):

        * **Vote window was open:** if its deadline still has time left, respawn
          ``_title_artist_vote_window`` with the *remaining* seconds (restoring
          ``voting_open`` + a fresh deadline); if it already elapsed during the
          pause, finalize the window now (resolve near-misses + score).
        * **No vote window:** re-arm the song-end auto-advance / idle-halt.
        """
        from custom_components.beatify.game.round_manager import (  # noqa: PLC0415
            _log_timer_task_failure,
        )

        # Consume the snapshot regardless of branch.
        paused_vote_open = self._paused_vote_open
        paused_vote_deadline = self._paused_vote_deadline
        self._paused_vote_open = False
        self._paused_vote_deadline = None

        if paused_vote_open:
            remaining = (
                (paused_vote_deadline - self._now())
                if paused_vote_deadline is not None
                else 0.0
            )
            if remaining > 0:
                # Window still has time — re-open it for the remaining seconds.
                self._title_artist_voting_open = True
                self._title_artist_vote_deadline = self._now() + remaining
                self._cancel_auto_advance()
                self._auto_advance_task = asyncio.create_task(
                    self._title_artist_vote_window(remaining)
                )
                self._auto_advance_task.add_done_callback(_log_timer_task_failure)
                _LOGGER.info(
                    "Vote window re-armed with %.1fs remaining after resume",
                    remaining,
                )
            else:
                # Deadline elapsed during the pause — finalize now (resolve
                # near-misses + run the deferred scoring pass). _finalize is
                # guarded by _title_artist_voting_open, so restore it first.
                self._title_artist_voting_open = True
                self._title_artist_vote_deadline = paused_vote_deadline
                _LOGGER.info(
                    "Vote window deadline elapsed during pause — finalizing on resume"
                )
                await self._finalize_title_artist_window()
                # #2575: finalizing scores the round but arms nothing. The vote
                # window had taken over the _auto_advance_task slot, so REVEAL is
                # left with no song-end advance and no idle-halt — the game holds
                # until the host taps Next by hand.
                #
                # The regular window already re-arms after finalizing
                # (state_vote_window.py, #1755); the resume path never got the
                # same follow-up. Same guard as there: only while still in
                # REVEAL, since finalizing can end the game.
                from .state import GamePhase  # noqa: PLC0415 — avoid circular import

                if self.phase == GamePhase.REVEAL:
                    self._schedule_song_end_auto_advance()
                    _LOGGER.info(
                        "REVEAL auto-advance re-armed after an elapsed vote window"
                    )
            return

        # No vote window was open — re-arm the song-end auto-advance / idle-halt.
        self._cancel_auto_advance()
        self._schedule_song_end_auto_advance()
        _LOGGER.info("REVEAL auto-advance re-armed after resume")
