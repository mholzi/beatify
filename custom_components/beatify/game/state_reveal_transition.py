"""Round-timer & REVEAL/terminal-transition subsystem for :class:`GameState`.

Issue #1271 next-increment extraction (off ``main``): the **round-timer +
REVEAL/terminal-transition** cluster is pulled out of the ``game/state.py``
God-Object into this ``RevealTransitionMixin``.

The cluster is the forward-flow machinery that carries a round from "all
guesses in / timer expired" through the REVEAL phase to the terminal END
phase. It is **behavior-preserving**: it carries the exact same methods that
previously lived on ``GameState``, so its public API and every caller / test
are unchanged.

* ``check_all_guesses_complete`` — the early-reveal gate: ``True`` once every
  connected player has submitted all guesses required by the active modes
  (year, artist challenge, movie quiz, title/artist), the predicate
  ``trigger_early_reveal_if_complete`` checks before short-circuiting the round
  timer.
* ``_trigger_early_reveal`` — short-circuit the round timer when all guesses are
  in (Story 20.9): under ``_score_lock`` it re-checks the phase, cancels the
  timer, sets the early-reveal flag and calls ``_end_round_unlocked``.
* ``trigger_early_reveal_if_complete`` — the public WebSocket-side entry point
  that fires the early reveal only while PLAYING and all guesses are complete.
* ``_timer_countdown`` — the round timer task: wraps
  ``RoundManager._timer_countdown`` with the phase-aware end-of-round call,
  announcing time-up (#471) and ending the round only if still PLAYING. Clears
  the RoundManager timer-task handle BEFORE ``end_round`` (#1029) so the
  subsequent ``cancel_timer`` cannot self-cancel the running task mid-REVEAL.
* ``cancel_timer`` — cancel the round timer (delegates to ``RoundManager``).
* ``force_end_round_if_overdue`` — the server-side backstop (#1865): ends a
  round whose deadline has passed by more than the grace period while the
  phase is still PLAYING. Driven by a periodic tick in ``__init__.py``, so it
  does not depend on the per-round timer task surviving, and unlike the client
  watchdog it does not depend on a browser being open.
* ``_transition_to_reveal`` — REVEAL phase 4 (#1272): fire the combined REVEAL
  announcement BEFORE the visible state change (audio leads), then flip the
  phase to REVEAL through the ``_set_phase`` chokepoint (which stamps
  ``reveal_started_at`` and notifies observers). It no longer touches the
  reaction state — #2562 replaced the per-phase reaction budget with a
  time-based throttle that survives the phase change on purpose.
* ``_apply_reveal_lights`` — REVEAL phase 6 (#1272): set the REVEAL party-light
  phase, then flash gold (exact) or green (within one year) on the event.
* ``confirm_intro_splash`` — admin confirmation of the intro splash (#292/#403);
  delegates to ``RoundManager`` with the deferred-song / round-end / timer hooks.
* ``is_deadline_passed`` — whether the round deadline has elapsed (delegates to
  ``RoundManager``).
* ``advance_to_end`` — the terminal transition (#321): cancel timers + the #1012
  auto-advance, flip the phase to END through ``_set_phase`` (clearing
  ``reveal_started_at`` and notifying), start the party-light celebration, and
  announce the winner + podium.

Why the cut stops here: ``_score_all_players``, ``_end_round_unlocked``,
``_schedule_reveal_advance`` and the ``_set_phase`` transition chokepoint
(#1273) — the round-end / phase SSOT — stay on ``GameState``. This mixin owns
only the timer task and the REVEAL/terminal *transition* helpers, all of which
the round-end orchestrator (which stays on ``GameState``) calls via ``self``.

The mixin relies on attributes / methods the host class owns and that live on
``self`` at runtime:

* ``self.phase`` — the PLAYING / REVEAL re-checks; the phase SSOT stays on
  ``GameState``.
* ``self._set_phase`` — the transition chokepoint (#1273) the REVEAL / END
  flips go through; stays on ``GameState``.
* ``self._score_lock`` — the round-end mutex the early-reveal path acquires.
* ``self._end_round_unlocked`` — the round-end orchestrator the early-reveal
  path drives (the caller holds ``_score_lock``); stays on ``GameState``.
* ``self._round_manager`` — the timer / deadline / intro-splash delegate.
* ``self.players`` / ``self.all_submitted`` — the guess-completeness checks.
* ``self.artist_challenge`` / ``self.movie_challenge`` /
  ``self.title_artist_challenge`` and their ``*_enabled`` / ``title_artist_mode``
  flags — the per-mode guess gates.
* ``self._announce_reveal`` / ``self.announce_time_up`` / ``self.announce_winner``
  / ``self.announce_podium`` — the TTS hooks (live on ``TtsAnnouncerMixin``).
* ``self._lights_set_phase`` / ``self._lights_flash`` / ``self._party_lights`` /
  ``self.disable_party_lights`` — the party-light hooks (live on
  ``MediaControlMixin``).
* ``self.stop_media`` — the #2605 terminal stop in ``advance_to_end`` (also
  lives on ``MediaControlMixin``), and ``self.silence_late_starts`` — the
  #3638 post-game silence watch armed right after it.
* ``self._cancel_auto_advance`` — the #1012 REVEAL auto-advance cancel hook
  (lives on ``RevealAutoAdvanceMixin``).
* ``self.end_round`` / ``self.play_deferred_song`` / ``self._on_round_end`` —
  the round-end + deferred-playback callbacks the timer / intro-splash paths use.

It carries no state of its own. ``GamePhase`` is imported lazily inside the
methods that need it (``# noqa: PLC0415``) to avoid a top-level circular import
back into ``state.py``.
"""

from __future__ import annotations

import asyncio
import logging

from ..const import ROUND_OVERDUE_GRACE_SECONDS
from .state_contract import GameStateBase

_LOGGER = logging.getLogger(__name__)

# #4299: how often a "♪ Song" round asks the speaker whether the song ended.
# The same two seconds the reveal's song-end poll uses.
_SONG_ROUND_POLL_SECONDS = 2.0


class RevealTransitionMixin(GameStateBase):
    """Round-timer & REVEAL/terminal-transition behavior for :class:`GameState`.

    Carries the early-reveal gate, the round-timer task, the REVEAL transition
    helpers and the terminal ``advance_to_end`` (#1271 extraction). See the
    module docstring for the full attribute / method contract this mixin
    expects on ``self`` at runtime.
    """

    def check_all_guesses_complete(self) -> bool:
        """
        Check if all connected players have submitted all required guesses (Story 20.9).

        For early reveal: checks year guesses, and if artist challenge is active,
        also checks artist guesses.

        Returns:
            True if all connected players have completed all required guesses

        """
        # Race mode ends the round the moment BOTH the title and the artist have
        # been solved (by anyone) — not when every player has submitted. Players
        # keep guessing until then, so they are never marked ``submitted`` and
        # the all_submitted() gate below would never fire. Check this first.
        if self.title_artist_race_mode and self.title_artist_challenge:
            return self.race_complete()

        # First check year guesses using existing method
        # Note: all_submitted() already returns False for zero connected players
        if not self.all_submitted():
            return False

        # If artist challenge enabled and active, check artist guesses
        # Skip check if challenge already has a winner (buttons disabled for others)
        # or if no one has guessed yet (don't block early reveal for ignored challenges)
        if self.artist_challenge_enabled and self.artist_challenge:
            has_winner = getattr(self.artist_challenge, "winner", None) is not None
            anyone_guessed = any(p.has_artist_guess for p in self._active_guessers())
            if not has_winner and anyone_guessed:
                for player in self._bonus_guessers():
                    if not player.has_artist_guess:
                        return False

        # Issue #28: If movie quiz enabled and active, check movie guesses
        # Skip check if challenge already has correct guesses or no one interacted
        if self.movie_quiz_enabled and self.movie_challenge:
            has_correct = len(self.movie_challenge.correct_guesses) > 0
            anyone_guessed = any(p.has_movie_guess for p in self._active_guessers())
            if not has_correct and anyone_guessed:
                for player in self._bonus_guessers():
                    if not player.has_movie_guess:
                        return False

        # #1180: In Title & Artist mode, wait for every active player to submit
        # their title/artist guess before auto-advancing. This mode replaces the
        # year guess, so there is no "winner" short-circuit — each player guesses
        # independently and we hold PLAYING until all are in.
        if self.title_artist_mode and self.title_artist_challenge:
            for player in self._active_guessers():
                if not player.has_title_artist_guess:
                    return False

        return True

    def _active_guessers(self) -> list:
        """Players whose guess the early reveal is allowed to wait for (#2545).

        ``all_submitted()`` has excluded out-of-play players since #827/#2578,
        but the follow-up loops below used to filter only ``is_active`` and
        ``eliminated``. A finale-playoff spectator is not eliminated, so their
        missing challenge guess could hold the room until the timer expired.
        """
        return [p for p in self.players.values() if p.is_active and not p.out_of_play]

    def _bonus_guessers(self) -> list:
        """Players the artist / movie bonus wait still holds the round for (#3016).

        A player who stole an answer has handed in their round: the steal
        copies someone else's year and marks them submitted. They see the
        same "done" state as everyone else, so nothing tells them a bonus
        tile is still owed. When the player they stole from had tapped a
        wrong artist or movie, the wait below then held the round open for a
        guess the stealer did not know was expected, and the reveal never
        came until the timer ran out or the host stepped in.

        The stealer can still tap a bonus tile until the reveal; the round
        just no longer waits for them to do so.
        """
        return [p for p in self._active_guessers() if not p.stole_from]

    async def _trigger_early_reveal(self) -> None:
        """
        Trigger early transition to reveal when all guesses are in (Story 20.9).

        Cancels timer, sets early_reveal flag, and calls end_round.
        Uses _score_lock to prevent concurrent invocations from racing
        when multiple players submit simultaneously (AF2-013).

        """
        from .state import GamePhase  # noqa: PLC0415 — avoid circular import

        async with self._score_lock:
            # Re-check phase under lock — another coroutine may have already
            # transitioned to REVEAL between our caller's check and acquiring
            # the lock.
            if self.phase != GamePhase.PLAYING:
                _LOGGER.debug(
                    "Early reveal skipped — phase already %s", self.phase.value
                )
                return
            # #4192: guesses on a song nobody has heard do not end the round.
            if self._round_manager.song_never_started():
                _LOGGER.debug("Early reveal skipped — song not started (#4192)")
                return

            _LOGGER.info(
                "All guesses complete - triggering early reveal (phase=%s, callback=%s)",
                self.phase.value,
                self._on_round_end is not None,
            )
            self.cancel_timer()
            self._round_manager._early_reveal = True
            await self._end_round_unlocked()
            _LOGGER.info("Early reveal complete - phase now %s", self.phase.value)

    async def trigger_early_reveal_if_complete(self) -> None:
        """Trigger early reveal if the round is playing and all guesses are in."""
        from .state import GamePhase  # noqa: PLC0415 — avoid circular import

        if self.phase == GamePhase.PLAYING and self.check_all_guesses_complete():
            await self._trigger_early_reveal()

    async def _timer_countdown(self, delay_seconds: float) -> None:
        """Wait for round to end, then trigger reveal.

        Wraps RoundManager._timer_countdown with phase-aware end_round call.
        """
        from .state import GamePhase  # noqa: PLC0415 — avoid circular import

        try:
            if self._round_manager.song_timer:
                await self._song_round_countdown(delay_seconds)
            else:
                await self._round_manager._timer_countdown(delay_seconds)
            # #1029: release the timer-task handle BEFORE invoking end_round.
            # end_round → _end_round_unlocked calls self.cancel_timer(), which
            # would cancel `_timer_task` — and `_timer_task` IS the currently
            # running task. A self-cancel schedules CancelledError on the next
            # real yield, interrupting the REVEAL broadcast (and historically
            # the phase transition itself before fake-await chains masked it).
            # _log_timer_task_failure treats cancellations as silent, so the
            # round froze on PLAYING with no diagnostic. Clearing the handle
            # here makes the subsequent cancel_timer() a no-op for this task.
            self._round_manager._timer_task = None
            # Timer completed normally — check phase and end round
            if self.phase == GamePhase.PLAYING:
                # #471 Phase 1: announce time-up only when timer ran to zero
                # (not on early-reveal). Done before end_round so the audio
                # leads the REVEAL transition.
                # #4299: a "♪ Song" round has no clock to run out.
                if not self._round_manager.song_timer:
                    await self.announce_time_up()
                await self.end_round()
            else:
                _LOGGER.debug(
                    "Timer expired but phase already changed to %s", self.phase
                )
        except asyncio.CancelledError:
            _LOGGER.debug("Timer task cancelled")
            raise

    def _song_round_song_ended(self) -> bool:
        """True once the song of a "♪ Song" round has played out (#4299).

        Reuses the reveal's song-end poll (``_song_finished``), with the same
        guards: a speaker never seen playing this round says nothing (#3850),
        and the host's "stop song" is not a song end (#2690). An intro round
        is a normal 15-second countdown round, so ``song_timer`` is False there
        and this poll never runs.
        """
        rm = self._round_manager
        if not rm.song_timer or rm.sample_stopped or rm.is_intro_round:
            return False
        if not self._note_audio_seen():
            return False
        return self._song_finished()

    async def _song_round_countdown(self, delay_seconds: float) -> None:
        """Wait out a "♪ Song" round: until the song ends or the cap (#4299).

        There is no countdown. All answers in ends the round through the
        early reveal, which cancels this task; the host can end it with
        "Next". Otherwise it ends when the song ends, and after
        ``delay_seconds`` (the ``SONG_ROUND_CAP_SECONDS`` deadline) when the
        song end cannot be detected.
        """
        elapsed = 0.0
        while elapsed < delay_seconds:
            step = min(_SONG_ROUND_POLL_SECONDS, delay_seconds - elapsed)
            await asyncio.sleep(step)
            elapsed += step
            if self._song_round_song_ended():
                self._round_manager.song_ended_in_round = True
                _LOGGER.info(
                    "Song round %s: the song ended after %.0fs — ending the "
                    "round (#4299)",
                    self._round_manager.round,
                    elapsed,
                )
                # #4340: a queue with autoplay is already on the next track.
                await self._stop_unrelated_track()
                return

    async def force_end_round_if_overdue(self) -> bool:
        """End a round the round-timer task failed to end (#1865).

        The round timer is a single ``asyncio`` task that sleeps to the
        deadline and then calls ``end_round``. Everything downstream of that
        sleep is a way for the round to never end: the task can be cancelled,
        it can raise, or it can block in ``announce_time_up`` waiting on a TTS
        service call. Until now the only thing that noticed was the countdown
        running in a player's browser (``handle_round_timeout``) — so a host
        who locked their phone, or a TV-only setup, sat on PLAYING forever.

        This is the same nudge, driven from the server instead. It is called
        from a periodic tick that is not owned by the round, so it survives
        the round's own task dying. It does *not* make the round immune to a
        blocked event loop — nothing in-process can — but a loop that stalls
        and recovers now gets the round moved on by the next tick rather than
        needing an open client.

        ``end_round`` is idempotent, so racing the real timer is harmless: the
        loser no-ops once the phase has moved on.

        Returns:
            True if this call ended the round, False if there was nothing to do.

        """
        from .state import GamePhase  # noqa: PLC0415 — avoid circular import

        if self.phase != GamePhase.PLAYING:
            return False
        # Also covers the intro-splash case: while a splash is pending the
        # deadline is only a placeholder and this reports not-passed (#1699).
        if not self._round_manager.is_deadline_passed():
            return False

        deadline = self._round_manager.deadline
        if deadline is None:
            return False
        overdue = (int(self._round_manager._now() * 1000) - deadline) / 1000.0
        # The grace period keeps this a backstop rather than a competitor: the
        # timer task firing a few hundred milliseconds late is normal, and
        # ending the round from here first would only add a second code path
        # to debug for a round that was about to end correctly anyway.
        if overdue < ROUND_OVERDUE_GRACE_SECONDS:
            return False

        _LOGGER.warning(
            "Round %d still PLAYING %.1fs past its deadline — server backstop "
            "forcing end_round (the round timer task did not fire)",
            self.round,
            overdue,
        )
        # No broadcast follows: end_round already fires `_on_round_end` (and
        # swallows its errors) on the way out. The client watchdog calls
        # `handler.broadcast_state()` on top of it, which is a second push of
        # the same state — not copied here.
        await self.end_round()
        return True

    async def _transition_to_reveal(self, correct_year: int | None) -> None:
        """Announce the reveal and flip the phase to REVEAL (#1272).

        Fires the combined REVEAL announcement (before the visible state
        change so audio leads), clears per-phase reactions, sets phase +
        reveal_started_at, and notifies state callbacks. Caller holds
        _score_lock.
        """
        from .state import GamePhase  # noqa: PLC0415 — avoid circular import

        # The per-round REVEAL announcements (correct answer, accuracy,
        # streaks, bets, steal unlocks, standings) collected into ONE
        # combined utterance — see _announce_reveal. Fired BEFORE the phase
        # transition so the audio leads the visible state change, and
        # wrapped so a TTS hiccup never blocks REVEAL below.
        try:
            await self._announce_reveal(correct_year)
        except (KeyError, AttributeError, TypeError, ValueError) as err:
            _LOGGER.error("REVEAL announcement failed: %s", err)

        # Transition to REVEAL
        #
        # #2562: the per-phase reaction reset that used to sit here is gone.
        # It made sense while the budget was one reaction per REVEAL phase, but
        # reactions now also run during PLAYING and the brake is a time-based
        # throttle (REACTION_THROTTLE_SECONDS, game/player_registry.py). Wiping
        # the throttle on REVEAL entry would lift the brake at the exact moment
        # the whole room reacts at once — the burst it exists to smooth. The
        # cost is that a player who reacted in the last seconds of PLAYING waits
        # out the remainder of their cooldown into the reveal, which their phone
        # shows as a running countdown rather than a dead button.
        # #1273: _set_phase stamps reveal_started_at on REVEAL entry (#1048 —
        # so the admin client can render the auto-advance countdown on the
        # sticky Next button) and notifies observers (#441).
        # #2503: decide the encore window HERE, once, on the way into the
        # reveal — not on every read. The offer belongs to THIS reveal and
        # dies when the next round starts or when the host uses it (#3323:
        # extend_rounds clears the flag, the tap moved the finish line).
        self._encore_window = (
            self.total_rounds > 1
            and not self.last_round
            and self._playlist_manager is not None
            and self._playlist_manager.get_remaining_count() == 1
        )
        self._set_phase(GamePhase.REVEAL)

    async def _apply_reveal_lights(self, correct_year: int | None) -> None:
        """Update party lights for REVEAL + flash on exact/correct (#1272).

        Caller holds _score_lock. Sets the REVEAL light phase, then flashes
        gold when any player was exact (years_off == 0) or green when any was
        within one year.
        """
        from .state import GamePhase  # noqa: PLC0415 — avoid circular import

        # Issue #331/#517: Update Party Lights for reveal phase + event flashes
        await self._lights_set_phase(GamePhase.REVEAL)
        if correct_year is not None:
            has_exact = False
            has_correct = False
            for p in self.players.values():
                if p.submitted and p.years_off is not None:
                    if p.years_off == 0:
                        has_exact = True
                    elif p.years_off <= 1:
                        has_correct = True
            if has_exact:
                await self._lights_flash("gold")
            elif has_correct:
                await self._lights_flash("green")

    def cancel_timer(self) -> None:
        """Cancel the round timer. Delegates to RoundManager."""
        self._round_manager.cancel_timer()

    async def confirm_intro_splash(self) -> None:
        """Handle admin confirmation of intro splash (Issue #292, #403).

        Delegates to RoundManager.
        """
        from .state import GamePhase  # noqa: PLC0415 — avoid circular import

        started = await self._round_manager.confirm_intro_splash(
            self.play_deferred_song,
            self._on_round_end,
            self._timer_countdown,
            is_playing=lambda: self.phase == GamePhase.PLAYING,
        )
        if not started:
            # #3286: same skip path as a normal round's failed start.
            await self._skip_failed_intro_start()
            await self._settle_failed_playoff_start()  # #4194
            return
        # #4192: the round was dropped while this song was starting.
        if self.phase == GamePhase.REVEAL and self.round_voided:
            await self.stop_media()
        # #3152: the round clock was stamped just now, so the sample counts
        # from here too. Skipped when the round left PLAYING during the start.
        if self.phase == GamePhase.PLAYING and not self.intro_splash_pending:
            self._arm_sample_stop()
        # #2886: a pause that arrived while the song was starting left the
        # media alone (pause_game), because a stop sent into that window races
        # Music Assistant's start. Now the start has settled, so silence it:
        # the song must not play to the room during the pause. resume_game
        # restarts it from the beginning.
        if (
            self.phase == GamePhase.PAUSED
            and self._paused_clock_unstarted
            and self._media_player_service
        ):
            await self._media_player_service.stop()
            _LOGGER.info("Intro song stopped: the game was paused while it started")

    def is_deadline_passed(self) -> bool:
        """Check if the round deadline has passed. Delegates to RoundManager."""
        return self._round_manager.is_deadline_passed()

    async def advance_to_end(self) -> None:
        """Transition to END phase with proper cleanup (#321).

        Use this instead of setting ``phase = GamePhase.END`` directly.
        Cancels timers so no stale callbacks fire after the game ends.
        Does NOT clear players (they stay for rematch/end screen).
        """
        from .state import GamePhase  # noqa: PLC0415 — avoid circular import

        self.cancel_timer()
        self._round_manager._cancel_intro_timer()
        self._round_manager._cancel_sample_timer()  # #3152
        self._cancel_auto_advance()  # #1012
        # #1273: transition clears reveal_started_at (#1048) + notifies (#441).
        self._set_phase(GamePhase.END)

        # #2605: stop the round's song here, at the terminal, not only in the
        # callers that happen to remember.
        #
        # `admin_end_game`, `admin_next_round` and the REST `end-game` view all
        # call `stop_media()` before they get here. The unattended final round
        # does not: `_reveal_auto_advance` breaks out of its wait loop on
        # `elapsed >= hard_cap` as well as on `_song_finished()`, and on the
        # last round that goes straight into the game-end ceremony. With a
        # REVEAL timer set, the game therefore ended while the round's song was
        # still playing, and nothing on the way to END asked the speaker to
        # stop — the podium went up over Beatify's own music.
        #
        # Idempotent: `media_stop` on an already-idle speaker is a no-op, so
        # the callers that stop first lose nothing. It runs BEFORE the podium
        # TTS below on purpose — announce_winner speaks through this same
        # speaker, and a stop afterwards would cut it off.
        try:
            await self.stop_media()
        except Exception as err:  # noqa: BLE001 — a stop must never break the podium
            _LOGGER.warning("advance_to_end: stop playback failed: %s (#2605)", err)

        # #3638: the #3628 silence watch must also arm when the game reaches
        # the podium on its own, not only from end_game(); otherwise an
        # abandoned start landing here is re-issued by the #3278 guard.
        try:
            await self.silence_late_starts()
        except Exception as err:  # noqa: BLE001 — must never break the podium
            _LOGGER.warning("advance_to_end: late-start watch failed: %s (#3638)", err)

        # Issue #331: Celebrate with Party Lights, then stop (#553).
        # #4206: in the background — the caller broadcasts END only after this
        # method returns, and the ~5 s rainbow held the TV on the last reveal.
        self._start_light_celebration()

        # Issue #447: Announce winner via TTS
        await self.announce_winner()
        # Issue #841 Phase 3: read out the podium (use case 19).
        await self.announce_podium()

        _LOGGER.info("Game advanced to END phase")
