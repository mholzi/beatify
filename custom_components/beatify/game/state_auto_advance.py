"""REVEAL auto-advance subsystem for :class:`GameState`.

Issue #1271 next-increment extraction (off ``main`` after the pause/resume
cut landed): the **REVEAL auto-advance** cluster is pulled out of the
``game/state.py`` God-Object into this ``RevealAutoAdvanceMixin``.

The cluster is the #1012 "carry REVEAL to the next round on its own" machinery:
once a round ends and the phase flips to REVEAL, an unattended task either
advances to the next round (on song-end, or after a configured dwell), or — when
nobody guessed — holds the game on REVEAL after stopping playback. It is
**behavior-preserving**: it carries the exact same methods that previously lived
on ``GameState``, so its public API and every caller / test are unchanged.

* ``_cancel_auto_advance`` — supersede the pending REVEAL auto-advance task, if
  any. Called from the round-end / pause / game-end / vote-window paths (all of
  which reference it via ``self``).
* ``_song_finished`` — poll helper: ``True`` once the round's song is no longer
  playing (the media player drops out of "playing"/"buffering"), the song-end
  signal both auto-advance tasks wait on. A non-playing speaker that stopped for
  a reason other than the track ending — a TTS announcement, a network blip, the
  host's "stop song" (#2690) — is not a song end and keeps the poll on False.
* ``_auto_advance_broadcast`` — the single place the auto-advance pushes state
  to the clients (#2613). Every terminal branch of ``_reveal_auto_advance``
  (next round, pause, game end, finale playoff) ends here.
* ``_reveal_auto_advance`` — the auto-advance task: advances to the next round on
  whichever comes first, song-end or the configured ``timer_seconds`` dwell
  (0 = wait for song-end), with a generous hard cap so an undetectable song-end
  can never stall the game. Clears its own handle before advancing so
  ``start_round``'s ``_cancel_auto_advance`` cannot cancel the running task,
  re-checks the phase to make a late firing a no-op, and mirrors the manual
  next-round broadcast (``_on_round_end``) so the new PLAYING state actually
  reaches clients.
* ``_reveal_idle_halt`` — the zero-guesses task (#1012 follow-up): let the song
  finish, stop the speaker, and hold on REVEAL rather than burning through the
  playlist unattended. Re-checks the phase after clearing its handle (#1123) so a
  manual "Next round" in the narrow song-finished→stop window can't silence the
  newly-started next song.

Why the cut stops here: ``_score_all_players``, ``_end_round_unlocked`` and the
``_set_phase`` transition chokepoint (#1273) — the round-end / phase SSOT — stay
on ``GameState``. The scheduling decision (``_schedule_reveal_advance``) that
*starts* these tasks also stays on ``GameState`` (it sits inside the round-end
orchestration); this mixin owns only the tasks themselves, which it references
via ``self``.

The mixin relies on attributes / methods the host class owns and that live on
``self`` at runtime:

* ``self.phase`` — the REVEAL re-check that makes a late firing a no-op; stays
  on ``GameState``.
* ``self._auto_advance_task`` — the task handle the cancel / clear paths read
  and write; owned by ``GameState`` (initialised in ``__init__`` / ``create_game``).
* ``self._media_player_service`` — the playback-state poll (``_song_finished``)
  and the idle-halt ``stop()``.
* ``self.players`` — not read here directly (the submitted-guess check lives in
  the scheduler), but the broadcast path depends on the host's player state.
* ``self.reveal_auto_advance`` — the configured REVEAL dwell (seconds; 0 = off)
  passed into ``_reveal_auto_advance``.
* ``self.song_stopped`` — the per-round "the host stopped playback on purpose"
  flag (owned by ``RoundManager``, cleared on every ``commit_round``), read by
  ``_song_finished`` so a deliberate stop is not mistaken for a song end
  (#2690).
* ``self.start_round`` — the next-round trigger the auto-advance fires.
* ``self._on_round_end`` — the async WebSocket broadcast callback mirrored after
  the auto-advance ``start_round`` so the new PLAYING state reaches clients.
* ``self._on_game_end`` — the terminal game-end callback (#1753), wired by the
  WS handler to ``finalize_and_end`` (claim + record_game + advance_to_end).
  The auto-advance final round routes through it so the unattended end records
  stats + fires the podium TTS through the SAME one-shot claim as the two admin
  sockets. Falls back to ``self.advance_to_end`` when unset (REST/service path
  or tests).
* ``self.advance_to_end`` — the terminal game-end ceremony (party-light
  celebration + winner/podium TTS + END transition; lives on
  ``RevealTransitionMixin``). Run when the auto-advance carries the final round
  and ``start_round`` exhausts the playlist (#1360) and no ``_on_game_end`` is
  wired, so the unattended end still fires the same ceremony + broadcast as the
  manual ``admin_next_round`` game-end.

It carries no state of its own. ``GamePhase`` is imported lazily inside the
methods that need it (``# noqa: PLC0415``) to avoid a top-level circular import
back into ``state.py``.
"""

from __future__ import annotations

import asyncio
import logging
import time

from custom_components.beatify.providers import PLATFORM_BROWSER

from .state_contract import GameStateBase

_LOGGER = logging.getLogger(__name__)

# How long after an announcement's estimated end a non-playing state is still
# attributed to the interruption rather than to the song ending. Covers MA's
# resume latency plus the watchdog's kick.
_ANNOUNCE_RESUME_GRACE = 6.0

# #3709: how long after the reveal's resume of a sample-stopped song an
# ``idle`` read is still attributed to the resume still being on its way. The
# media_play is fire-and-forget, so the first polls can see the speaker idle.
# Bounded so a speaker that never resumes still reaches the song-end / dwell.
_SAMPLE_RESUME_GRACE = 10.0

# #3850: reveal dwell used in "advance at song end" mode when the speaker was
# never seen playing this round. An ``idle`` read then says nothing about a
# song ending, so the guests get a normal reveal instead of the 2 s poll tick.
_SILENT_ROUND_DWELL = 15.0


class RevealAutoAdvanceMixin(GameStateBase):
    """REVEAL auto-advance behavior for :class:`GameState`.

    Carries the #1012 unattended REVEAL→next-round machinery: the auto-advance
    task, the zero-guesses idle-halt task, their shared song-end poll helper and
    the cancel hook (#1271 extraction). See the module docstring for the full
    attribute / method contract this mixin expects on ``self`` at runtime.
    """

    def _cancel_auto_advance(self) -> None:
        """Cancel the pending REVEAL auto-advance task, if any (#1012)."""
        if self._auto_advance_task is not None:
            self._auto_advance_task.cancel()
            self._auto_advance_task = None

    def _sample_resume_pending(self) -> bool:
        """True while the post-sample-stop resume has not shown up (#3709).

        ``_resume_sample_playback`` sets ``_sample_resume_until`` and fires a
        non-blocking play, so the next poll can read the still-idle speaker as
        "song finished" (#3152 sample rounds, #3199 intro rounds). The flag
        clears on the first ``playing``/``buffering`` read, or when the grace
        runs out (dead speaker), after which the normal song-end logic applies.
        """
        until = getattr(self, "_sample_resume_until", 0.0)
        if not until:
            return False
        if time.monotonic() >= until:
            self._sample_resume_until = 0.0
            return False
        service = getattr(self, "_media_player_service", None)
        try:
            pstate = service.get_playback_state() if service else None
        except Exception:  # noqa: BLE001 — a poll error must not stall
            pstate = None
        if pstate in ("playing", "buffering"):
            self._sample_resume_until = 0.0
            return False
        return True

    def _note_audio_seen(self) -> bool:
        """Record and return whether the speaker played during this round (#3850).

        An ``idle`` read only means "the song ended" if the speaker was
        ``playing`` for this round's track before. A speaker that never started
        (round 4 of the rc5 live test) is idle for the whole round, and reading
        that as a song end advanced the reveal after 2 s. Sampled when the
        auto-advance arms and on every poll; remembered per round number.
        Returns True when no media player is wired, so the guard stays off.
        """
        service = getattr(self, "_media_player_service", None)
        if service is None:
            return True
        rnd = getattr(self, "round", 0)
        if getattr(self, "_audio_seen_round", None) == rnd:
            return True
        try:
            pstate = service.get_playback_state()
        except Exception:  # noqa: BLE001 — a poll error must not stall
            return False
        if pstate in ("playing", "buffering"):
            self._audio_seen_round = rnd
            return True
        return False

    def _speaker_left_round_track(self) -> bool:
        """True once the speaker plays another track than the round's (#4340)."""
        service = getattr(self, "_media_player_service", None)
        check = getattr(service, "has_left_track", None)
        if check is None:
            return False
        try:
            return check() is True
        except Exception:  # noqa: BLE001 — a poll error must not stall
            _LOGGER.debug("track check raised; assuming same track", exc_info=True)
            return False

    async def _stop_unrelated_track(self) -> None:
        """Silence a speaker that has moved on to another track (#4340)."""
        if self._media_player_service is None or not self._speaker_left_round_track():
            return
        _LOGGER.info("The speaker moved on to another track — stopping it (#4340)")
        try:
            await self._media_player_service.stop()
        except Exception as err:  # noqa: BLE001 — a stop error must not raise
            _LOGGER.warning("Stopping the unrelated track failed: %s", err)

    def _song_finished(self) -> bool:
        """True once the round's song is no longer playing (#1012).

        #4340: "no longer playing" also covers a speaker that is still
        ``playing``, but another track: a queue with autoplay ("Don't stop the
        music") goes straight on and never drops out of "playing".

        The song keeps playing through REVEAL; when the track ends the
        media player drops out of "playing", which is the song-end
        signal for the auto-advance.

        #1374: a transient ``"unavailable"``/``None`` read (Sonos/Cast
        network handoff, Music Assistant reload — common during the
        multi-minute REVEAL dwell) is NOT a song-end. Treating it as one
        would make the auto-advance jump to the next round mid-song (or
        the idle-halt silence the speaker). Mirror the conservative
        exception branch below and stay on "still playing" for an unknown
        state — the hard cap still guarantees the game can never stall.

        #2690: a deliberate stop is not a song end either. When the host taps
        "stop song" the speaker goes ``idle`` mid-round and stays there, so by
        the time REVEAL arms this poll the answer is already True — the very
        first tick at 2s advanced to the next round and the reveal (answer,
        scores, reaction buttons) was gone in two seconds. The speaker cannot
        tell a deliberate stop from a track running out; only the game can, and
        it already records it in the per-round ``song_stopped`` flag. The resume
        watchdog asks the same question the same way (#2576,
        ``state_lifecycle._watchdog_should_continue``) — this is the second
        consumer of that signal, not a new mechanism. With the signal gone the
        dwell falls through to whichever the host configured: the
        ``reveal_auto_advance`` seconds, or the 360s stall-guard in "at song
        end" mode, where a REVEAL that runs until the host taps Next is the
        documented behaviour anyway (``reveal_auto_advance: 0 = manual only``).
        """
        if getattr(self, "song_stopped", False):
            _LOGGER.debug(
                "song-finished poll: the host stopped the song — not a song "
                "end, keeping the reveal up (#2690)"
            )
            return False
        if self._sample_resume_pending():
            _LOGGER.debug(
                "song-finished poll: sample-stop resume not confirmed yet — "
                "not a song end, keeping the reveal up (#3709)"
            )
            return False
        if getattr(self, "platform", None) == PLATFORM_BROWSER:
            # #3520: a browser target plays a 30s preview, not the full track,
            # and the round is capped to that length. The page reports
            # ``ended`` (mapped to ``idle``) when the clip finishes, which is
            # about when the round ends — so on the first poll it would look
            # like a song end and skip the reveal. The clip ending says
            # nothing about a track still running, so there is no song-end
            # signal here: the dwell falls through to the configured seconds
            # or the stall-guard, exactly like the #2690 branch above.
            return False
        if not self._media_player_service:
            return False
        try:
            pstate = self._media_player_service.get_playback_state()
        except Exception:  # noqa: BLE001 — defensive: never let a poll error stall
            _LOGGER.debug(
                "song-finished poll: get_playback_state raised; treating as "
                "still playing",
                exc_info=True,
            )
            return False
        if pstate is None or pstate == "unavailable":
            _LOGGER.debug(
                "song-finished poll: player state %r — transient blip, "
                "treating as still playing (#1374)",
                pstate,
            )
            return False
        # An ANNOUNCEMENT is not a song end. TTS interrupts the track, and
        # devices that don't auto-resume (MA voice satellites) then sit in
        # 'idle' with the track still loaded — which this poll used to read
        # as "the song finished". With auto-advance "Off" (= advance at song
        # end) that silently jumped to the next round a few seconds into
        # REVEAL, exactly as if the setting had been ignored. Stay on "still
        # playing" while an announcement is in flight and through the resume
        # window that follows it; the resume watchdog is kicking the device
        # during precisely that window.
        active = pstate in ("playing", "buffering")
        if active and not self._speaker_left_round_track():
            return False
        # Stopped, or playing something else: both can be an announcement.
        busy_fn = getattr(self, "announcement_busy_seconds", None)
        if callable(busy_fn):
            try:
                if busy_fn() > 0:
                    _LOGGER.debug(
                        "song-finished poll: announcement in flight — "
                        "treating as still playing"
                    )
                    return False
                until = getattr(self, "_announce_busy_until", 0.0)
                if until and (time.monotonic() - until) < _ANNOUNCE_RESUME_GRACE:
                    _LOGGER.debug(
                        "song-finished poll: within the post-announcement "
                        "resume window — treating as still playing"
                    )
                    return False
            except Exception:  # noqa: BLE001
                pass
        return True

    async def _auto_advance_broadcast(self) -> None:
        """Push the post-advance state to the clients (#2544/#2613).

        ``start_round`` / ``pause_game`` / ``advance_to_end`` only fire the sync
        HA state-callbacks; ``_on_round_end`` (= ``ws_handler.broadcast_state``)
        is the async WebSocket push that actually moves the admin, the players
        and the TV off REVEAL. Every terminal branch of the auto-advance has to
        end here, which is why it is one helper instead of an inline call per
        branch — the #2613 regression was exactly one branch that forgot it.

        A dead socket must not take the game down with it, so the same narrow
        exception set as before is swallowed and logged.
        """
        if self._on_round_end is None:
            return
        try:
            await self._on_round_end()
        except (ConnectionError, OSError, TypeError) as err:
            _LOGGER.error("Auto-advance broadcast failed: %s", err)

    async def _reveal_auto_advance(self, timer_seconds: int) -> None:
        """Auto-advance from REVEAL to the next round (#1012).

        Advances on whichever comes first: the round's song finishing,
        or — when ``timer_seconds`` > 0 — that many seconds elapsing.
        ``timer_seconds == 0`` ("Off") means wait for the song to end.
        A generous hard cap guarantees the game can never stall even if
        song-end is undetectable. A manual next_round, pause or game-end
        cancels this task; the phase re-check makes a late firing a no-op.
        """
        from .state import GamePhase

        poll = 2.0
        # Even in song-end mode, never wait longer than this (songs run
        # ~3-5 min) so an undetectable song-end can't stall the game.
        hard_cap = timer_seconds if timer_seconds > 0 else 360
        try:
            elapsed = 0.0
            self._note_audio_seen()
            while True:
                await asyncio.sleep(poll)
                elapsed += poll
                if self.phase != GamePhase.REVEAL:
                    return  # advanced / paused / ended elsewhere
                finished = self._song_finished()
                if finished:
                    await self._stop_unrelated_track()
                # #3850: idle is only "song finished" if the speaker played
                # this round; a silent round keeps the normal reveal dwell.
                if finished and not self._note_audio_seen():
                    if elapsed < min(hard_cap, _SILENT_ROUND_DWELL):
                        finished = False
                    else:
                        _LOGGER.warning(
                            "REVEAL auto-advance: speaker not seen playing since "
                            "the reveal began (it may have played earlier in "
                            "the round) — advancing after the normal reveal "
                            "dwell (#3850, #3867)"
                        )
                # #4299: a "♪ Song" round that ended with its song is
                # already silent; that silence is not this reveal's song end.
                if (
                    finished
                    and getattr(self._round_manager, "song_ended_in_round", False)
                    and elapsed < min(hard_cap, _SILENT_ROUND_DWELL)
                ):
                    finished = False
                if finished or elapsed >= hard_cap:
                    break
            # Clear the handle before advancing so start_round's own
            # _cancel_auto_advance() doesn't cancel this running task.
            self._auto_advance_task = None
            _LOGGER.info(
                "REVEAL auto-advance (timer=%ss, %.0fs elapsed) — next round",
                timer_seconds,
                elapsed,
            )
            # #2574: on the LAST round, end the game from REVEAL instead of
            # calling start_round() and letting it fail into END.
            #
            # Both paths reached the same ceremony, so this looked like a
            # detour rather than a bug — but `maybe_start_finale_playoff`
            # (state.py) only fires while `phase == REVEAL`, deliberately:
            # a tie is only real once the round that produced it has final
            # scores. Going through start_round() flips the phase to END
            # first, so by the time the gate runs, the playoff has already
            # declined itself. The finale tiebreaker therefore worked when
            # the host tapped Next and silently did not when the timer fired.
            #
            # admin_next_round (ws_handlers/admin.py) has always done it this
            # way; this is the same branch, not a new mechanism.
            if self.last_round and self._on_game_end is not None:
                _LOGGER.info(
                    "REVEAL auto-advance on the final round — ending from "
                    "REVEAL so the finale tiebreaker can still fire"
                )
                await self._on_game_end()
                # #2613: the gate (finalize_and_end) records stats and runs
                # advance_to_end — neither pushes anything to the sockets, and
                # its own docstring says the caller performs the broadcast.
                # admin_next_round awaits broadcast_state() right after it; this
                # branch returned instead, so the backend went to END (or, with
                # the finale tiebreaker armed, straight into a fresh PLAYING
                # playoff round with a new song) while every phone and the TV
                # stayed frozen on REVEAL until someone reloaded.
                await self._auto_advance_broadcast()
                return

            # #1697: honors the round-start lock transitively — start_round()
            # acquires _round_start_lock and no-ops (returns True) if a manual
            # admin_next_round already advanced to PLAYING, so this auto-advance
            # can't pull a second song / double-increment the round.
            success = await self.start_round()
            # #1360: when the playlist is exhausted, start_round() flips the
            # phase to END and returns False (a bare _set_phase(END), NOT the
            # advance_to_end() terminal path). On this unattended final round
            # the manual admin_next_round game-end ceremony never runs, so
            # without intervention here the game ends with: no party-light
            # celebration, no announce_winner/announce_podium TTS, and — because
            # success is False — no broadcast, leaving every client frozen on
            # REVEAL.
            #
            # #1753: route through the shared game-end gate (_on_game_end =
            # ws_handler finalize_and_end) rather than calling advance_to_end()
            # directly. The old direct call (a) never recorded stats on the
            # unattended final round and (b) never claimed the game_id, so a
            # concurrently-parked admin_next_round could still win the claim and
            # fire a SECOND record_game + advance_to_end (double podium TTS).
            # The gate claims once, records stats, and runs advance_to_end (which
            # re-sets END idempotently, celebrates the lights, announces the
            # winner/podium); whichever terminal path claims first wins. When no
            # handler is wired (REST/service path or tests) fall back to the bare
            # ceremony so the unattended end still fires.
            if not success and self.phase == GamePhase.END:
                _LOGGER.info(
                    "REVEAL auto-advance reached the final round — running "
                    "game-end ceremony"
                )
                if self._on_game_end is not None:
                    await self._on_game_end()
                else:
                    await self.advance_to_end()
                success = True
            # #2544: start_round() can also fail by PAUSING — three playback
            # timeouts or a rate limit end in pause_game("media_player_error").
            # pause_game only notifies the HA sensors, so without a broadcast
            # here the backend sits in PAUSED while every client still shows
            # REVEAL with a Next button that answers ERR_INVALID_ACTION, and the
            # recovery banner carrying Resume never renders — only a reload gets
            # the host out. admin_next_round already broadcasts on this branch;
            # since #1012 made song-end auto-advance the default way into a
            # round, this path needs it more than the manual one does.
            if not success and self.phase == GamePhase.PAUSED:
                _LOGGER.warning(
                    "REVEAL auto-advance could not start the next round — game "
                    "paused, broadcasting so clients can offer recovery"
                )

            # start_round() only fires sync state-callbacks via
            # _notify_state_callbacks; the async WebSocket broadcast
            # (`_on_round_end` = ws_handler.broadcast_state) is what actually
            # pushes the new PLAYING (or END) state to clients. The manual
            # admin_next_round path explicitly awaits handler.broadcast_state()
            # after start_round / advance_to_end — mirror that here, otherwise
            # music starts (or the game ends) but the admin + player UIs stay
            # frozen on REVEAL.
            if success or self.phase == GamePhase.PAUSED:
                await self._auto_advance_broadcast()
        except asyncio.CancelledError:
            _LOGGER.debug("REVEAL auto-advance cancelled")
            raise

    async def _reveal_idle_halt(self) -> None:
        """Hold the game when a round ends with zero guesses (#1012 follow-up).

        A round where nobody submitted a guess means the party is idle —
        rather than auto-advancing through the playlist unattended, let the
        round's song play out, stop the speaker, and hold on REVEAL without
        starting a new round. The host's manual "Next round" still resumes;
        a pause or game-end cancels this task, and the phase re-check makes
        a late firing a no-op.
        """
        from .state import GamePhase

        poll = 2.0
        # Never poll forever if song-end is undetectable (songs run ~3-5 min).
        hard_cap = 360
        try:
            elapsed = 0.0
            while True:
                await asyncio.sleep(poll)
                elapsed += poll
                if self.phase != GamePhase.REVEAL:
                    return  # host advanced / paused / ended elsewhere
                if self._song_finished() or elapsed >= hard_cap:
                    break
            # Clear the handle before stopping so a manual start_round's
            # _cancel_auto_advance() doesn't cancel this running task.
            self._auto_advance_task = None
            # #1123: re-check phase after clearing the handle.  The admin may have
            # clicked "Next Round" in the narrow window between the song-finished
            # detection (loop exit) and this stop() call.  Without the guard,
            # stop() would silence the newly-started next song even though the
            # game has already advanced to PLAYING.
            if self.phase != GamePhase.REVEAL:
                _LOGGER.debug(
                    "Idle halt: phase left REVEAL before stop() — skipping stop"
                )
                return
            if self._media_player_service:
                try:
                    await self._media_player_service.stop()
                except Exception as err:  # noqa: BLE001 — a stop error must not raise
                    _LOGGER.warning("Idle-halt stop playback failed: %s", err)
            _LOGGER.info(
                "REVEAL idle halt — no guesses this round; game holds on REVEAL"
            )
        except asyncio.CancelledError:
            _LOGGER.debug("REVEAL idle halt cancelled")
            raise
