"""Who won last time (#4009).

Every finished game is stored with winner, score, playlist and date
(``StatsService.record_game``), but no screen showed it. Two readers now:

* the TV lobby gets ONE line about the last party game, via ``last_game`` in
  the LOBBY state payload. The TV has no HA login, and the guests' phones get
  the same payload, so the field carries only what that line prints — the
  winner name(s), the score, the playlist's display name and the date — and
  nothing else from the history.
* the analytics page lists the last ten games through ``/beatify/api/stats``,
  which stays behind the HA admin login. The rows get the same playlist display
  name as the TV line.

What is stored and what that means here:

* ``playlist`` is only the FILE NAME of the first playlist (``80er-hits``), or
  ``unknown`` for a library game with no playlist file. The display name comes
  from the playlist's own ``name`` when the file still exists, else the file
  name is prettified; ``unknown`` has no playlist part at all.
* ``winner`` is one string; a tie is stored as ``"Mia, Tom"``. It is split at
  ``", "`` — a name that itself contains ``", "`` would show as two names,
  which is the price of not rewriting the stored entries.
* one-player games carry ``solo: true`` (#3491). They say nothing about the
  household, so the TV line skips them and names the last party game instead.
* a line about a game more than ``LAST_GAME_MAX_AGE_DAYS`` ago is not news, so
  the TV shows nothing then.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

from custom_components.beatify.const import DOMAIN

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

#: Older than this, the TV lobby says nothing about the last game.
LAST_GAME_MAX_AGE_DAYS = 30

#: How far back the TV line looks past solo games for the last party game.
_LAST_GAME_LOOKBACK = 50

#: The stored playlist value of a game without a playlist file (library games).
_NO_PLAYLIST = "unknown"

#: The stored winner value of a game without a winner.
_NO_WINNER = "Unknown"


def prettify_playlist_slug(slug: str) -> str:
    """Readable name from a playlist file name: ``80er-hits`` -> ``80er Hits``."""
    words = slug.replace("_", " ").replace("-", " ").split()
    return " ".join(w[:1].upper() + w[1:] for w in words)


def playlist_display_name(slug: Any, names_by_stem: dict[str, str]) -> str | None:
    """The display name for a stored playlist value, or None for "no playlist".

    ``names_by_stem`` maps playlist file stems to the playlist's own ``name``
    (see :func:`async_playlist_names`).
    """
    if not isinstance(slug, str):
        return None
    slug = slug.strip()
    if not slug or slug == _NO_PLAYLIST:
        return None
    name = names_by_stem.get(slug)
    if isinstance(name, str) and name.strip():
        return name.strip()
    return prettify_playlist_slug(slug) or None


def split_winners(winner: Any) -> list[str]:
    """``"Mia, Tom"`` -> ``["Mia", "Tom"]``; empty for no winner."""
    if not isinstance(winner, str):
        return []
    names = [n.strip() for n in winner.split(", ")]
    names = [n for n in names if n]
    if names == [_NO_WINNER]:
        return []
    return names


def _parse_date(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _is_solo(game: dict[str, Any]) -> bool:
    if game.get("solo"):
        return True
    count = game.get("player_count")
    return isinstance(count, int) and count <= 1


def pick_last_game(
    history: list[dict[str, Any]],
    names_by_stem: dict[str, str],
    now: datetime | None = None,
) -> dict[str, Any] | None:
    """The TV lobby line's data, from a newest-first history, or None.

    Skips solo games; returns None when the newest party game is older than
    ``LAST_GAME_MAX_AGE_DAYS``, has no winner or nobody scored (#4034). The
    returned dict
    is the whole payload: winners, score, playlist display name (or None) and the ISO date.
    """
    now = now or datetime.now(timezone.utc)
    for game in history:
        if not isinstance(game, dict) or _is_solo(game):
            continue
        played = _parse_date(game.get("date"))
        if played is None or now - played > timedelta(days=LAST_GAME_MAX_AGE_DAYS):
            return None
        winners = split_winners(game.get("winner"))
        if not winners:
            return None
        score = game.get("winner_score")
        # Nobody scored: there is no result to announce, not a "tie on 0".
        if not isinstance(score, int) or score <= 0:
            return None
        return {
            "winners": winners,
            "score": score,
            "playlist": playlist_display_name(game.get("playlist"), names_by_stem),
            "date": played.isoformat(),
        }
    return None


async def async_playlist_names(hass: HomeAssistant) -> dict[str, str]:
    """Map playlist file stems to their display names (memoised discovery)."""
    from custom_components.beatify.game.playlist import (  # noqa: PLC0415
        async_discover_playlists_detailed,
    )

    try:
        metas, _songs = await async_discover_playlists_detailed(hass)
    except Exception:  # noqa: BLE001 — a missing name only costs prettiness
        _LOGGER.debug("Playlist discovery failed; using file names", exc_info=True)
        return {}
    names: dict[str, str] = {}
    for meta in metas:
        path = meta.get("path")
        name = meta.get("name")
        if isinstance(path, str) and isinstance(name, str) and name.strip():
            names.setdefault(Path(path).stem, name.strip())
    return names


async def async_build_last_game(hass: HomeAssistant) -> dict[str, Any] | None:
    """The ``last_game`` lobby field for the current stats, or None."""
    stats = hass.data.get(DOMAIN, {}).get("stats")
    if stats is None:
        return None
    try:
        history = await stats.get_history(limit=_LAST_GAME_LOOKBACK)
    except Exception:  # noqa: BLE001 — the lobby must open regardless
        _LOGGER.debug("Could not read game history for the lobby", exc_info=True)
        return None
    if not isinstance(history, list) or not history:
        return None
    return pick_last_game(history, await async_playlist_names(hass))


async def async_refresh_last_game(hass: HomeAssistant, game_state: Any) -> None:
    """Set ``game_state.last_game`` for a lobby that just opened."""
    game_state.last_game = await async_build_last_game(hass)


async def async_history_with_names(
    hass: HomeAssistant, history: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Copy of ``history`` with a ``playlist_name`` on every entry."""
    names = await async_playlist_names(hass) if history else {}
    return [
        {**game, "playlist_name": playlist_display_name(game.get("playlist"), names)}
        for game in history
    ]
