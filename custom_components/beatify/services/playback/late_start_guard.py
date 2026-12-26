"""Late-start / abandoned-start protection for Music Assistant playback (#3765).

Music Assistant can finish a play request long after Beatify gave up on it
(Spotify / Apple Music rate-limiter backoff). The late track then takes over
the speaker mid-round, or after the game has ended. ``LateStartGuard`` owns
everything that deals with that: the map of abandoned starts, the watcher on a
confirmed start (#3278), the check while the next start is still pending
(#3673) and the silence watch after a game (#3628) or during an error pause
(#4058).

It was extracted from ``MusicAssistantStrategy`` where it lived as ~15 loose
flags. The phase the guard is in is now an explicit :class:`GuardState`, and
the strategy drives it through transition methods. The guard knows nothing
about Home Assistant: every side effect (subscribe, stop, seek, re-issue)
goes through :class:`GuardHooks`.

Phases (``LateStartGuard.state``)::

    IDLE ──on_play_requested──▶ STARTING ──on_confirmed──▶ CONFIRMED
      ▲                            ▲                          │  ▲
      │                            │       late landing seen  ▼  │ own song
      │                            │                      CORRECTING  plays again
      └── watch window expired ────┴─────── on_play_requested (any phase)

    on_game_over() ─▶ GAME_OVER (until the next on_play_requested)

``IDLE`` means no start is in flight and no watcher is armed. ``CONFIRMED``
means a start was confirmed; whether a watcher is armed on top of it depends
on whether anything was abandoned (``watching``).
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import Enum
import logging
import re
import time
from typing import Any, ClassVar
import weakref

from homeassistant.core import callback

from ...library.ma_client import is_library_uri
from .uris import uri_match_tokens

_LOGGER = logging.getLogger(__name__)

# #3748: speaker states in which an abandoned start counts as having taken the
# speaker over. "idle"/"buffering" carry the late track's title while it loads.
_LANDING_STATES = ("playing", "buffering", "idle")

# #3278: how long a start Beatify gave up on can still land on the speaker.
#
# The #3101 cancel (stop + clear queue) does not reach a request that Music
# Assistant is still resolving: its provider sits in a rate-limiter backoff,
# and when that finally answers MA loads the track into whatever queue exists
# by then — the NEXT round's. Measured in the v4.8.6-rc2 live test with
# Spotify: the abandoned song took over the speaker 23 s after the skip and
# 48 s after it was requested, one second after the next round had been
# confirmed. MA's Apple Music limiter runs up to ~65 s. 120 s from the moment
# Beatify gave up covers both with room to spare; past it, an old request is
# not worth watching for.
#
# #3418: widened to 300 s. The v4.8.8-rc7 live test (Spotify, heavy rate
# limiting) saw an abandoned start land 184 s after Beatify gave up, 64 s past
# the old window, and the round was then scored against the wrong song.
MA_STALE_START_WINDOW = 300.0
# #3278: at most this many corrections per confirmed start, so a speaker that
# keeps flipping cannot turn the guard into a play_media loop.
MA_STALE_START_MAX_CORRECTIONS = 3
# #3628: at most this many stops by the post-game watch, so a speaker that
# keeps flipping cannot turn it into a media_stop loop.
MA_ENDGAME_MAX_STOPS = 10


_EDITION_RE = re.compile(r"[(\[].*?[)\]]")


def _base_title(text: str, normalize: Callable[[str], str]) -> str:
    """Title without edition suffixes ("(Remastered)", "- Radio Edit", "[Live]").

    #3814: Music Assistant reports "Don't Look Back In Anger (Remastered)" or
    "Bad (Edit)" for a track Beatify stored as "Don't Look Back In Anger" /
    "Bad", so the exact title + artist key never matched the abandoned start.
    """
    text = _EDITION_RE.sub(" ", text).split(" - ", 1)[0]
    return normalize(text).strip()


def _artists_overlap(a: str, b: str) -> bool:
    """Normalised artists equal, or one lists the other ("A, B" vs "A")."""
    return bool(a) and bool(b) and (a == b or a in b or b in a)


class GuardState(Enum):
    """Which phase the late-start guard is in."""

    IDLE = "idle"
    STARTING = "starting"
    CONFIRMED = "confirmed"
    CORRECTING = "correcting"
    GAME_OVER = "game_over"


@dataclass
class GuardHooks:
    """Everything the guard needs from the outside world.

    All members are called at use time, so the owner may rebind what they
    point to (and tests may patch it).
    """

    entity_id: Callable[[], str]
    audio_wanted: Callable[[], bool]
    track_state: Callable[[list[str], Callable[[Any], None]], Callable[[], None]]
    schedule: Callable[[Awaitable[Any]], Any]
    stop_entity: Callable[[str], Awaitable[None]]
    correct_stale_landing: Callable[[dict[str, Any]], Awaitable[None]]
    seek_entity: Callable[[float], Awaitable[None]]
    silence_after_correction: Callable[[], Awaitable[None]]


def song_key(song: dict[str, Any], normalize: Callable[[str], str]) -> str:
    """Identity of a song for the guard, independent of URI."""
    return (
        normalize(song.get("artist") or "").strip()
        + "|"
        + normalize(song.get("title") or "").strip()
    )


class LateStartGuard:
    """State machine around abandoned Music Assistant starts."""

    # #4047: the post-game watch outlives its game, and the next game builds a
    # new service with a new guard. Shared across guards so it can reach them
    # (#4095: and take over what an earlier one still watches for).
    _endgame_armed: ClassVar[weakref.WeakSet[LateStartGuard]] = weakref.WeakSet()
    _game_generation: ClassVar[int] = 0

    @classmethod
    def cancel_previous_game_watches(cls) -> None:
        """A new game starts: earlier games' watches are now on notice (#4047).

        They keep running until the new game requests its first song, which
        takes their abandoned starts over (#4095): a game that ends without
        playing anything must not leave an old request unguarded. Also bars
        earlier guards from arming a watch later (a start of the old game that
        is given up only now).
        """
        cls._game_generation += 1

    def __init__(
        self, hooks: GuardHooks, normalize: Callable[[str], str] | None = None
    ) -> None:
        self._hooks = hooks
        self._normalize = normalize or (
            # #4124: collapse whitespace runs, like _normalize_for_match.
            lambda text: " ".join(
                "".join(c if c.isalnum() else " " for c in text.lower()).split()
            )
        )
        self._state = GuardState.IDLE
        # #3278: starts Beatify gave up on that Music Assistant may still
        # deliver late — ``uri -> (when abandoned, song key)``. NOT reset per
        # song: the whole point is that they outlive the song they belonged to.
        self.abandoned_starts: dict[str, tuple[float, str]] = {}
        # #3278: the song being started or played now. An abandoned request
        # for another URI of the SAME song landing late is the right music.
        self.current_song_key: str | None = None
        # The confirmed-start watcher (#3278).
        self._watch_unsub: Callable[[], None] | None = None
        self._watch_timer: asyncio.TimerHandle | None = None
        self.corrections = 0
        # #3278: a correction made while the room was meant to be silent
        # (sample stop, pause) must be stopped again once it has loaded.
        self.stop_after_correction = False
        # #3678: when the round's song was confirmed, set while a correction
        # is re-issuing it: the re-issue restarts it at 0:00, so once it plays
        # again it is sought to the elapsed position. None = nothing to seek.
        self.resume_from: float | None = None
        # #3628: the watch that outlives the game.
        self._endgame_unsub: Callable[[], None] | None = None
        self._endgame_timer: asyncio.TimerHandle | None = None
        self.endgame_stops = 0
        self._endgame_live: dict[str, tuple[float, str]] = {}
        self._endgame_entities: list[str] = []
        self._endgame_generation = 0
        # #4047: the game this guard last started a song for.
        self._generation = LateStartGuard._game_generation

    # -- introspection ------------------------------------------------------

    @property
    def state(self) -> GuardState:
        return self._state

    @property
    def game_over(self) -> bool:
        """#3638: the guard neither arms nor re-issues while this is set."""
        return self._state is GuardState.GAME_OVER

    @property
    def watching(self) -> bool:
        """A confirmed-start watcher is subscribed."""
        return self._watch_unsub is not None

    @property
    def endgame_watching(self) -> bool:
        return self._endgame_unsub is not None

    def song_key(self, song: dict[str, Any]) -> str:
        return song_key(song, self._normalize)

    # -- abandoned-start map ------------------------------------------------

    def on_abandoned(self, uri: str, key: str) -> None:
        """Remember a play request Beatify gave up on (#3278).

        #3283: stamped with ``time.monotonic()``, not the event loop's clock.
        These entries are read from state-change listeners, and a reading that
        needs a loop must never be able to fail there.
        """
        self.abandoned_starts[uri] = (time.monotonic(), key)

    def forget(self, uri: str) -> None:
        """It landed: Music Assistant is done with that request."""
        self.abandoned_starts.pop(uri, None)

    def live_starts(self) -> dict[str, tuple[float, str]]:
        """Drop entries past MA_STALE_START_WINDOW and return the rest."""
        now = time.monotonic()
        self.abandoned_starts = {
            uri: entry
            for uri, entry in self.abandoned_starts.items()
            if now - entry[0] <= MA_STALE_START_WINDOW
        }
        return self.abandoned_starts

    def stale_start_in(
        self,
        content_id: str,
        own_tokens: list[str],
        title: str = "",
        artist: str = "",
    ) -> str | None:
        """The abandoned URI the speaker is now playing, if it is one (#3278).

        A track that carries a token of the URI we are playing right now is
        never stale, and a speaker that reports no ``media_content_id`` never
        triggers anything — so the normal path, with nothing abandoned,
        behaves exactly as before.

        #3447: Music Assistant can resolve an abandoned Spotify id to another
        id of the same recording (relinking), so the content id alone misses
        it. The speaker's title + artist, normalised exactly like the song key
        stored with the abandoned start, recognise it as well.

        #3772: Music Assistant can also report its own ``library://track/N``
        alias, which no URI token matches. The title + artist key covers it;
        when the alias comes without an artist, the title alone is compared to
        the title part of the stored key. The round's own song (current key)
        is never a candidate, so it cannot be mistaken for an abandoned one.
        """
        if not content_id:
            return None
        if own_tokens and any(token in content_id for token in own_tokens):
            return None
        played_key = (
            self.song_key({"title": title, "artist": artist})
            if title and artist
            else None
        )
        title_only = (
            self._normalize(title).strip()
            if title and not artist and is_library_uri(content_id)
            else None
        )
        current_title = (self.current_song_key or "").partition("|")[2]
        if title_only is not None and title_only == current_title:
            title_only = None  # the round's own song, whoever sings it
        for uri, (_, key) in self.live_starts().items():
            if key == self.current_song_key:
                continue
            if self._is_start(content_id, title, artist, played_key, uri, key):
                return uri
            if title_only and title_only == key.partition("|")[2]:
                return uri
        return None

    def _is_start(
        self,
        content_id: str,
        title: str,
        artist: str,
        played_key: str | None,
        uri: str,
        key: str,
    ) -> bool:
        """The speaker shows the request ``uri`` / ``key``: by id or by song."""
        if any(token in content_id for token in uri_match_tokens(uri)):
            return True
        return played_key is not None and (
            played_key == key or self._same_song(title, artist, key)
        )

    def _same_song(self, title: str, artist: str, key: str) -> bool:
        """#3814: ``title`` / ``artist`` is the song stored in ``key``, edition aside."""
        if not title or not artist:
            return False
        key_artist, _, key_title = key.partition("|")
        return _base_title(title, self._normalize) == _base_title(
            key_title, self._normalize
        ) and _artists_overlap(self._normalize(artist).strip(), key_artist)

    # -- transitions --------------------------------------------------------

    def on_play_requested(self) -> None:
        """A new start begins (any phase -> STARTING).

        It supersedes the previous start's watcher and owns the speaker, so
        the post-game watch goes too (#3628) and the game is no longer over
        (#3638). The abandoned list itself survives and is checked during the
        wait.
        """
        self._disarm_watch()
        self.corrections = 0  # #3673: cap is per start
        self._take_over_earlier_games()
        self.disarm_endgame()
        self._generation = LateStartGuard._game_generation
        self._state = GuardState.STARTING

    def _take_over_earlier_games(self) -> None:
        """Inherit what earlier games' watches on this speaker wait for (#4095).

        The requested song is left out: it is this game's own music (#4047).
        The original timestamps stay, so the window is not extended.
        """
        entity_id = self._hooks.entity_id()
        for guard in list(LateStartGuard._endgame_armed):
            if (
                guard._endgame_generation == LateStartGuard._game_generation
                or entity_id not in guard._endgame_entities
            ):
                continue
            for uri, entry in guard._endgame_live.items():
                if entry[1] != self.current_song_key:
                    self.abandoned_starts.setdefault(uri, entry)
            guard.disarm_endgame()

    def on_confirmed(self, uri: str, key: str, request: dict[str, Any] | None) -> None:
        """The start was confirmed: watch it for a late takeover (#3278).

        Music Assistant can finish a request Beatify gave up on long after the
        skip and swap the speaker to it mid-round — the room then hears one
        song while the reveal and the scores are for another. When that
        happens, the current round's request is issued again (and silenced
        again if Beatify had stopped the song in the meantime).

        Only armed when something was abandoned inside MA_STALE_START_WINDOW;
        an ordinary game never subscribes to anything here. No-op once the
        game is over (#3638).
        """
        if self.game_over:
            return
        self._state = GuardState.CONFIRMED
        # A late start of the SAME song (another URI candidate of it) is the
        # right music, so it is not something to correct.
        live = self.live_starts()
        for abandoned_uri in [u for u, (_, k) in live.items() if k == key]:
            del live[abandoned_uri]
        if not live or request is None:
            return

        own_tokens = uri_match_tokens(uri)
        request = dict(request)
        self.corrections = 0
        self.stop_after_correction = False
        self.resume_from = None
        confirmed_at = time.monotonic()

        # #3283: ``@callback`` makes Home Assistant run this in the event loop.
        # A plain function is handed to a ``SyncWorker`` thread instead, where
        # the stale check raised "no current event loop" on every call and the
        # correction below was never reached.
        @callback
        def _state_changed(ev) -> None:
            new_state = ev.data.get("new_state")
            if new_state is None or new_state.state not in _LANDING_STATES:
                return
            content_id = new_state.attributes.get("media_content_id") or ""
            # #3748: the abandoned song can take the speaker over while it is
            # still loading (idle / buffering, its title already set), cutting
            # the round's song before it ever reports "playing". Those states
            # only feed the stale check below.
            is_playing = new_state.state == "playing"
            if is_playing and self.stop_after_correction:
                if own_tokens and any(t in content_id for t in own_tokens):
                    self.stop_after_correction = False
                    self._state = GuardState.CONFIRMED
                    self._hooks.schedule(self._hooks.silence_after_correction())
                return
            if self.game_over:  # #3638: never re-issue into a finished game
                self.resume_from = None
                return
            if (
                is_playing
                and self.resume_from is not None
                and own_tokens
                and any(t in content_id for t in own_tokens)
            ):
                # #3678: the round's song is back, from 0:00. Put it where the
                # round is now.
                position = time.monotonic() - self.resume_from
                self.resume_from = None
                self._state = GuardState.CONFIRMED
                if position >= 1:
                    self._hooks.schedule(self._hooks.seek_entity(position))
                return
            title = new_state.attributes.get("media_title") or ""
            artist = new_state.attributes.get("media_artist") or ""
            stale = self.stale_start_in(content_id, own_tokens, title, artist)
            if stale is None:
                return
            self.forget(stale)
            if self.corrections >= MA_STALE_START_MAX_CORRECTIONS:
                return
            self.corrections += 1
            _LOGGER.warning(
                "MA: the abandoned start of %s took over %s while %s should be "
                "playing (now %r). Music Assistant finished the old request "
                "late — re-issuing the current song so the room hears the song "
                "that is scored. (#3278)",
                stale,
                self._hooks.entity_id(),
                uri,
                content_id,
            )
            audio_wanted = self._hooks.audio_wanted()
            self.stop_after_correction = not audio_wanted
            self.resume_from = confirmed_at if audio_wanted else None
            self._state = GuardState.CORRECTING
            self._hooks.schedule(self._hooks.correct_stale_landing(request))

        self._watch_unsub = self._hooks.track_state(
            [self._hooks.entity_id()], _state_changed
        )
        now = time.monotonic()
        remaining = max(MA_STALE_START_WINDOW - (now - w) for w, _ in live.values())
        self._watch_timer = asyncio.get_running_loop().call_later(
            remaining, self._disarm_watch
        )

    def on_state_while_starting(self, new_state: Any, own_tokens: list[str]) -> None:
        """An abandoned start landed while the NEXT start is still pending (#3673).

        The confirmed-start watcher only watches a *confirmed* start, and a
        new start disarms it. In the window between the two, the old watcher
        is gone and the new one not yet armed: the abandoned song took over
        the speaker for 1-2 s (live test v5.1.1-rc3, 17 s after the give-up,
        replacing round 9's track at its reveal). The current request is
        still in flight and will replace it, so nothing is re-issued: the
        stray track is stopped at once, within the same correction cap as the
        confirmed-start watcher.

        #3839: only a landing that is audible (``playing``) is stopped. An
        abandoned track that is merely loaded (``idle`` / ``buffering``) makes
        no sound, and the stop would be delivered to a speaker that by then
        holds the round's own song, leaving it loaded but never started (a
        silent round, the reveal auto-advancing after 2 s). The entry is kept,
        so the same track reaching ``playing`` is still stopped.
        """
        if (
            self.game_over
            or new_state is None
            or new_state.state not in _LANDING_STATES
        ):
            return
        if new_state.state != "playing":
            return
        attrs = new_state.attributes
        stale = self.stale_start_in(
            attrs.get("media_content_id") or "",
            own_tokens,
            attrs.get("media_title") or "",
            attrs.get("media_artist") or "",
        )
        if stale is None:
            return
        self.forget(stale)
        if self.corrections >= MA_STALE_START_MAX_CORRECTIONS:
            return
        self.corrections += 1
        _LOGGER.warning(
            "MA: the abandoned start of %s took over %s while the next song "
            "is still starting — stopping it so it is not heard. (#3673)",
            stale,
            self._hooks.entity_id(),
        )
        self._hooks.schedule(self._hooks.stop_entity(self._hooks.entity_id()))

    def on_game_over(self) -> None:
        """Game over or speaker retired: watch nothing any more (#3278).

        #3638: also marks the game as over, so a start confirmed afterwards
        (a ``play`` parked while the podium went up) cannot arm the watcher
        again, and a watcher that somehow survives never re-issues the song.
        The post-game silence watch is deliberately left alone: it is meant to
        outlive the game.
        """
        self._disarm_watch()
        self._state = GuardState.GAME_OVER
        self.abandoned_starts = {}

    # -- watcher teardown ---------------------------------------------------

    def _disarm_watch(self) -> None:
        """Stop watching the previous start (a new one begins, game over, expiry)."""
        if self._watch_unsub is not None:
            self._watch_unsub()
            self._watch_unsub = None
        if self._watch_timer is not None:
            self._watch_timer.cancel()
            self._watch_timer = None
        self.stop_after_correction = False
        self.resume_from = None
        if self._state in (GuardState.CONFIRMED, GuardState.CORRECTING):
            self._state = GuardState.IDLE

    # -- #3628: abandoned starts that land after the game ended -------------

    def disarm_endgame(self) -> None:
        """Stop the post-game silence watch (a new game starts, or it expired)."""
        if self._endgame_unsub is not None:
            self._endgame_unsub()
            self._endgame_unsub = None
        if self._endgame_timer is not None:
            self._endgame_timer.cancel()
            self._endgame_timer = None
        self._endgame_live = {}
        self._endgame_entities = []

    def arm_endgame(
        self, live: dict[str, tuple[float, str]], entities: list[str]
    ) -> None:
        """Keep a watch on ``entities`` that stops any abandoned song (#3628).

        ``live`` is the snapshot of abandoned starts taken when the game ended.
        The watch runs for the rest of MA_STALE_START_WINDOW. Arming again
        while it runs (#4033: a start given up after the game ended) keeps the
        songs it already watches for. No-op once a newer game exists (#4047).
        """
        if self._generation != LateStartGuard._game_generation:
            return
        live = {**self._endgame_live, **live}
        self.disarm_endgame()
        self._endgame_live = live
        self._endgame_entities = list(entities)
        self._endgame_generation = self._generation
        self.endgame_stops = 0

        @callback
        def _state_changed(ev) -> None:
            new_state = ev.data.get("new_state")
            if new_state is None or new_state.state != "playing":
                return
            if self.endgame_stops >= MA_ENDGAME_MAX_STOPS:
                return
            content_id = new_state.attributes.get("media_content_id") or ""
            title = new_state.attributes.get("media_title") or ""
            artist = new_state.attributes.get("media_artist") or ""
            # #4033: same matching as during the game. Music Assistant reports
            # "Title (Remastered 2007)" or a library:// alias for the song, and
            # an exact comparison let it play on without a word. Not
            # stale_start_in: the last song started is no exception here.
            played_key = (
                self.song_key({"title": title, "artist": artist})
                if title and artist
                else None
            )
            library_title = (
                self._normalize(title).strip()
                if title and not artist and is_library_uri(content_id)
                else None
            )
            if not any(
                self._is_start(content_id, title, artist, played_key, uri, key)
                or (library_title and library_title == key.partition("|")[2])
                for uri, (_, key) in live.items()
            ):
                _LOGGER.debug(
                    "MA: post-game watch leaves %r (%r - %r) alone (#4033)",
                    content_id,
                    artist,
                    title,
                )
                return
            self.endgame_stops += 1
            entity_id = ev.data.get("entity_id") or self._hooks.entity_id()
            _LOGGER.warning(
                "MA: an abandoned start landed on %s while no game was playing "
                "(now %r) — stopping it so the room stays silent. (#3628)",
                entity_id,
                content_id,
            )
            self._hooks.schedule(self._hooks.stop_entity(entity_id))

        self._endgame_unsub = self._hooks.track_state(entities, _state_changed)
        LateStartGuard._endgame_armed.add(self)
        now = time.monotonic()
        remaining = max(MA_STALE_START_WINDOW - (now - w) for w, _ in live.values())
        self._endgame_timer = asyncio.get_running_loop().call_later(
            remaining, self.disarm_endgame
        )
