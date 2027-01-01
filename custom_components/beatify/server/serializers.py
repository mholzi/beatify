"""Shared state serialization helpers for views and WebSocket handler.

Both the HTTP views and the WebSocket handler need to build JSON-serializable
dicts from game state.  This module centralises that logic so changes only
need to be made in one place (#352).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from custom_components.beatify.const import (
    DOMAIN,
    MEDIA_PLAYER_DOCS_URL,
    PLAYLIST_DOCS_URL,
    PROVIDER_MA_LIBRARY,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from custom_components.beatify.game.state import GameState

_LOGGER = logging.getLogger(__name__)


def get_game_state(hass: HomeAssistant) -> GameState | None:
    """Look up the active GameState from hass.data.

    Returns None when no game has been created yet.
    """
    return hass.data.get(DOMAIN, {}).get("game")


def build_state_message(game_state: GameState) -> dict[str, Any] | None:
    """Build the WebSocket ``state`` message dict.

    Returns ``{"type": "state", ...}`` ready to broadcast, or *None* when the
    game has not been initialised.
    """
    state = game_state.get_state()
    if state is None:
        return None
    return {"type": "state", **state}


# Placeholder shown to players for an answer field that is hidden until REVEAL.
REDACTED_PLACEHOLDER = "???"


# ---------------------------------------------------------------------------
# Player-visible state — an allowlist, not a denylist (#2634)
# ---------------------------------------------------------------------------
#
# The ``state`` broadcast carries ~59 top-level keys. Until #2634 the filtering
# was a denylist of two (``admin_song``, ``song.artist``/``song.title``), so
# every key added to the serializer reached the player sockets by default. That
# default produced two leaks — #1366 (``admin_song``) and #2550
# (``artist_challenge``) — each closed afterwards by widening the denylist.
#
# The direction is now reversed: a key reaches a player only if it is listed
# here, and ``tests/unit/test_player_state_allowlist_2634.py`` fails the build
# when the serializer grows a key that is in neither set. A new answer field is
# therefore a red CI run, not a line in someone's network tab.
#
# Adding a key here is a deliberate act: ask whether a guest holding the phone
# may see it *before* they guess.

#: Base keys, present in every phase (``GameStateSerializer.serialize``).
_PLAYER_VISIBLE_BASE = frozenset(
    {
        # ``type`` is the envelope from build_state_message; the HTTP
        # ``active_game`` payload has no envelope and simply never carries it.
        "type",
        "game_id",
        "phase",
        "player_count",
        "players",
        "language",
        "difficulty",
        "round_duration",
        # #4299: the "♪ Song" timer — a setting, not an answer.
        "song_timer",
        # #2958: the round cap the host chose; 0 = every song. A setting, not
        # an answer — it says nothing about the song being played.
        "max_rounds",
        "intro_mode_enabled",
        "artist_penalty_enabled",
        "closest_wins_mode",
        "rampup_order_enabled",
        "comeback_token_enabled",
        "sabotage_enabled",
        "sabotage_refill_enabled",
        "difficulty_bet_scaling_enabled",
        "bet_win_multiplier",
        "sudden_death_mode",
        "finale_double_enabled",
        "finale_tiebreaker_enabled",
        "title_artist_mode",
        # #3557: the Race variant of Title & Artist. A setting, not an answer.
        "title_artist_race_mode",
        "title_only_mode",
        "title_artist_choice_mode",
        "is_intro_round",
        "intro_stopped",
        "intro_splash_pending",
        # #3152: a setting and a "the music has stopped" flag — every guest in
        # the room can hear both.
        "sample_duration",
        "sample_stopped",
        # Which browser plays the previews ("tv" / "phone"), or None. The TV
        # page reads it for its "Sound on" prompt; it is about the room's
        # speaker, never the song.
        "browser_playback",
        "year_range",
    }
)

#: LOBBY / PLAYING / REVEAL round context.
_PLAYER_VISIBLE_ROUND = frozenset(
    {
        # #2586: "now 30s, hard" for the first round after the host changed it.
        # A setting everyone is about to play under, nothing about the song.
        "round_settings_notice",
        "join_url",
        # #4009: the TV lobby's "Last time" line — winner name(s), score,
        # playlist name and date of the last party game, nothing else from the
        # history. The TV prints it for the whole room, so a guest's phone
        # holding the same four values reveals nothing new; phones do not
        # render it. Says nothing about the song being played.
        "last_game",
        "round",
        "total_rounds",
        "last_round",
        "songs_remaining",
        # #3053: the host's "Stop song" chip is shown to the whole room, and a
        # phone that reloads mid-round has to be able to rebuild it. A boolean
        # about playback, not about the answer.
        "song_stopped",
        # #2559: die Geister-Liga. Fuer JEDEN sichtbar, und das ist der Punkt
        # der gewaehlten Variante: die Geister sollen etwas zu gewinnen haben,
        # das der Raum sieht. Sie verraet nichts ueber den laufenden Song — es
        # sind Punkte vergangener Runden — und beeinflusst das Spiel nicht.
        "ghost_league",
        "deadline",
        "server_now_ms",
        "seconds_remaining",
        "finale_double_active",
        "finale_playoff_active",
        "submitted_count",
        "all_submitted",
        # The song card. Its *contents* are filtered separately during PLAYING —
        # see PLAYING_SONG_PLAYER_KEYS below.
        "song",
        "leaderboard",
        # The three challenge blocks are built with ``include_answer=False``
        # during PLAYING and ``include_answer=True`` at REVEAL, so the answer
        # gating lives in the challenge managers, not here.
        "artist_challenge",
        "movie_challenge",
        "title_artist_challenge",
        # #2557: the host renders the volume, but the frame goes to everyone.
        "volume_level",
        # #2649: same shape as volume_level — every client gets it, the host's
        # phone is the only surface that renders it.
        "party_lights",
    }
)

#: PAUSED-phase recovery banner.
_PLAYER_VISIBLE_PAUSED = frozenset(
    {
        "pause_reason",
        # #2645: the host's phone is a player socket too, and its pause screen
        # renders off this. It names a phase, never an answer.
        "paused_from",
        "last_error_detail",
        "last_error_kind",
        "provider",
        "media_player",
    }
)

#: REVEAL-phase result surface. Everything here is public by the time it is
#: sent — REVEAL is the moment the answer becomes common knowledge.
_PLAYER_VISIBLE_REVEAL = frozenset(
    {
        "eliminated_this_round",
        # #2721: who was handed a Comeback Token. Public on purpose — the whole
        # point is that the room hears a reason instead of watching a steal
        # appear out of nowhere.
        "comeback_granted_this_round",
        # #4002: who got a fresh sabotage token this round. Public like the
        # comeback names: each phone already shows its own 💣 coming back.
        "sabotage_refilled_this_round",
        "round_analytics",
        "game_performance",
        "song_difficulty",
        "early_reveal",
        "idle_halt",
        # #2646: the host dropped this round instead of scoring it. Every phone
        # in the room has to say so — a guest who answered and sees no points is
        # otherwise looking at what reads like a scoring bug. It reveals nothing
        # about the song: by REVEAL the round is over either way.
        "round_voided",
        # #2746: who came back to this round. The room is the audience for this
        # one — a name reappearing on the leaderboard without a word looks like
        # a scoring bug, and the guest who returned deserves to see their own
        # return acknowledged rather than only the host's screen knowing.
        "returned_players",
        "reveal_auto_advance",
        "reveal_started_at",
        "reveal_remaining_ms",  # #3904
    }
)

#: END-phase podium.
_PLAYER_VISIBLE_END = frozenset(
    {
        "game_stats",
        "winner",
        "superlatives",
        "highlights",
        "share_data",
    }
)

#: Every top-level key a non-admin socket may receive.
PLAYER_VISIBLE_KEYS: frozenset[str] = (
    _PLAYER_VISIBLE_BASE
    | _PLAYER_VISIBLE_ROUND
    | _PLAYER_VISIBLE_PAUSED
    | _PLAYER_VISIBLE_REVEAL
    | _PLAYER_VISIBLE_END
)

#: Top-level keys that stay on the spectator-admin socket. Listing a key here
#: rather than simply leaving it out of the allowlist is what makes the
#: completeness test meaningful: an unlisted key is an oversight, a listed one
#: is a decision.
ADMIN_ONLY_KEYS: frozenset[str] = frozenset(
    {
        # #648/#1366: the year answer, the fun facts and the library URI.
        "admin_song",
        # #4210: speaker and playlist paths of a lobby opened outside the admin
        # page, for the host's home card.
        "own_setup",
        # #2646: what ending the round right now would cost — including the name
        # of the player Sudden Death would cut. That is the host's decision to
        # make, and putting "Tom is eliminated" on Tom's phone a moment before
        # it might not happen would be worse than useless.
        "admin_round_end_preview",
        # #2646: the reason chip the host picked. Recorded for later, shown to
        # nobody: the room does not need to be told the host called the song a
        # cover, and nothing has been promised about where the report goes.
        "void_reason",
        # #2503: whether the encore offer is open, and how many rounds it
        # would add. The host's decision, and it must not appear on the guests'
        # phones while it is still being made — a room that has been shown
        # "five more rounds?" has effectively been asked, and a host who then
        # declines is overruling twenty people instead of making a call.
        "encore_available",
        "encore_rounds",
        # #2586: what the host has picked for the next round, undecided until
        # the round starts. The room gets `round_settings_notice` instead.
        "next_round_settings",
    }
)

#: #3303: the admin-only keys the host gets on their OWN phone when they play
#: along. The host's phone is a player socket, so it receives the redacted copy
#: — never the admin copy, which carries the round's answer. The encore offer
#: (#2503) is the host's decision, not a secret about the song, so the host's
#: player socket gets it on top of the redacted copy. #2586 adds the next-round
#: settings and #4109 the "End round" numbers for the same reason: a host
#: decision, no secret about the song. Guests never get any of them. Must stay
#: a subset of :data:`ADMIN_ONLY_KEYS`.
HOST_PLAYER_KEYS: frozenset[str] = frozenset(
    {
        "admin_round_end_preview",
        "encore_available",
        "encore_rounds",
        "next_round_settings",
    }
)


def state_for_host_player(
    message: dict[str, Any], player_copy: dict[str, Any]
) -> dict[str, Any]:
    """Return the payload for a player socket whose player ``is_admin`` (#3303).

    ``player_copy`` is the result of :func:`redact_state_for_player` for
    ``message``. The return value is that copy plus whichever
    :data:`HOST_PLAYER_KEYS` ``message`` carries — nothing else from the admin
    copy. When ``message`` carries none of them, ``player_copy`` itself is
    returned so the broadcast path serializes no third variant.

    #4109: this host is also a contestant, so the round-end preview arrives
    without the name of the player Sudden Death would cut. The card then says
    that somebody is eliminated, from ``elimination_possible``.
    """
    if not isinstance(message, dict) or not isinstance(player_copy, dict):
        return player_copy
    extra = {key: message[key] for key in HOST_PLAYER_KEYS if key in message}
    if not extra:
        return player_copy
    preview = extra.get("admin_round_end_preview")
    if isinstance(preview, dict):
        extra["admin_round_end_preview"] = {**preview, "eliminated": None}
    return {**player_copy, **extra}


def host_player_sockets(game_state: Any) -> set[Any]:
    """Return the sockets of players with ``is_admin`` — the host's phone (#3303).

    Spectator admin sockets are not players and are not included; they get the
    full admin copy through ``is_admin_socket``.
    """
    players = getattr(game_state, "players", None)
    if not isinstance(players, dict):
        return set()
    return {
        p.ws
        for p in players.values()
        if getattr(p, "is_admin", False) and getattr(p, "ws", None) is not None
    }


#: Keys of the PLAYING-phase ``song`` sub-dict a player may receive. The song
#: card is where the answer lives, so it gets the same default-deny treatment
#: one level down: a ``year`` accidentally added to the PLAYING payload would
#: otherwise be the answer, printed, before anyone guesses.
#:
#: The REVEAL ``song`` is deliberately NOT filtered — by then the year, the fun
#: facts and the cover hint are the point of the screen.
PLAYING_SONG_PLAYER_KEYS: frozenset[str] = frozenset(
    {
        "artist",
        "title",
        "album_art",
    }
)

# Keys already reported as unclassified, so the warning below fires once per
# key per process instead of once per broadcast.
_UNCLASSIFIED_SEEN: set[str] = set()


def redact_state_for_player(message: dict[str, Any]) -> dict[str, Any]:
    """Return a player-safe copy of a ``state`` / ``metadata_update`` message.

    The full broadcast payload built by :func:`build_state_message` carries the
    round's answers so the spectator admin / TV can display them. Those frames
    are broadcast identically to every connection, so a player could read the
    answer straight off the WebSocket before guessing (#1366).

    Three things happen here:

    * **Top-level allowlist (#2634).** Only :data:`PLAYER_VISIBLE_KEYS` survive.
      Anything else is dropped — including, by name, :data:`ADMIN_ONLY_KEYS`
      (``admin_song``: the year answer, the fun facts, the library URI). A key
      in neither set is dropped *and* logged, and fails the build in
      ``tests/unit/test_player_state_allowlist_2634.py``.
    * **Song allowlist during PLAYING.** The ``song`` card is reduced to
      :data:`PLAYING_SONG_PLAYER_KEYS`. The REVEAL card is untouched.
    * **Answer masking.** When ``title_artist_mode`` is active and the game is
      still ``PLAYING``, ``song.artist`` / ``song.title`` ARE the answers being
      guessed, so they become :data:`REDACTED_PLACEHOLDER`. ``album_art`` stays
      — players need it to play along. An artist challenge (#2550) masks
      ``song.artist`` alone; the title is not part of that challenge.

    The input is never mutated. When nothing needs changing the *same object* is
    returned, which the broadcast path relies on to serialize a payload once
    instead of twice (#1711).
    """
    if not isinstance(message, dict):
        return message

    playing_with_song = message.get("phase") == "PLAYING" and isinstance(
        message.get("song"), dict
    )
    redact_song = bool(message.get("title_artist_mode")) and playing_with_song
    # #2550: an artist challenge asks players to name the artist, so during
    # PLAYING `song.artist` is the answer just as much as in title_artist_mode.
    # No client renders it, but the frame is on every player socket and the
    # network tab is enough to read it.
    redact_artist_only = (
        not redact_song
        and playing_with_song
        and isinstance(message.get("artist_challenge"), dict)
    )

    stripped = [key for key in message if key not in PLAYER_VISIBLE_KEYS]
    song_stripped = (
        [key for key in message["song"] if key not in PLAYING_SONG_PLAYER_KEYS]
        if playing_with_song
        else []
    )
    if (
        not stripped
        and not song_stripped
        and not redact_song
        and not redact_artist_only
    ):
        return message

    for key in stripped:
        if key in ADMIN_ONLY_KEYS or key in _UNCLASSIFIED_SEEN:
            continue
        _UNCLASSIFIED_SEEN.add(key)
        _LOGGER.warning(
            "State key %r is in neither PLAYER_VISIBLE_KEYS nor ADMIN_ONLY_KEYS "
            "(server/serializers.py) — it is being withheld from players. If it "
            "belongs on a player screen, add it to the allowlist (#2634).",
            key,
        )

    redacted = {
        key: value for key, value in message.items() if key in PLAYER_VISIBLE_KEYS
    }
    if playing_with_song:
        song = {
            key: value
            for key, value in message["song"].items()
            if key in PLAYING_SONG_PLAYER_KEYS
        }
        if redact_song:
            song["artist"] = REDACTED_PLACEHOLDER
            song["title"] = REDACTED_PLACEHOLDER
        elif redact_artist_only:
            song["artist"] = REDACTED_PLACEHOLDER
        redacted["song"] = song
    return redacted


def build_status_response(
    hass: HomeAssistant,
    *,
    version: str,
    media_players: list[dict[str, Any]],
    playlists: list[dict[str, Any]],
    media_player_twin_remap: dict[str, str] | None = None,
    saved_setup: dict[str, Any] | None = None,
    redact_answers: bool = False,
) -> dict[str, Any]:
    """Build the admin ``/api/status`` JSON payload.

    Centralises the status dict so the admin view and any future consumer
    assemble the same shape.

    ``media_player_twin_remap`` (#1627 follow-up) maps each native-platform
    media_player entity_id to the Music Assistant twin for the same physical
    speaker. The admin frontend uses it to heal a stale saved selection that
    points at a now-hidden native twin (see ``ensureMediaPlayerHydrated`` in
    ``mix.js``). Defaults to an empty map.

    ``saved_setup`` (#1663) is the host's persisted setup blob (speaker + game
    settings) or ``None``. It drives ``setup_complete`` — the server-side
    replacement for the localStorage-only "is configured?" check that made a
    configured instance look unconfigured on a new device.

    ``redact_answers`` (#2332) strips the round's answers out of
    ``active_game`` for a caller who has not proved they are the host. The
    #1366 redaction existed but was wired only into the WebSocket path, so an
    unauthenticated HTTP GET returned ``admin_song.year`` — the answer — to
    anyone who could reach the port. Players are unauthenticated by design and
    on the same network, so that is one browser tab, silently, with nothing in
    the log.
    """
    data = hass.data.get(DOMAIN, {})
    game_state: GameState | None = data.get("game")

    active_game = None
    if game_state and game_state.game_id:
        active_game = game_state.get_state()
        # #2332: same treatment the WebSocket broadcast already gets. Callers
        # without host rights now get build_public_status_response instead;
        # this stays as a second line for any caller that opts in.
        if redact_answers and isinstance(active_game, dict):
            active_game = redact_state_for_player(active_game)

    has_music_assistant = any(
        entry.domain == "music_assistant"
        for entry in hass.config_entries.async_entries()
    )

    return {
        "version": version,
        "media_players": media_players,
        "media_player_twin_remap": media_player_twin_remap or {},
        "playlists": playlists,
        "playlist_dir": data.get("playlist_dir", ""),
        "playlist_docs_url": PLAYLIST_DOCS_URL,
        "media_player_docs_url": MEDIA_PLAYER_DOCS_URL,
        "active_game": active_game,
        "has_music_assistant": has_music_assistant,
        # #1663: server-side setup flag. "Configured" means a speaker was saved
        # AND at least one playlist was picked — mirrors the frontend
        # isConfigured() check, but survives a device/browser switch.
        "setup_complete": _is_setup_complete(saved_setup),
        "saved_setup": saved_setup,
    }


def build_public_status_response(
    *,
    version: str,
    playlists: list[dict[str, Any]],
    saved_setup: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the reduced ``/api/status`` payload for a caller without host rights.

    The admin screen and the wizard call the endpoint with the host's Home
    Assistant token and get :func:`build_status_response`. Everyone else gets
    only what a guest page could use: the version, whether setup is done, and
    the playlist names. No speaker list, no saved setup, no server paths and
    no running game.
    """
    return {
        "version": version,
        "setup_complete": _is_setup_complete(saved_setup),
        "playlists": [
            {
                "name": meta.get("name"),
                "song_count": meta.get("song_count", 0),
                "source": meta.get("source"),
            }
            for meta in playlists
            if isinstance(meta, dict)
        ],
    }


def _is_setup_complete(saved_setup: dict[str, Any] | None) -> bool:
    """True when the persisted setup can actually start a game.

    That normally means a speaker plus at least one playlist. Crate Digger
    (``ma_library``) GENERATES its playlist from the host's own library at
    game start, so it never selects one — requiring a playlist there reported
    "You haven't set up yet" to hosts who had completed the wizard.
    """
    if not isinstance(saved_setup, dict):
        return False
    if not saved_setup.get("last_player"):
        return False
    settings = saved_setup.get("game_settings")
    if not isinstance(settings, dict):
        return False
    # The persisted blob writes `provider` (the wizard) — `selectedProvider`
    # is only the in-memory name on the admin page. Accept either.
    if PROVIDER_MA_LIBRARY in (
        settings.get("provider"),
        settings.get("selectedProvider"),
    ):
        return True
    playlists = settings.get("selectedPlaylists")
    return isinstance(playlists, list) and len(playlists) > 0


def build_game_status_response(
    game_state: GameState | None,
    game_id: str | None,
    rejoin: bool = False,
) -> dict[str, Any]:
    """Build the ``/api/game-status`` JSON payload.

    Returns a dict with ``exists``, ``phase``, and ``can_join`` keys.

    #2947: a request for the game the current one replaced through a rematch
    answers for the current game and adds its ``game_id``, so a guest who
    arrived during the podium can follow the host into the rematch lobby. The
    id is not a secret — the QR code on the TV shows it to the whole room.

    #3794: ``rejoin`` is sent by the "Join again" button on the "This game has
    ended" screen. The game that phone played is gone (restart or reset), the
    new one has a fresh id, so the same redirect applies to whatever game is
    open now. Only on that explicit tap: a stale link opened by hand still
    answers ``exists: false``.
    """
    redirected = (
        bool(game_id)
        and game_state is not None
        and bool(game_state.game_id)
        and (
            getattr(game_state, "rematched_from_game_id", None) == game_id
            or (rejoin and game_state.game_id != game_id)
        )
    )
    if redirected:
        game_id = game_state.game_id
    if not game_id or not game_state or game_state.game_id != game_id:
        return {
            "exists": False,
            "phase": None,
            "can_join": False,
        }

    phase = game_state.phase.value
    # #2549: PAUSED accepts joins too — add_player only rejects END, and an
    # admin phone whose screen locked pauses the game after a 5s grace period
    # (#841), which is a common window for a guest to be scanning the QR code.
    # Without PAUSED here they were told "game in progress, try again in a
    # moment" and had to keep retrying by hand against a server that would have
    # let them straight in.
    can_join = phase in ("LOBBY", "PLAYING", "REVEAL", "PAUSED")

    payload: dict[str, Any] = {
        "exists": True,
        "phase": phase,
        "can_join": can_join,
    }
    if redirected:
        payload["game_id"] = game_state.game_id
    return payload
