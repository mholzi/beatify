"""Playlist-related HTTP views for Beatify."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import re
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

from aiohttp import ClientError, web
from homeassistant.components.http import HomeAssistantView
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.beatify.const import DOMAIN
from custom_components.beatify.game.playlist import (
    async_discover_playlists,
    build_next_playlist_tiles,
    get_playlist_directory,
    playlist_rel_path,
    summarize_rejected_songs,
    validate_playlist,
)
from custom_components.beatify.server.base import (
    RateLimitMixin,
    _json_error,
)
from custom_components.beatify.server.companion_auth import is_authorized_http

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

# Labels that mean a closed request was turned down rather than delivered.
_DECLINED_LABELS = frozenset(
    {"declined", "wont-fix", "wontfix", "duplicate", "invalid"}
)
# Optional vX.Y.Z label the maintainer may add to record the shipping release.
_VERSION_LABEL_RE = re.compile(r"^v?(\d+\.\d+\.\d+\S*)$")


def _issue_to_status(
    state: str, state_reason: str, labels: list[str]
) -> tuple[str, str | None]:
    """Map a GitHub issue's state + close reason + labels to a request status.

    The issue STATE is the source of truth, not a specific label: any
    closed request issue counts as delivered unless it was closed as "not
    planned" or carries a decline label. This is deliberate — the old
    browser poller only recognised a `playlist-ready` + `vX.Y.Z` label
    pair, so requests the maintainer closed with `approved` (the actual
    habit) never advanced past "submitted".

    Honouring GitHub's `not_planned` close reason (follow-up to #970) means
    a maintainer can decline a request just by closing it that way — a
    declined request would otherwise show the user a misleading "ready"
    status unless a decline label was added by hand. Returns
    (status, release_version | None).
    """
    if state != "closed":
        return "pending", None
    if state_reason == "not_planned" or any(
        label.lower() in _DECLINED_LABELS for label in labels
    ):
        return "declined", None
    version: str | None = None
    for label in labels:
        match = _VERSION_LABEL_RE.match(label.strip())
        if match:
            version = match.group(1)
            break
    return "ready", version


def _classify_failure(status: int, headers: Any) -> str | None:
    """Classify a non-200 GitHub response, or None if it is transient."""
    if status in (404, 410):
        return "gone"
    if status in (403, 429):
        try:
            remaining = headers.get("X-RateLimit-Remaining")
            retry_after = headers.get("Retry-After")
        except AttributeError:
            remaining = retry_after = None
        if status == 429 or retry_after is not None or str(remaining) == "0":
            return "rate_limited"
        return "forbidden"
    return None


def _reset_epoch(headers: Any) -> float | None:
    """Epoch seconds at which GitHub says the rate limit resets, if known."""
    try:
        retry_after = headers.get("Retry-After")
        if retry_after is not None:
            return datetime.now(timezone.utc).timestamp() + float(retry_after)
        reset = headers.get("X-RateLimit-Reset")
        if reset is not None:
            return float(reset)
    except (AttributeError, TypeError, ValueError):
        pass
    return None


class PlaylistRequestsView(RateLimitMixin, HomeAssistantView):
    """API for managing playlist requests (Story 44).

    Stores requests in a JSON file on the HA server so they persist
    across browser sessions and devices.
    """

    url = "/beatify/api/playlist-requests"
    name = "beatify:api:playlist-requests"
    requires_auth = False

    MAX_REQUESTS = 100
    MAX_FIELD_LENGTH = 500
    RATE_LIMIT_REQUESTS = 10
    RATE_LIMIT_WINDOW = 60  # seconds

    # Server-side status sync (#970). GET reconciles pending requests
    # against GitHub issue state, throttled to once an hour so a busy Hub
    # tab can't hammer GitHub's unauthenticated 60/hr-per-IP limit.
    GITHUB_ISSUES_API = "https://api.github.com/repos/mholzi/beatify/issues"
    POLL_INTERVAL_SECONDS = 3600
    POLL_TIMEOUT_SECONDS = 12
    # #3694: a request that can never resolve (issue gone, or repeatedly
    # forbidden) is flagged `poll_gave_up` and no longer polled hourly.
    POLL_MAX_FORBIDDEN = 3
    POLL_BACKOFF_MAX_SECONDS = 24 * 3600

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize view."""
        self.hass = hass
        self._storage_path = Path(hass.config.path("beatify/playlist_requests.json"))
        self._init_rate_limits()
        self._rate_limit_reset: float | None = None

    def _sanitize_item(self, item: object) -> dict | None:
        """Validate and sanitize a single playlist request item."""
        if not isinstance(item, dict):
            return None
        sanitized = {}
        for key, value in item.items():
            if not isinstance(key, str) or len(key) > 50:
                continue
            if isinstance(value, str):
                sanitized[key] = value[: self.MAX_FIELD_LENGTH]
            elif isinstance(value, (int, float, bool)):
                sanitized[key] = value
        return sanitized if sanitized else None

    def _load_requests(self) -> dict:
        """Load requests from storage file."""
        if self._storage_path.exists():
            try:
                return json.loads(self._storage_path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as e:
                _LOGGER.error("Failed to load playlist requests: %s", e)
        return {"requests": [], "last_poll": None}

    def _save_requests(self, data: dict) -> bool:
        """Save requests to storage file."""
        try:
            self._storage_path.parent.mkdir(parents=True, exist_ok=True)
            self._storage_path.write_text(
                json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            return True
        except OSError as e:
            _LOGGER.error("Failed to save playlist requests: %s", e)
            return False

    def _poll_due(self, data: dict) -> bool:
        """Return True if the GitHub status sync hasn't run within the interval."""
        backoff_until = data.get("backoff_until")
        if isinstance(backoff_until, (int, float)) and (
            datetime.now(timezone.utc).timestamp() < backoff_until
        ):
            return False
        last_poll = data.get("last_poll")
        if not last_poll:
            return True
        try:
            last = datetime.fromisoformat(str(last_poll).replace("Z", "+00:00"))
        except ValueError:
            return True
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        elapsed = (datetime.now(timezone.utc) - last).total_seconds()
        return elapsed >= self.POLL_INTERVAL_SECONDS

    async def _fetch_issue(
        self, session: object, issue_number: object
    ) -> tuple[str, str, list[str]] | str | None:
        """Fetch a GitHub issue's state, close reason and labels.

        Returns None on a transient failure, or a marker string (#3694):
        "gone" for 404/410 (permanent), "rate_limited" for a 403/429 with an
        exhausted rate limit, "forbidden" for any other 403.
        """
        try:
            async with session.get(
                f"{self.GITHUB_ISSUES_API}/{issue_number}",
                headers={"Accept": "application/vnd.github+json"},
            ) as resp:
                if resp.status != 200:
                    outcome = _classify_failure(resp.status, resp.headers)
                    if outcome:
                        self._rate_limit_reset = _reset_epoch(resp.headers)
                    _LOGGER.debug(
                        "Playlist-request poll: issue %s returned HTTP %s",
                        issue_number,
                        resp.status,
                    )
                    return outcome
                issue = await resp.json()
            labels = [
                label.get("name", "")
                for label in issue.get("labels", [])
                if isinstance(label, dict)
            ]
            return issue.get("state", ""), issue.get("state_reason") or "", labels
        except (ClientError, asyncio.TimeoutError, ValueError) as err:
            _LOGGER.debug(
                "Playlist-request poll: issue %s failed: %s", issue_number, err
            )
            return None

    def _apply_failure(self, req: dict, outcome: str, data: dict) -> None:
        """Record a permanent/rate-limit poll failure (#3694)."""
        if outcome == "gone":
            req["poll_gave_up"] = True
        elif outcome == "rate_limited":
            now_ts = datetime.now(timezone.utc).timestamp()
            until = self._rate_limit_reset or now_ts + self.POLL_INTERVAL_SECONDS
            until = min(max(until, now_ts), now_ts + self.POLL_BACKOFF_MAX_SECONDS)
            data["backoff_until"] = max(data.get("backoff_until") or 0, until)
        elif outcome == "forbidden":
            failures = int(req.get("poll_failures") or 0) + 1
            req["poll_failures"] = failures
            if failures >= self.POLL_MAX_FORBIDDEN:
                req["poll_gave_up"] = True

    async def _poll_statuses(self, data: dict) -> dict:
        """Reconcile pending request statuses against GitHub issue state (#970).

        Stamps `last_poll` whenever a poll is attempted — even if there is
        nothing pending or GitHub is unreachable — so a failure backs off
        for the full interval instead of retrying on every Hub open.
        """
        now = datetime.now(timezone.utc).isoformat()
        data["last_poll"] = now

        requests = data.get("requests", [])
        pending = [
            r
            for r in requests
            if isinstance(r, dict)
            and r.get("issue_number")
            and not r.get("poll_gave_up")
            and r.get("status") in (None, "", "pending", "ready")
        ]
        if not pending:
            return data

        session = async_get_clientsession(self.hass)
        try:
            results = await asyncio.wait_for(
                asyncio.gather(
                    *(self._fetch_issue(session, r["issue_number"]) for r in pending)
                ),
                timeout=self.POLL_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError as err:
            _LOGGER.debug("Playlist-request poll aborted: %s", err)
            return data

        data.pop("backoff_until", None)
        for req, result in zip(pending, results):
            if result is None:
                continue
            if isinstance(result, str):
                self._apply_failure(req, result, data)
                continue
            req.pop("poll_failures", None)
            state, state_reason, labels = result
            status, version = _issue_to_status(state, state_reason, labels)
            req["status"] = status
            req["last_checked"] = now
            if version:
                req["release_version"] = version
        return data

    async def get(self, request: web.Request) -> web.Response:  # noqa: ARG002
        """Get all playlist requests, refreshing statuses from GitHub if due."""
        data = await self.hass.async_add_executor_job(self._load_requests)
        if self._poll_due(data):
            try:
                data = await self._poll_statuses(data)
                await self.hass.async_add_executor_job(self._save_requests, data)
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("Playlist-request status poll failed: %s", err)
        return web.json_response(data)

    async def post(self, request: web.Request) -> web.Response:
        """Save playlist requests (replaces all data)."""
        # #1367: this handler rewrites the ENTIRE persisted requests file with
        # the caller-supplied array. Without an auth gate any unauthenticated
        # client on the LAN (or via the Nabu Casa remote URL) could POST
        # {"requests": []} to wipe every household request, or inject arbitrary
        # entries. Mirror the StartGameView pattern: require a valid HA Bearer
        # token (or the Companion trust fallback) before touching disk.
        if not is_authorized_http(request, self.hass):
            return _json_error("Unauthorized", 401, code="UNAUTHORIZED")
        # Rate limiting
        client_ip = request.remote or "unknown"
        if not self._check_rate_limit(client_ip):
            return _json_error("Too many requests", 429, code="RATE_LIMITED")

        try:
            # #937: do NOT pass `content_type=` here — aiohttp 3.11+ removed
            # that parameter from Request.json(). Passing it raised TypeError
            # on every call (mislabelled "Invalid JSON"), so every
            # playlist-request save 400'd. Modern json() already parses without
            # a content-type check, which is exactly what `content_type=None`
            # was meant to achieve.
            body = await request.json()
        except (ValueError, UnicodeDecodeError):
            return _json_error("Invalid JSON", 400, code="INVALID_REQUEST")

        # Validate data structure
        if not isinstance(body.get("requests"), list):
            return _json_error(
                "Missing or invalid requests array", 400, code="INVALID_REQUEST"
            )

        raw_requests = body["requests"][: self.MAX_REQUESTS]

        # Sanitize each item
        sanitized = []
        for item in raw_requests:
            clean = self._sanitize_item(item)
            if clean is not None:
                sanitized.append(clean)

        # Build storage object
        data = {
            "requests": sanitized,
            "last_poll": body.get("last_poll"),
        }

        # Save to file
        success = await self.hass.async_add_executor_job(self._save_requests, data)
        if not success:
            return _json_error("Failed to save request", 500, code="SAVE_FAILED")

        return web.json_response({"success": True, "requests": data["requests"]})


# ---------------------------------------------------------------------------
# Save-locally endpoint for the Playlist Generator (#1057)
# ---------------------------------------------------------------------------


_SLUG_INVALID_RE = re.compile(r"[^a-z0-9]+")


def _slugify_playlist_name(name: str) -> str:
    """Filesystem-safe slug used as the saved playlist's filename stem.

    Mirrors the JS slugify in playlist-generator.js so the server-side
    derivation matches whatever the frontend would have picked.
    """
    s = (name or "").lower().strip()
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = _SLUG_INVALID_RE.sub("-", s).strip("-")
    return s[:60] or "untitled-playlist"


def write_user_playlist(hass: HomeAssistant, playlist: dict[str, Any]) -> Any:
    """Return an executor job writing a playlist to the ``user/`` subfolder.

    Extracted from ``SavePlaylistView`` (behaviour unchanged) so every
    user-playlist write follows the same rules — slugged filename,
    non-clobbering ``-2``/``-3`` suffixes, pretty-printed JSON — no matter
    which endpoint produced it. Crate Digger's generate and AI-curate endpoints
    save through this same helper rather than duplicating the logic.
    Callers ``await`` the returned job and receive the written :class:`Path`.
    """
    slug = _slugify_playlist_name(playlist.get("name", ""))
    playlist_dir = get_playlist_directory(hass)
    user_dir = playlist_dir / "user"

    def _write() -> Path:
        user_dir.mkdir(parents=True, exist_ok=True)
        target = user_dir / f"{slug}.json"
        # Pick a non-clobbering name if a saved playlist with the same slug
        # already exists — two playlists with similar names should not
        # silently overwrite each other.
        final = target
        counter = 2
        while final.exists():
            final = user_dir / f"{slug}-{counter}.json"
            counter += 1
        final.write_text(
            json.dumps(playlist, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return final

    return hass.async_add_executor_job(_write)


class SavePlaylistView(RateLimitMixin, HomeAssistantView):
    """Write a generator-produced playlist into the user-playlist subfolder.

    The file lands in ``<config>/beatify/playlists/user/<slug>.json``.
    ``async_discover_playlists`` picks it up on the next refresh and
    surfaces it in the Playlist Hub Community tab. ``_copy_bundled_playlists``
    never writes to ``user/`` because the bundled playlists tree has no
    ``user/`` directory to copy from, so a HACS update cannot clobber a
    user save (#1057).
    """

    url = "/beatify/api/playlists/save"
    name = "beatify:api:playlists:save"
    requires_auth = False

    MAX_SONGS = 1000
    RATE_LIMIT_REQUESTS = 5
    RATE_LIMIT_WINDOW = 60

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize view."""
        self.hass = hass
        self._init_rate_limits()

    async def post(self, request: web.Request) -> web.Response:
        """Save a validated playlist JSON to the user/ subfolder."""
        # #1368: this handler persists a caller-supplied JSON document to disk
        # under <config>/beatify/playlists/user/<slug>.json and creates a new
        # non-clobbering file on every save. Without an auth gate any
        # unauthenticated client on the LAN (or via the Nabu Casa remote URL)
        # could repeatedly POST distinct playlists to exhaust the HA config
        # volume (disk-exhaustion DoS) and pollute the Community playlist tab.
        # Mirror the StartGameView / #1367 PlaylistRequestsView pattern: require
        # a valid HA Bearer token (or the Companion trust fallback) before
        # touching disk.
        if not is_authorized_http(request, self.hass):
            return _json_error("Unauthorized", 401, code="UNAUTHORIZED")
        client_ip = request.remote or "unknown"
        if not self._check_rate_limit(client_ip):
            return _json_error("Too many requests", 429, code="RATE_LIMITED")

        try:
            body = await request.json()
        except (ValueError, UnicodeDecodeError):
            return _json_error("Invalid JSON", 400, code="INVALID_REQUEST")

        if not isinstance(body, dict):
            return _json_error("Invalid request body", 400, code="INVALID_REQUEST")

        playlist = body.get("playlist")
        if not isinstance(playlist, dict):
            return _json_error("Missing 'playlist' object", 400, code="INVALID_REQUEST")

        songs = playlist.get("songs")
        if isinstance(songs, list) and len(songs) > self.MAX_SONGS:
            return _json_error(
                f"Too many songs (max {self.MAX_SONGS})", 400, code="TOO_LARGE"
            )

        rejected_songs: list[dict[str, Any]] = []
        is_valid, errors = validate_playlist(playlist, rejected_songs=rejected_songs)
        if not is_valid:
            # #1576: surface *which* tracks dropped and *why* to the host —
            # both as a human-readable summary in the message and as structured
            # ``rejected_songs`` the admin UI can render per track.
            if rejected_songs:
                _LOGGER.info(
                    "Playlist import '%s' rejected: %d song(s) failed validation: %s",
                    playlist.get("name", "?"),
                    len(rejected_songs),
                    summarize_rejected_songs(rejected_songs),
                )
            return _json_error(
                "Playlist validation failed: " + "; ".join(errors[:5]),
                400,
                code="INVALID_PLAYLIST",
                details={"errors": errors, "rejected_songs": rejected_songs},
            )

        try:
            written = await write_user_playlist(self.hass, playlist)
        except OSError as err:
            _LOGGER.error("Failed to save user playlist: %s", err)
            return _json_error("Failed to save playlist", 500, code="SAVE_FAILED")

        return web.json_response(
            {
                "success": True,
                "path": str(written),
                "filename": written.name,
            }
        )


class NextPlaylistsView(RateLimitMixin, HomeAssistantView):
    """What the end screen offers after the podium (#2648).

    Variant B of the design gate turns the end screen into the start screen: a
    small grid of playlists plus a way into the whole catalogue, instead of a
    menu whose only two doors were "the same again" and "throw everyone out".
    This view answers what goes in that grid.

    Unauthenticated on purpose: it is served to the host's phone, which is a
    player page with no HA token, and the payload is playlist names, relative
    paths and song counts. Nothing here reveals a running game's answers, its
    id or a server path. Requests are rate limited per client, and the
    discovery result is reused for ``CACHE_TTL`` seconds.
    """

    url = "/beatify/api/next-playlists"
    name = "beatify:api:next-playlists"
    requires_auth = False

    RATE_LIMIT_REQUESTS = 20
    RATE_LIMIT_WINDOW = 60  # seconds
    CACHE_TTL = 5.0  # seconds

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize view."""
        self.hass = hass
        self._init_rate_limits()
        self._cache: tuple[list[dict], list[str]] | None = None
        self._cache_at: float = 0.0

    async def _catalogue_inputs(
        self, domain_data: dict[str, Any]
    ) -> tuple[list[dict], list[str]]:
        """Return discovery metas and recent stems, reused for a few seconds."""
        now = time.monotonic()
        if self._cache is not None and now - self._cache_at < self.CACHE_TTL:
            return self._cache
        metas = await async_discover_playlists(self.hass)

        # The local game log records the FIRST playlist of each game as a file
        # stem (see game/state_serialization.py), which is exactly the key the
        # tiles need. Analytics is optional — a host who never played a game,
        # or one running without it, simply gets the catalogue-order fallback.
        recent_stems: list[str] = []
        analytics = domain_data.get("analytics")
        if analytics is not None:
            with contextlib.suppress(Exception):
                recent_stems = [
                    str(item.get("name", ""))
                    for item in analytics.get_recent_playlists(limit=24)
                    if item.get("name")
                ]
        self._cache = (metas, recent_stems)
        self._cache_at = now
        return self._cache

    async def get(self, request: web.Request) -> web.Response:
        """Return the suggested tiles plus the full catalogue for search."""
        if not self._check_rate_limit(request.remote or "unknown"):
            return _json_error("Too many requests", 429, code="RATE_LIMITED")

        domain_data = self.hass.data.get(DOMAIN, {})
        metas, recent_stems = await self._catalogue_inputs(domain_data)
        playlist_dir = get_playlist_directory(self.hass)

        game_state = domain_data.get("game")
        current_paths = list(getattr(game_state, "playlists", None) or [])

        tiles = build_next_playlist_tiles(
            metas, playlist_dir, current_paths, recent_stems
        )

        catalogue = [
            {
                "path": rel,
                "name": str(meta.get("name") or Path(rel).stem),
                "song_count": int(meta.get("song_count") or 0),
                "source": meta.get("source"),
            }
            for meta, rel in ((m, playlist_rel_path(playlist_dir, m)) for m in metas)
            if rel and meta.get("song_count")
        ]

        return web.json_response(
            {
                "current": current_paths,
                "suggested": tiles,
                "all": catalogue,
                "total": len(catalogue),
            }
        )
