"""Notice that the speaker has moved on from the round's song (#4340).

"The song ended" used to mean "the speaker stopped playing". A queue that
goes on by itself (Music Assistant's "Don't stop the music", a speaker's
autoplay) never stops: it plays the next track instead. This watch remembers
the round's track as the speaker reports it and says when a different one has
taken its place.

It only speaks up once the speaker was seen with the requested track, so stale
metadata of the previous song can never end a round.
"""

from __future__ import annotations

from typing import Any

from .music_assistant import (
    _artist_matches,
    _normalize_for_match,
    _titles_plausibly_match,
)
from .uris import uri_match_tokens

# A jump back to the start of the same track (repeat): the speaker was at least
# this far in, and now reports at most _RESTART_MAX_POSITION seconds.
_RESTART_MIN_PREVIOUS = 30.0
_RESTART_MAX_POSITION = 5.0


def _text(value: Any) -> str:
    return value if isinstance(value, str) else ""


class TrackWatch:
    """The identity of one round's track on one speaker."""

    def __init__(self) -> None:
        self.start(None, None)

    def start(self, song: dict[str, Any] | None, uri: str | None) -> None:
        """Forget the previous round and expect *song*."""
        self._title = _text((song or {}).get("title"))
        self._artist = _text((song or {}).get("artist"))
        self._tokens = uri_match_tokens(uri) if uri else []
        self._seen: tuple[str, str] | None = None  # (content_id, title)
        self._position: float | None = None
        self._watch_position = True

    def hold_position(self) -> None:
        """Beatify stopped or resumed the speaker: its position may restart."""
        self._watch_position = False

    def left_track(self, state: Any) -> bool:
        """True once *state* shows something other than the round's track."""
        if state is None or state.state not in ("playing", "buffering"):
            return False
        content_id = _text(state.attributes.get("media_content_id"))
        title = _text(state.attributes.get("media_title"))
        artist = _text(state.attributes.get("media_artist"))
        position = state.attributes.get("media_position")
        if not isinstance(position, (int, float)):
            position = None

        requested_id = any(token in content_id for token in self._tokens)
        requested = requested_id or (
            _titles_plausibly_match(self._title, title)
            and _artist_matches(self._artist, artist)
        )
        if self._seen is None:
            if requested:
                self._seen = (content_id, title)
                self._position = position
            return False

        seen_id, seen_title = self._seen
        if content_id and seen_id:
            same = (
                content_id == seen_id
                or requested
                or not title
                or _normalize_for_match(title) == _normalize_for_match(seen_title)
            )
        else:
            same = requested or not title or _titles_plausibly_match(seen_title, title)
        if not same:
            return True

        if (
            self._watch_position
            and position is not None
            and self._position is not None
            and self._position >= _RESTART_MIN_PREVIOUS
            and position <= _RESTART_MAX_POSITION
        ):
            return True
        if position is not None:
            self._position = position
        return False
