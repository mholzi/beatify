"""Game state serialization for Beatify (Issue #464).

Extracts ``get_state()`` and ``get_reveal_players_state()`` view logic
from GameState into a standalone serializer so the god object does not
own its own presentation layer.

GameState.get_state() becomes a thin wrapper calling
``GameStateSerializer.serialize(game_state)``.
"""

from __future__ import annotations

import contextlib
import logging
import re
import time
from typing import TYPE_CHECKING, Any

from .challenges import fun_fact_fields
from .playlist import get_playback_uri
from .song_facts import song_facts
from .scoring import bet_win_multiplier

if TYPE_CHECKING:
    from .state import GameState

_LOGGER = logging.getLogger(__name__)

# The floor the year slider always offers, regardless of what is in the
# playlist. Songs older than this exist; a playlist containing them widens
# the range rather than being clipped by it (#2337).
_SLIDER_DEFAULT_MIN_YEAR = 1950


def year_range(gs: GameState) -> dict[str, int]:
    """Which years a player may offer: a fixed default, widened to cover the
    playlist (#2337).

    The upper default follows the clock rather than a literal, for the same
    reason ``_max_year`` does in the playlist schema (#706): a hardcoded year
    goes stale every January, quietly, and nobody notices until a song from the
    new year comes up mid-party.

    **This is deliberately module-level and public.** It answers one question —
    which years are valid in this game — and that question is asked twice: once
    to draw the slider, once to accept the guess. While the answers lived apart,
    the slider reached down to the oldest song in the playlist and the handler
    kept rejecting anything below ``YEAR_MIN``; a player could set the correct
    year and have the guess thrown away (#2623).
    """
    from datetime import datetime, timezone

    low, high = _SLIDER_DEFAULT_MIN_YEAR, datetime.now(timezone.utc).year
    pm = getattr(gs, "_playlist_manager", None)
    span = pm.get_year_span() if pm is not None else None
    if span is not None:
        low = min(low, span[0])
        high = max(high, span[1])
    return {"min": low, "max": high}


def _party_lights_state(gs: GameState) -> dict[str, Any] | None:
    """#2649: the party-lights block, or None when lights were never set up.

    `configured` and `active` are two different facts and the phone needs both:
    after the host switches the lights off, `disable_party_lights()` drops the
    service (so `active` is False) but the configuration survives — which is
    what makes switching them back on possible at all.
    """
    cfg = gs.party_lights_config
    if not cfg:
        return None
    return {
        "configured": True,
        # `_party_lights` is dropped by disable_party_lights(), so its presence
        # *is* the on/off state.
        "active": gs._party_lights is not None,
        "intensity": cfg.get("intensity", "medium"),
        "entity_ids": list(cfg.get("entity_ids", [])),
    }


class GameStateSerializer:
    """Builds broadcast-ready dicts from GameState.

    All methods are static — the serializer is stateless and receives
    the GameState instance as an explicit argument.
    """

    # #2588: Jahreszahlen im Fun Fact, die der Antwort widersprechen.
    _JAHR = re.compile(r"\b(19[3-9]\d|20[0-2]\d)\b")
    # #4026: a sentence has to *say* that an earlier version exists. "Originally
    # released in 1990" is deliberately absent: a re-release is not a cover.
    _COVER_CUE = re.compile(
        r"""
          (?<!the\s)(?<!album\s)\bcover\s+(?:version\s+)?of\b
        | \boriginally\s+(?:(?:written\s+and\s+)?
              (?:recorded|performed|released|sung|written)\s+)?(?:in\s+\d{4}\s+)?by\b
        | \boriginally\s+an?\b[^.;]*?\bhit\s+(?:by|for)\b
        | \boriginally\s+an?\b[^.;]*?\bhit\s+from\b
        | \bhad\s+the\s+original\b
        | \b\d{4}\s+original\b
        | \boriginal\s+(?:by|from)\b
        | \bfirst\s+recorded\s+(?:by|it\b)
        | \bwrote\s+and\s+(?:first\s+)?recorded\b
        | \bremake\s+of\b
        | \bursprünglich\s+von\b
        | \bcover(?:version)?\s+(?:von|des|der)\b
        """,
        re.IGNORECASE | re.VERBOSE,
    )
    _SENTENCE_END = re.compile(r"(?<=[.!?;])\s+")

    @staticmethod
    def _cover_original_year(song: dict[str, Any]) -> int | None:
        """The year of the original, if the fun fact says there was one.

        Returns ``None`` unless a sentence of a fun fact both uses cover wording
        (``_COVER_CUE``) and names a year **before** the answer year.

        #4026: ``alt_artists`` is no cover marker. It holds the wrong answers of
        the Artist Challenge and is set on originals too, so it turned every
        other year in a fun fact into a "Cover" claim. The playlists have no
        explicit cover field; the wording is the only evidence. A missing hint
        costs less than a false one.

        All language versions are searched, because the server does not know
        which one the player reads (cues: English and German). Of several
        matching years the earliest wins.
        """
        jahr = song.get("year")
        if not isinstance(jahr, int):
            return None
        title = str(song.get("title") or "")
        gefunden: set[int] = set()
        for key in (
            "fun_fact",
            "fun_fact_de",
            "fun_fact_es",
            "fun_fact_fr",
            "fun_fact_nl",
            "fun_fact_it",
        ):
            text = str(song.get(key) or "")
            # A year inside the title ("2000 Miles") is not a release year.
            if title:
                text = text.replace(title, "")
            for sentence in GameStateSerializer._SENTENCE_END.split(text):
                if not GameStateSerializer._COVER_CUE.search(sentence):
                    continue
                gefunden.update(
                    int(m)
                    for m in GameStateSerializer._JAHR.findall(sentence)
                    if int(m) < jahr
                )
        return min(gefunden) if gefunden else None

    @staticmethod
    def serialize(gs: GameState) -> dict[str, Any] | None:
        """Build the phase-specific state dict for WebSocket broadcast.

        Returns:
            Game state dict or None if no active game.

        """
        if not gs.game_id:
            return None

        state: dict[str, Any] = {
            "game_id": gs.game_id,
            "phase": gs.phase.value,
            "player_count": len(gs.players),
            "players": gs.get_players_state(),
            "language": gs.language,
            "difficulty": gs.difficulty,
            # #1867: the round timer the server is ACTUALLY counting. Every
            # other create-game setting was already echoed here; this one was
            # not, so `round_duration` was write-only from the client's side —
            # posted once at create, never readable again. A UI could only ever
            # show its own local intent, which is why a lobby advertising "45S"
            # over a server running 30.0s looked fine from every screen and
            # took log archaeology to spot. Emitted in all phases: the lobby
            # needs it before the first round exists.
            "round_duration": gs.round_duration,
            # #4299: the "♪ Song" timer is in force. ``round_duration`` then
            # carries its stall guard, not a countdown, so the screens show ♪
            # and who is still answering instead of seconds. False on a browser
            # target, which runs the pick as its 30-second round (#4294).
            "song_timer": gs.song_timer,
            # #2647: how many rounds this game has. Known from create_game on
            # (it is the size of the filtered playable pool), but it used to be
            # emitted only in PLAYING — so the lobby, the one screen whose whole
            # job is telling the room what it is about to play, fell back to a
            # hardcoded "10 rounds" in dashboard.js. A number nobody had chosen
            # and that was wrong for most playlists.
            "total_rounds": gs.total_rounds,
            # #2958: the host's round cap (#1475) — 0 means "play every song".
            # In that case total_rounds is only the size of the song pool, so
            # the screens show "Round 7" instead of "Round 7 of 266" and the
            # lobby says nothing about rounds. Clients need the choice itself,
            # not a guess from total_rounds.
            "max_rounds": gs.max_rounds,
            # Issue #23: Intro mode (available in all phases)
            "intro_mode_enabled": gs.intro_mode_enabled,
            # #4284: effective value, so phones and TV show the minus only when
            # a wrong artist guess can actually cost something.
            "artist_penalty_enabled": (
                gs.artist_challenge_enabled and gs.artist_penalty_enabled
            ),
            # Issue #442: Closest Wins mode
            "closest_wins_mode": gs.closest_wins_mode,
            # Issue #1726: Ramp-up (difficulty-arc) ordering
            "rampup_order_enabled": gs.rampup_order_enabled,
            # Issue #1724: Comeback Token (catch-up steal for trailing players)
            "comeback_token_enabled": gs.comeback_token_enabled,
            "sabotage_enabled": gs.sabotage_enabled,  # #1665
            "sabotage_refill_enabled": gs.sabotage_refill_enabled,  # #3881
            # Issue #1727: Difficulty-aware bet scaling. Expose the opt-in flag
            # plus the *active* won-bet payout multiplier so the player bet
            # toggle can show what a bet is worth (3x when off, 2/3/5x when on)
            # without duplicating the multiplier map in the frontend.
            "difficulty_bet_scaling_enabled": gs.difficulty_bet_scaling_enabled,
            "bet_win_multiplier": bet_win_multiplier(
                gs.difficulty,
                scaling_enabled=gs.difficulty_bet_scaling_enabled,
            ),
            # #2649: what the party lights are doing right now. In the base
            # block on purpose — the host's line is rendered in PLAYING *and*
            # REVEAL, and a field that only appears in one of the two would
            # make the line blink out every time the answer comes up.
            "party_lights": _party_lights_state(gs),
            # Issue #827: Sudden Death mode (drives wizard chip, player view,
            # leaderboard cut-line, admin live toggle)
            "sudden_death_mode": gs.sudden_death_mode,
            # Issue #1725: Finale ×2 + finale sudden-death tiebreaker opt-ins
            # (drive the wizard chip + the finish banner)
            "finale_double_enabled": gs.finale_double_enabled,
            "finale_tiebreaker_enabled": gs.finale_tiebreaker_enabled,
            # #1180: Title & Artist guessing mode (player UI renders inputs)
            "title_artist_mode": gs.title_artist_mode,
            # Race variant: live buzzer, first-correct-wins (player UI renders the
            # live feed + repeated-guess input instead of the single-shot form).
            "title_artist_race_mode": gs.title_artist_race_mode,
            # #4293 / #4325: settings, never answers.
            "title_only_mode": gs.title_artist_mode and gs.title_only_mode,
            "title_artist_choice_mode": gs.title_artist_mode
            and gs.title_artist_choice_mode
            and not gs.title_artist_race_mode,
            "is_intro_round": gs.is_intro_round,
            "intro_stopped": gs.intro_stopped,
            "intro_splash_pending": gs.intro_splash_pending,
            # #3152: how long the song plays per round (0 = the whole round),
            # and whether this round's sample has run out — the speaker is
            # silent while the answer time is still running, which the TV and
            # the phones say in one line.
            "sample_duration": gs.sample_duration,
            "sample_stopped": gs.sample_stopped,
            # "tv" / "phone" when a browser plays the 30-second previews,
            # None for a real speaker. The TV shows its one-time "Sound on"
            # from it; nothing about the song is in it.
            "browser_playback": getattr(gs, "browser_playback", None),
            # #2337: the bounds the player's year slider must offer. The
            # markup shipped with max="2025" while 46 songs in the catalogue
            # carried year 2026 — those rounds could not be answered
            # correctly by anyone.
            #
            # This WIDENS a fixed default, it never narrows to the playlist.
            # Handing the client the playlist's exact span would tell players
            # the answer is between 1980 and 1995 before a note has played,
            # which is a bigger change to the game than the bug being fixed.
            "year_range": GameStateSerializer._year_range(gs),
        }

        from .state import GamePhase

        # Phase-specific data
        if gs.phase == GamePhase.LOBBY:
            state["join_url"] = gs.join_url
            # #4009: the TV's "Last time" line. Only the last party game's
            # display data, never the history: the TV has no login and the
            # guests' phones receive this payload too. Absent when there is
            # nothing to say (no party game yet, older than 30 days).
            last_game = getattr(gs, "last_game", None)
            if last_game:
                state["last_game"] = last_game

        elif gs.phase == GamePhase.PLAYING:
            GameStateSerializer._add_playing_state(gs, state)

        elif gs.phase == GamePhase.REVEAL:
            GameStateSerializer._add_reveal_state(gs, state)

        elif gs.phase == GamePhase.PAUSED:
            state["pause_reason"] = gs.pause_reason
            # #2645: which phase the pause interrupted. The host's pause screen
            # offers "Just the music off" as a fourth tile next to the pause
            # reasons — that swap only means anything for a round that is still
            # running, so the tile is rendered off a fact rather than a guess.
            state["paused_from"] = (
                gs._previous_phase.value if gs._previous_phase else None
            )
            # #805: surface human-readable error detail so the admin sees
            # *why* the game paused instead of staring at a blank "⏸ Paused"
            # label. Empty string for non-error pauses (admin disconnect etc).
            state["last_error_detail"] = gs.last_error_detail or ""
            # #3339: the machine-readable cause, so the headline can name the
            # one real fix instead of offering rate limiting as a second guess.
            state["last_error_kind"] = gs.last_error_kind or ""
            # #808 follow-up: surface the user's selected music provider so
            # the recovery banner can name it ("Re-authenticate Apple Music
            # in Music Assistant") instead of generic "your music provider".
            # The unauthenticated-MA-provider failure mode is the most
            # common cause of media_player_error pauses on MA setups.
            state["provider"] = gs.provider
            # #1927: surface the speaker the game was playing on. A game that
            # ran on the wrong speaker (a stale saved selection) failed with
            # exactly this pause reason, and no screen named the entity — so
            # the wrong-room case was indistinguishable from a dead provider.
            state["media_player"] = gs.media_player

        elif gs.phase == GamePhase.END:
            GameStateSerializer._add_end_state(gs, state)

        # #4210: a lobby opened outside the admin page runs its own settings,
        # so the home card needs them to show what Start will play.
        if gs.phase.value == "LOBBY" and getattr(gs, "keeps_own_setup", False) is True:
            state["own_setup"] = {
                "playlists": list(gs.playlists or []),
                "media_player": gs.media_player,
                "provider": gs.provider,
                "reveal_auto_advance": gs.reveal_auto_advance,
            }

        return state

    @staticmethod
    def _year_range(gs: GameState) -> dict[str, int]:
        """Slider bounds for the state payload. See :func:`year_range`."""
        return year_range(gs)

    @staticmethod
    def _add_playing_state(gs: GameState, state: dict[str, Any]) -> None:
        """Populate PLAYING-phase fields."""
        state["join_url"] = gs.join_url
        # #4027: not ``gs.round``, which drops by one while a song is replaced.
        state["round"] = gs.visible_round
        # #2586: set for the one round after the host changed timer/difficulty,
        # so nobody wonders why the clock looks different. None otherwise.
        state["round_settings_notice"] = gs.round_settings_notice
        # total_rounds is in the base payload since #2647 — every phase gets it.
        state["deadline"] = gs.deadline
        # Client clocks skew: a device ~20s off displayed "20s remaining" at
        # the exact moment the server's time-up fired. Stamp the server clock
        # so deadline-driven counters can correct for it — the same hazard
        # already mitigated for the vote window below.
        state["server_now_ms"] = int(time.time() * 1000)
        # #1662: also expose the server-computed *relative* remaining seconds so
        # clients can anchor their countdown to their OWN clock instead of
        # subtracting a server wall-clock epoch (`deadline`) from a possibly
        # skewed client `Date.now()`. Mirrors the TA-vote timer's
        # ``vote_seconds_remaining``. The absolute ``deadline`` is kept for
        # back-compat and the client-side smooth-correct ease (#1273).
        if gs.deadline is not None:
            state["seconds_remaining"] = max(0, round(gs.deadline / 1000 - gs._now()))
        # #3053: the host's "Stop song" is a per-round fact. It used to travel
        # only as a one-off `song_stopped` event, so every PLAYING frame (one
        # per guest submission) made the phones forget it. Carry it in the
        # state so a frame, a reload or a late joiner can rebuild the chip.
        state["song_stopped"] = bool(gs.song_stopped)
        state["last_round"] = gs.last_round
        state["songs_remaining"] = gs.songs_remaining
        # #2559 Ghost League: die zweite Tabelle. Leer, solange niemand als
        # Geist geraten hat — dann zeigt der Fernseher den Block gar nicht, und
        # ein normales Spiel ohne Sudden Death sieht aus wie vorher.
        state["ghost_league"] = gs.ghost_league()
        # #2557: the host's volume buttons had no idea what the speaker was set
        # to — volume_changed only comes back in reply to their own tap, so the
        # first press was blind and the at-the-limit guard checked an assumed
        # 0.5. Not secret: every client gets it, only the host renders it.
        with contextlib.suppress(Exception):
            state["volume_level"] = gs.current_volume()
        # Issue #1725: Finale ×2 is live this round (last round + opt-in) — drives
        # the "Finale ×2" finish banner. Playoff flag lets the client badge a
        # tiebreaker round.
        state["finale_double_active"] = gs.finale_double_enabled and gs.last_round
        state["finale_playoff_active"] = gs._finale_playoff_active
        # Submission tracking (Story 4.4)
        state["submitted_count"] = sum(1 for p in gs.players.values() if p.submitted)
        state["all_submitted"] = gs.all_submitted()
        # #2646: what scoring the round RIGHT NOW would cost — how many players
        # count as wrong, how many streaks break, and who Sudden Death would cut.
        # The host's card names those consequences before they happen, which is
        # the whole point of the issue; carrying them on the broadcast means the
        # card opens with real numbers instead of waiting on a round trip.
        #
        # Admin-only by convention, like `admin_song` above: every client gets
        # the field, only the host renders it.
        state["admin_round_end_preview"] = gs.preview_round_end()
        # Song info WITHOUT year during PLAYING (hidden until reveal)
        if gs.current_song:
            state["song"] = {
                "artist": gs.current_song.get("artist", "Unknown"),
                "title": gs.current_song.get("title", "Unknown"),
                "album_art": gs.current_song.get(
                    "album_art", "/beatify/static/img/no-artwork.svg"
                ),
            }
            # #648: Admin-only song details (year, fun facts) — players ignore this
            state["admin_song"] = {
                "year": gs.current_song.get("year"),
                # Crate Digger: the library URI identifies the pool entry so
                # the host can correct a wrong year straight from the reveal
                # screen. Admin-only by design — the player payload below
                # deliberately strips URIs, and only the host may write to
                # the pool.
                "uri_ma_library": gs.current_song.get("uri_ma_library"),
                **fun_fact_fields(gs.current_song),
            }
        # Leaderboard (Story 5.5)
        state["leaderboard"] = gs.get_leaderboard()
        # Story 20.1: Artist challenge (hide answer during PLAYING)
        ac = gs.get_artist_challenge_dict(include_answer=False)
        if ac is not None:
            state["artist_challenge"] = ac
        # Issue #28: Movie quiz challenge (hide answer during PLAYING)
        mc = gs.get_movie_challenge_dict(include_answer=False)
        if mc is not None:
            state["movie_challenge"] = mc
        # #1180: Title & Artist challenge (hide truth during PLAYING)
        tac = gs.get_title_artist_challenge_dict(include_answer=False)
        if tac is not None:
            state["title_artist_challenge"] = tac

    @staticmethod
    def _add_reveal_state(gs: GameState, state: dict[str, Any]) -> None:
        """Populate REVEAL-phase fields."""
        state["join_url"] = gs.join_url
        state["round"] = gs.round
        state["total_rounds"] = gs.total_rounds
        state["last_round"] = gs.last_round
        # #2646: the host dropped this round instead of scoring it. Every screen
        # branches on this — without it the TV would show a normal reveal with a
        # year and a leaderboard that did not move, which reads as a scoring bug
        # rather than as a deliberate call. `void_reason` is the optional chip
        # the host picked; it is shown to nobody but recorded (see void_round).
        state["round_voided"] = gs.round_voided
        state["void_reason"] = gs.void_reason
        # #2559 Ghost League: die zweite Tabelle. Leer, solange niemand als
        # Geist geraten hat — dann zeigt der Fernseher den Block gar nicht, und
        # ein normales Spiel ohne Sudden Death sieht aus wie vorher.
        state["ghost_league"] = gs.ghost_league()
        # #2503: the encore offer, open only on the reveal of the
        # second-to-last round. ADMIN-ONLY (see ADMIN_ONLY_KEYS in
        # server/serializers.py): a room that has been shown "five more
        # rounds?" has effectively been asked, and a host who then declines is
        # overruling twenty people instead of making a call. `encore_rounds`
        # travels with it so the control names the number instead of hardcoding
        # a five the reserve may not cover.
        state["encore_available"] = gs.encore_available()
        # #3323: what a tap would really add (a short reserve gives fewer),
        # so "finish line to {total_rounds + encore_rounds}" is the tap result.
        state["encore_rounds"] = gs.encore_offer_rounds()
        # #2586: the host's "next round" row. Host-only, like the encore: the
        # room hears about a change when it lands, not while it is being made.
        state["next_round_settings"] = gs.next_round_settings()
        # #2746: wer zu dieser Runde zurueckgekommen ist. Eine Zeile auf dem
        # Fernseher, damit der Raum versteht, warum sich die Rangliste bewegt
        # hat — ohne sie sieht ein wieder auftauchender Name nach einem
        # Wertungsfehler aus. Nur der Uebergang wird gemeldet, nicht der
        # Zustand: wer die ganze Runde dabei war, steht hier nicht.
        state["returned_players"] = list(getattr(gs, "_returned_this_round", []))
        # Issue #1725: mirror the PLAYING-phase finale flags so the reveal card
        # can keep the "Finale ×2" / playoff badge visible.
        state["finale_double_active"] = gs.finale_double_enabled and gs.last_round
        state["finale_playoff_active"] = gs._finale_playoff_active
        # Filtered song info during REVEAL — exclude URIs, alt_artists, internal fields
        if gs.current_song:
            # #2588: der Fun Fact eines Covers nennt oft das Jahr des Originals —
            # direkt neben der Antwort, mit dem Melde-Knopf daneben. So entstand
            # #2587: „Randy Newman schrieb den Song 1972" stand neben der
            # richtigen Antwort 1986, und der Spieler meldete einen Fehler, der
            # keiner war.
            #
            # Variante D aus dem Design-Entwurf: der Hinweis erscheint **nur bei
            # echtem Widerspruch**, nicht bei jedem der 740 Cover-Eintraege — und
            # er nennt die Zahl, um die es geht, statt um sie herumzureden. Die
            # Erkennung laeuft hier und nicht im Client, weil `alt_artists`
            # bewusst nicht im Reveal-Payload steht (eine Zeile tiefer).
            state["song"] = {
                # Crate Digger: a boolean, deliberately NOT the URI. The host
                # can then offer "fix this song" at reveal (the pool is theirs
                # to correct), while the payload keeps upstream's rule that
                # players never receive playable URIs. The correction endpoint
                # resolves the entry from title+artist server-side.
                "is_library": bool(gs.current_song.get("uri_ma_library")),
                "artist": gs.current_song.get("artist", "Unknown"),
                "title": gs.current_song.get("title", "Unknown"),
                "year": gs.current_song.get("year"),
                "album_art": gs.current_song.get(
                    "album_art", "/beatify/static/img/no-artwork.svg"
                ),
                **fun_fact_fields(gs.current_song),
                # #4003: #2598 put this into the PLAYING frame's `admin_song`,
                # which no screen reads during the reveal, so neither the phone
                # nor the TV ever showed the hint. It belongs here, next to the
                # fun fact it explains, for every recipient.
                "cover_original_year": GameStateSerializer._cover_original_year(
                    gs.current_song
                ),
            }
            # #3982: chart position, certification and award count for the
            # reveal. REVEAL only: a chart peak or a "Diamond" is a clue to the
            # year, so it must not exist in any frame while the song is guessed.
            facts = song_facts(gs.current_song)
            if facts:
                state["song"]["facts"] = facts
        # Include reveal-specific player data (guesses, round_score, missed)
        state["players"] = GameStateSerializer.get_reveal_players_state(gs)
        # #2721: names that just received a Comeback Token. REVEAL only, and
        # only in the reveal it happened in. The field itself survives into the
        # next PLAYING phase (it is cleared at the *end* of a round), so
        # emitting it here rather than in the shared block is what keeps the
        # halftime moment from lingering over round 6.
        if gs.comeback_granted_this_round:
            state["comeback_granted_this_round"] = list(gs.comeback_granted_this_round)
        # #4002: who was handed a fresh sabotage token this round (#3881, every
        # 7th song). REVEAL only and only in the reveal it happened in, for the
        # TV's header pill; same reasoning as the comeback field above.
        if gs.sabotage_refilled_this_round:
            state["sabotage_refilled_this_round"] = list(
                gs.sabotage_refilled_this_round
            )
        # Issue #827: Sudden Death — names eliminated *this* round drive the
        # TV "OUT" takeover + the admin elimination highlight card.
        if gs.sudden_death_mode:
            state["eliminated_this_round"] = [
                p.name
                for p in gs.players.values()
                if p.eliminated and p.eliminated_round == gs.round
            ]
        # Leaderboard (Story 5.5)
        state["leaderboard"] = gs.get_leaderboard()
        # Round analytics (Story 13.3 AC4)
        if gs.round_analytics:
            state["round_analytics"] = gs.round_analytics.to_dict()
        # Game performance comparison (Story 14.4 AC2, AC3, AC4, AC6)
        # #3747: a round nobody played has nothing to compare, and the idle
        # banner already says so; "Excellent! +20.9 pts" next to it contradicts.
        game_performance = (
            gs.get_game_performance() if gs.round_had_engagement() else None
        )
        if game_performance:
            state["game_performance"] = game_performance
        # Song difficulty rating (Story 15.1 AC1, AC4)
        if gs.current_song:
            song_uri = get_playback_uri(gs.current_song)
            if song_uri:
                difficulty = gs.get_song_difficulty(song_uri)
                if difficulty:
                    state["song_difficulty"] = difficulty
        # Story 20.1: Artist challenge (reveal answer during REVEAL)
        ac = gs.get_artist_challenge_dict(include_answer=True)
        if ac is not None:
            state["artist_challenge"] = ac
        # Issue #28: Movie quiz challenge (reveal answer + results during REVEAL)
        mc = gs.get_movie_challenge_dict(include_answer=True)
        if mc is not None:
            state["movie_challenge"] = mc
        # #1180: Title & Artist challenge (reveal truth + per-player results)
        tac = gs.get_title_artist_challenge_dict(include_answer=True)
        if tac is not None:
            state["title_artist_challenge"] = tac
        # Story 20.9: Early reveal flag for client-side toast
        if gs.early_reveal:
            state["early_reveal"] = True
        # #1012 follow-up: idle-halt — a round where no one submitted holds on
        # REVEAL with playback stopped instead of auto-advancing. Surface this
        # so the REVEAL screen can show a clear "Game idle — tap Next round"
        # banner instead of looking generically stuck.
        if not gs.round_had_engagement():
            state["idle_halt"] = True
        # #1048: surface the auto-advance config + REVEAL entry timestamp so
        # the admin sticky-menu Next button can render a 1-Hz countdown
        # (deadline = reveal_started_at + reveal_auto_advance * 1000 ms).
        # Client falls back to the plain icon when these are missing or when
        # idle_halt is set.
        state["reveal_auto_advance"] = gs.reveal_auto_advance
        if gs.reveal_started_at is not None:
            state["reveal_started_at"] = gs.reveal_started_at
            # #3904: ``reveal_started_at`` is a server wall-clock epoch, so a
            # phone or TV with a skewed clock drew a countdown that jumped,
            # ended early or never ran. Also send the *relative* time left (as
            # ``seconds_remaining`` does for the round timer, #1662) so clients
            # anchor it to their own clock.
            if gs.reveal_auto_advance and gs.reveal_auto_advance > 0:
                state["reveal_remaining_ms"] = max(
                    0,
                    int(
                        gs.reveal_started_at
                        + gs.reveal_auto_advance * 1000
                        - gs._now() * 1000
                    ),
                )

    @staticmethod
    def _add_end_state(gs: GameState, state: dict[str, Any]) -> None:
        """Populate END-phase fields."""
        # Final leaderboard with all player stats (Story 5.6)
        state["leaderboard"] = gs.get_final_leaderboard()
        state["game_stats"] = {
            "total_rounds": gs.round,
            "total_players": len(gs.players),
        }
        # Include winner info — detect ties (#1402 B2: shared helper, single
        # source of truth with GameState.finalize_game).
        winners, top_score = gs.compute_winners()
        if winners:
            state["winner"] = {
                "name": ", ".join(w.name for w in winners),
                "score": top_score,
                "is_tie": len(winners) > 1,
            }
        # Game performance comparison for end screen (Story 14.4 AC5, AC6)
        game_performance = gs.get_game_performance()
        if game_performance:
            state["game_performance"] = game_performance
        # Superlatives - fun awards (Story 15.2)
        state["superlatives"] = gs.calculate_superlatives()
        # Issue #75: Game highlights reel
        state["highlights"] = gs.highlights_tracker.to_dict()
        # Issue #120: Shareable result cards
        from .share import build_share_data

        state["share_data"] = build_share_data(gs)

    @staticmethod
    def get_reveal_players_state(gs: GameState) -> list[dict[str, Any]]:
        """Build player state with reveal info for REVEAL phase.

        Returns:
            List of player dicts including guess, round_score, years_off,
            speed bonus data, streak bonus, and artist/movie/intro bonuses,
            sorted by total score descending.

        """
        players = []
        for p in gs.players.values():
            player_data = {
                "name": p.name,
                # ``player_id`` (== session_id) is the reconnect secret, so it
                # never goes into a broadcast row; rows are keyed by ``name``.
                "score": p.score,
                "streak": p.streak,
                "is_admin": p.is_admin,
                "connected": p.connected,
                "guess": p.current_guess,
                "round_score": p.round_score,
                "years_off": p.years_off,
                "missed_round": p.missed_round,
                # #3831: joined after this round's guessing phase (display only).
                "joined_after_round": p.joined_in_reveal and p.joined_round == gs.round,
                # Speed bonus data (Story 5.1)
                "base_score": p.base_score,
                "speed_multiplier": round(p.speed_multiplier, 2),
                # #3157: the pre-bet speed bonus exactly as the scorer awarded
                # it (round(), #1722). The client only sees the multiplier
                # rounded to two decimals and cannot recompute this.
                "speed_bonus": round(p.base_score * p.speed_multiplier) - p.base_score,
                # Streak bonus data (Story 5.2)
                "streak_bonus": p.streak_bonus,
                # Bet data (Story 5.3)
                "bet": p.bet,
                "bet_outcome": p.bet_outcome,
                # Missed round data (Story 5.4)
                "previous_streak": p.previous_streak,
                # Steal data (Story 15.3 AC4)
                "stole_from": p.stole_from,
                "was_stolen_by": p.was_stolen_by.copy() if p.was_stolen_by else [],
                "steal_available": p.steal_available,
                # #1666: Streak-Shield. `streak_shield` is the badge (an
                # unspent shield is held); `streak_shield_used` is the per-round
                # event that just absorbed a miss. Both are broadcast because a
                # shield nobody sees fire looks like a scoring bug — the player
                # answered wrong and their streak did not drop.
                "streak_shield": p.streak_shield,
                "streak_shield_used": p.streak_shield_used_this_round,
                # Issue #1724: True when this player's steal was handed to them
                # as a Comeback Token (catch-up grant), so the client can label
                # the reused steal UI as a comeback gift rather than a streak
                # unlock. Purely a cue — the steal itself is driven by
                # steal_available above.
                "comeback_token_granted": p.comeback_token_granted,
                # Issue #1665: Sabotage — who this player hit, and who hit them
                # with which rolled effect. Broadcast to everyone on purpose:
                # the "gotcha" only lands if the table can see it.
                "sabotage_available": p.sabotage_available,
                "sabotaged": p.sabotaged,
                "sabotaged_by": p.sabotaged_by,
                "sabotage_effect": p.sabotage_effect,
                # Issue #827: Sudden Death state
                "eliminated": p.eliminated,
                "eliminated_round": p.eliminated_round,
                # #2578: „sitzt dieses Stechen aus" ist etwas anderes als
                # „ist ausgeschieden". Ohne das eigene Feld zeigte der
                # Fernseher bei acht Spielern und zwei im Stechen sechs
                # Totenkoepfe.
                "playoff_spectator": p.playoff_spectator,
                # Issue #2324: the player's collected row — every song they
                # placed inside close_range, oldest first. Sent at REVEAL
                # because that is where it just grew ("you kept it"), and it
                # is the phase where the row is on screen. Copied so a client
                # payload can never alias the live player state.
                "collection": [dict(entry) for entry in p.collection],
                # #3322: same flags as get_players_state(). Without them the
                # phone host's guest list (#3304) cannot show a sit-out until
                # the next PLAYING broadcast.
                "sat_out_by_host": p.sat_out_by_host,
                "rejoin_requested": p.rejoin_requested,
            }
            # Story 20.4: Add artist bonus if challenge is enabled
            if gs.artist_challenge_enabled:
                player_data["artist_bonus"] = p.artist_bonus
            # #4284: only with the penalty on. A voided round cost nobody
            # anything, so it names no wrong pick either.
            if gs.artist_challenge_enabled and gs.artist_penalty_enabled:
                player_data["artist_penalty"] = p.artist_penalty
                player_data["artist_wrong_pick"] = (
                    None if gs.round_voided else p.artist_wrong_pick
                )
            # Issue #28: Add movie bonus if quiz is enabled
            if gs.movie_quiz_enabled:
                player_data["movie_bonus"] = p.movie_bonus
            # Issue #23: Add intro bonus if mode is enabled
            if gs.intro_mode_enabled:
                player_data["intro_bonus"] = p.intro_bonus
            players.append(player_data)
        # Sort by score descending for leaderboard preview
        players.sort(key=lambda p: p["score"], reverse=True)
        return players
