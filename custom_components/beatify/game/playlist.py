"""Playlist discovery and validation for Beatify."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import random
import re
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

from custom_components.beatify.const import (
    DOMAIN,
    PLAYLIST_DIR,
    PROVIDER_AMAZON_MUSIC,
    PROVIDER_APPLE_MUSIC,
    PROVIDER_DEFAULT,
    PROVIDER_YTMUSIC_FREE,
)
from custom_components.beatify.game.challenges import primary_artist
from custom_components.beatify.providers import (
    PROVIDERS,
    catalogue_uri_fields,
    get_provider,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

# Every playlist field that may hold a track URI, with the pattern it must
# match and the wording an author sees when it does not. Derived from the
# provider registry (#2713) so a new provider's catalogue field is validated by
# the same commit that introduces it — a field missing here was never an error,
# it just meant a malformed URI passed validation and failed at the speaker.
_URI_FIELDS = [(f.name, f.pattern, f.example) for f in catalogue_uri_fields()]


# Song ordering modes (#1726).
SONG_ORDER_RANDOM = "random"
SONG_ORDER_RAMPUP = "rampup"

# Smallest game a round cap may produce (#1475). A flat number rather than a
# formula over the player count, because the wizard sets this before anyone has
# joined — guests enter in the lobby, long after Step 4. Below ten rounds the
# difficulty ramp-up has nothing to ramp over and a single lucky guess decides
# the winner.
MIN_ROUNDS = 10

# Difficulty assumed for songs with no known rating (< MIN_PLAYS_FOR_DIFFICULTY
# plays / no stats). 2 == "medium" on the 1..4 star scale (#1726).
_UNKNOWN_DIFFICULTY = 2

# Metadata prior (#3305): stars for a song with no play history, derived from
# the bundled playlist data so ramp-up ordering works on a fresh install.
_PRIOR_FAMOUS = 1  # top-10 chart peak, or two or more certifications
_PRIOR_KNOWN = 2  # charted / certified / awarded
_PRIOR_NO_DATA = 3  # nothing on file: assume the song is harder
_TOP_CHART_PEAK = 10
_FAMOUS_CERTIFICATIONS = 2


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _count_entries(value: Any) -> int:
    """Count non-empty entries of a list-or-string field; junk counts as 0."""
    if isinstance(value, str):
        return 1 if value.strip() else 0
    if isinstance(value, list):
        return sum(1 for v in value if isinstance(v, str) and v.strip())
    return 0


def metadata_difficulty_prior(song: dict[str, Any]) -> int:
    """Estimate difficulty (1..4 stars) from bundled playlist metadata (#3305).

    Used only when play stats have no rating yet. Top-10 peak in any chart
    (``*_peak`` keys of ``chart_info``) or >= 2 certifications -> 1 star;
    any chart entry, certification, award or Eurovision entry -> 2; no usable
    data -> 3. Missing or malformed fields are treated as absent.
    """
    chart = song.get("chart_info")
    peaks: list[int] = []
    charted = False
    if isinstance(chart, dict):
        for key, value in chart.items():
            if not _is_int(value) or value < 1:
                continue
            if key.endswith("_peak"):
                peaks.append(value)
                charted = True
            elif key in ("eurovision_position", "eurovision_points", "weeks_on_chart"):
                charted = True
    certs = _count_entries(song.get("certifications"))
    if any(p <= _TOP_CHART_PEAK for p in peaks) or certs >= _FAMOUS_CERTIFICATIONS:
        return _PRIOR_FAMOUS
    if charted or certs or _count_entries(song.get("awards")):
        return _PRIOR_KNOWN
    return _PRIOR_NO_DATA


class PlaylistManager:
    """Manages song selection and played tracking.

    When multiple playlists are selected, uses balanced selection (#525):
    picks a random playlist first (equal weight), then a random unplayed
    song from that playlist. This ensures equal representation regardless
    of playlist size. Cross-playlist duplicates are deduplicated by URI.

    Song ordering (#1726). By default (``song_order="random"``) selection is
    uniform random — the historic behaviour, kept byte-for-byte. When
    ``song_order="rampup"`` and a ``difficulty_lookup`` is supplied, the
    manager pre-computes a fixed *difficulty arc*: songs are bucketed by their
    known difficulty (1=easy … 4=extreme; unknown → medium=2), the arc runs
    easy → hard so early rounds are gentle and the final third is hardest, and
    the single hardest KNOWN song is reserved for the finale (last round). If
    no song has a known difficulty the arc degrades to uniform random.
    """

    def __init__(
        self,
        songs: list[dict[str, Any]],
        provider: str = PROVIDER_DEFAULT,
        storefront: str | None = None,
        song_order: str = SONG_ORDER_RANDOM,
        difficulty_lookup: Callable[[str], int | None] | None = None,
        use_metadata_prior: bool = False,
        max_rounds: int = 0,
    ) -> None:
        """Initialize with list of songs from loaded playlists.

        Args:
            songs: List of song dictionaries (may include _playlist_source tag)
            provider: Music provider to use
            storefront: For Apple Music, the user's regional storefront code
                (e.g. "us", "de"). Songs explicitly unavailable in that
                region (per ``uri_apple_music_by_region``) are filtered out
                up-front so they never appear in playback (#808 follow-up).
            song_order: ``"random"`` (default, uniform) or ``"rampup"``
                (difficulty-arc ordering, #1726).
            difficulty_lookup: Optional callable mapping a resolved song URI to
                its known difficulty in stars (1..4) or ``None`` when there is
                not enough data. Only consulted when ``song_order="rampup"``.
            use_metadata_prior: When True, songs the lookup cannot rate fall
                back to :func:`metadata_difficulty_prior` (#3305). Play stats
                always win once available.
            max_rounds: Cap the playable pool at this many songs (#1475).
                ``0`` (default) keeps every playable song, which is the
                historic behaviour. Values below :data:`MIN_ROUNDS` are raised
                to it; a pool smaller than the cap is left untouched.

        """
        self._provider = provider
        self._storefront = storefront
        total_count = len(songs)
        filtered_songs, _ = filter_songs_for_provider(songs, provider, storefront)
        self._played_uris: set[str] = set()

        # Group songs into per-playlist buckets, deduplicating by URI.
        # Songs explicitly unavailable in the user's storefront (per
        # `uri_apple_music_by_region`) get filtered out here — they never
        # enter the playable pool, so the runtime never even tries to play
        # them.
        seen_uris: set[str] = set()
        buckets: dict[str, list[dict[str, Any]]] = {}
        regional_skipped = 0
        for song in filtered_songs:
            uri = get_song_uri(song, provider, storefront)
            if not uri:
                # Could be no URI for provider OR explicitly null in storefront.
                if (
                    provider == PROVIDER_APPLE_MUSIC
                    and storefront
                    and storefront in (song.get("uri_apple_music_by_region") or {})
                    and song["uri_apple_music_by_region"][storefront] is None
                ):
                    regional_skipped += 1
                continue
            if uri in seen_uris:
                continue
            seen_uris.add(uri)
            # #1710: provider + storefront are immutable for this manager, so a
            # song's resolved URI never changes. Cache it on the song now so
            # get_next_song/_pick_from_pool filter against a precomputed key each
            # round instead of re-resolving get_song_uri() for the whole pool.
            # Only ever set for pooled songs, and always the truthy `uri` above.
            song["_precomputed_uri"] = uri
            source = song.get("_playlist_source", "__default__")
            buckets.setdefault(source, []).append(song)

        self._buckets = buckets
        self._songs = [s for bucket in buckets.values() for s in bucket]

        # #1475: cut the pool down BEFORE any ordering is built.
        #
        # Two decisions live here:
        #
        # * **Before the sort.** Building the ramp-up arc first and truncating
        #   afterwards would remove exactly the hard end of it — the arc would
        #   run easy -> medium and stop. Capping the pool instead means the arc
        #   spans the songs that actually get played.
        # * **Sample, not the first N.** ``buckets`` is grouped by playlist, so
        #   a plain ``[:n]`` would serve only the first playlist of a
        #   multi-playlist selection. Sampling keeps the mix.
        self._max_rounds = max(max_rounds, MIN_ROUNDS) if max_rounds else 0
        # #2547: the songs the cap drops are kept aside rather than discarded.
        # A capped game ends with get_remaining_count() == 0 by construction, so
        # the finale tiebreaker (#1725) — which only arms while unplayed songs
        # remain — could never fire in the actual last round, the one case it
        # was written for. reserve_songs_for_playoff() hands them back one at a
        # time, so the cap still governs normal play.
        self._reserve_songs: list[dict[str, Any]] = []
        if self._max_rounds and len(self._songs) > self._max_rounds:
            sampled = random.sample(self._songs, self._max_rounds)
            sampled_ids = {id(song) for song in sampled}
            self._reserve_songs = [s for s in self._songs if id(s) not in sampled_ids]
            self._songs = sampled
            # #2418: regroup the buckets from the sampled pool. Until this line
            # existed the cap applied to `self._songs` alone, while
            # `self._buckets` — assigned above, before the sample — kept every
            # song of every selected playlist. get_next_song() reads the pool
            # only in the single-playlist case; the balanced path taken for two
            # or more playlists reads the buckets, so the cap did nothing there.
            # Measured before the fix: two playlists of 150 with a cap of 10
            # served all 300, while get_total_count() went on reporting 10.
            #
            # Regrouped rather than trimmed separately, so the pool stays the
            # single source of truth and the two paths cannot drift apart again.
            self._buckets = {}
            for song in self._songs:
                source = song.get("_playlist_source", "__default__")
                self._buckets.setdefault(source, []).append(song)
            _LOGGER.info(
                "Round cap active: %d of %d playable songs will be played (#1475)",
                self._max_rounds,
                total_count,
            )
        # Derived from the buckets that are actually played from — after the
        # regroup above, not from the pre-cap grouping (#2418).
        self._multi_playlist = len(self._buckets) > 1

        deduped = sum(len(v) for v in buckets.values())
        _LOGGER.info(
            "PlaylistManager: %d/%d songs across %d playlist(s) for %s"
            + (f" [{storefront}]" if storefront else "")
            + (" (balanced mode)" if self._multi_playlist else ""),
            deduped,
            total_count,
            len(buckets),
            provider,
        )
        if regional_skipped:
            _LOGGER.info(
                "Filtered %d song(s) confirmed unavailable in storefront '%s' "
                "(#808: per-region Apple Music data)",
                regional_skipped,
                storefront,
            )

        # #1726: pre-compute the ramp-up difficulty arc once, up-front. Left as
        # None for the default uniform-random mode (or when no difficulty is
        # known), so get_next_song falls through to the historic random path.
        self._difficulty_lookup = difficulty_lookup
        self._use_metadata_prior = use_metadata_prior
        self._rampup_order: list[dict[str, Any]] | None = None
        if song_order == SONG_ORDER_RAMPUP and difficulty_lookup is not None:
            self._rampup_order = self._build_rampup_order()
            if self._rampup_order is None:
                _LOGGER.info(
                    "Ramp-up ordering requested but no song has a known "
                    "difficulty yet — using uniform random order (#1726)"
                )
            else:
                _LOGGER.info(
                    "Ramp-up ordering active: %d songs arranged easy→hard, "
                    "hardest known reserved for the finale (#1726)",
                    len(self._rampup_order),
                )

    def _stars_for(self, song: dict[str, Any]) -> int | None:
        """Play-stats rating, else the metadata prior (#3305), else None."""
        assert self._difficulty_lookup is not None  # noqa: S101 — guarded by caller
        stars = self._difficulty_lookup(song["_precomputed_uri"])
        if stars is None and self._use_metadata_prior:
            return metadata_difficulty_prior(song)
        return stars

    def _build_rampup_order(self) -> list[dict[str, Any]] | None:
        """Arrange the flat song pool into a difficulty arc (#1726).

        Buckets every song by its known difficulty (1..4; unknown → medium=2),
        shuffles within each bucket, then concatenates easy → hard so early
        rounds are gentle and the final third is hardest. The single hardest
        KNOWN song is pulled out and appended last, reserving it for the
        finale. Returns ``None`` when NO song has a known difficulty, signalling
        the caller to degrade to uniform random.
        """
        assert self._difficulty_lookup is not None  # noqa: S101 — guarded by caller
        buckets: dict[int, list[dict[str, Any]]] = {1: [], 2: [], 3: [], 4: []}
        known: list[tuple[dict[str, Any], int]] = []
        for song in self._songs:
            stars = self._stars_for(song)
            if stars is not None:
                known.append((song, stars))
            effective = stars if stars is not None else _UNKNOWN_DIFFICULTY
            buckets[effective].append(song)

        # No usable difficulty signal at all → let the caller fall back to
        # uniform random (identical to the historic behaviour).
        if not known:
            return None

        order: list[dict[str, Any]] = []
        for level in (1, 2, 3, 4):
            bucket = buckets[level]
            random.shuffle(bucket)  # noqa: S311 — cosmetic within equal difficulty
            order.extend(bucket)

        # Reserve the single hardest KNOWN song for the finale. Pick randomly
        # among ties, then move it to the very end (identity-based removal so a
        # duplicate title elsewhere is never dropped).
        max_stars = max(stars for _, stars in known)
        finale = random.choice(  # noqa: S311
            [song for song, stars in known if stars == max_stars]
        )
        order = [song for song in order if song is not finale]
        order.append(finale)
        return order

    def _arrange_by_difficulty(
        self, songs: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Order ``songs`` easy -> hard, shuffled within equal difficulty (#3029).

        Unknown difficulty counts as medium, as in the main arc.
        """
        assert self._difficulty_lookup is not None  # noqa: S101 — guarded by caller

        def _level(song: dict[str, Any]) -> int:
            stars = self._stars_for(song)
            return stars if stars is not None else _UNKNOWN_DIFFICULTY

        arranged = list(songs)
        random.shuffle(arranged)  # noqa: S311 — cosmetic within equal difficulty
        arranged.sort(key=_level)  # stable: keeps the shuffle within a level
        return arranged

    def get_next_song(self) -> dict[str, Any] | None:
        """Get next unplayed song for the active ordering mode.

        Returns:
            Song dict with _resolved_uri added, or None if all songs played

        """
        # #1726: ramp-up mode walks the pre-computed difficulty arc in order,
        # skipping any song already played (or skipped mid-round). Only taken
        # when the arc was built; otherwise the uniform-random path below is
        # unchanged.
        if self._rampup_order is not None:
            return self._pick_from_rampup_order()

        if not self._multi_playlist:
            return self._pick_from_pool(self._songs)

        # Balanced: pick a random non-exhausted playlist, then a song.
        # #1710: filter against the precomputed URI cached in __init__ instead
        # of re-resolving get_song_uri() for every song every round.
        active_buckets = {
            k: [s for s in v if s["_precomputed_uri"] not in self._played_uris]
            for k, v in self._buckets.items()
        }
        active_buckets = {k: v for k, v in active_buckets.items() if v}

        if not active_buckets:
            return None

        chosen_key = random.choice(list(active_buckets.keys()))  # noqa: S311
        song = random.choice(active_buckets[chosen_key])  # noqa: S311
        song_copy = song.copy()
        song_copy["_resolved_uri"] = song["_precomputed_uri"]
        return song_copy

    def _pick_from_rampup_order(self) -> dict[str, Any] | None:
        """Return the next unplayed song from the ramp-up arc (#1726).

        Walks the fixed difficulty arc computed in __init__ and returns the
        first song whose precomputed URI has not been played yet, so skipped
        songs (no URI / playback failure → mark_played) simply advance the arc.
        """
        assert self._rampup_order is not None  # noqa: S101 — guarded by caller
        for song in self._rampup_order:
            if song["_precomputed_uri"] not in self._played_uris:
                song_copy = song.copy()
                song_copy["_resolved_uri"] = song["_precomputed_uri"]
                return song_copy
        return None

    def _pick_from_pool(self, pool: list[dict[str, Any]]) -> dict[str, Any] | None:
        """Pick a random unplayed song from a flat pool."""
        # #1710: pool songs carry a precomputed URI (set in __init__); use it
        # instead of re-resolving get_song_uri() for the whole pool each round.
        available = [s for s in pool if s["_precomputed_uri"] not in self._played_uris]
        if not available:
            return None
        song = random.choice(available)  # noqa: S311
        song_copy = song.copy()
        song_copy["_resolved_uri"] = song["_precomputed_uri"]
        return song_copy

    def mark_played(self, uri: str) -> None:
        """Mark a song as played.

        Args:
            uri: Song URI to mark as played

        """
        self._played_uris.add(uri)

    def reset(self) -> None:
        """Reset played tracking for new game."""
        self._played_uris.clear()

    def get_remaining_count(self) -> int:
        """Get count of unplayed songs.

        Returns:
            Number of songs not yet played (clamped to 0 for robustness, #707)

        """
        # #707: mark_played() accepts any URI (incl. unknown ones), so naive
        # subtraction can go negative. Clamp at 0.
        return max(0, len(self._songs) - len(self._played_uris))

    def reserve_count(self) -> int:
        """How many capped-out songs are still held back (#2503).

        The encore offer is only truthful while this is non-zero: a game whose
        playlist ran out has nothing to extend with, and a control that
        promises five more rounds it cannot deliver is worse than no control.
        """
        return len(self._reserve_songs)

    def release_reserved_songs(
        self, count: int = 1, reason: str = "playoff", *, next_up: bool = False
    ) -> int:
        """Move up to ``count`` capped-out songs back into the playable pool.

        Returns the number of songs actually released (0 when the round cap was
        never applied, or the reserve is spent).

        The round cap samples the pool down to exactly ``max_rounds`` and keeps
        the remainder here (#2547) instead of discarding it. Two callers draw
        on that reserve and they want different things, which is why ``reason``
        is a parameter rather than a fixed string in the log: the finale
        tiebreaker (#1725) takes one song for a playoff, and the encore (#2503)
        takes five because the host was asked for five more rounds. A log line
        that said "finale tiebreaker" for a host-tapped encore would send the
        next reader looking at the wrong feature.

        ``next_up`` is for the host's song swap (#3321), the one caller that
        releases mid-game. In a ramp-up game the released songs then go in front
        of the arc's unplayed rest instead of after it, so the finale song keeps
        its place as the last round.
        """
        if count <= 0 or not self._reserve_songs:
            return 0
        released = self._reserve_songs[:count]
        self._reserve_songs = self._reserve_songs[count:]
        self._songs.extend(released)
        for song in released:
            source = song.get("_playlist_source", "__default__")
            self._buckets.setdefault(source, []).append(song)
        self._multi_playlist = len(self._buckets) > 1
        # #3029: in a ramp-up game get_next_song() reads only the arc, so a
        # release that skipped it put the songs into the pool and nowhere they
        # could be served from — encore and playoff ended the game instead.
        # They are appended as their own small easy -> hard arc rather than
        # merged into the existing one: both callers release at the end of the
        # game, after the finale song has played, so an extra stretch after it
        # is the only placement that leaves the arc already played untouched.
        if self._rampup_order is not None:
            arranged = self._arrange_by_difficulty(released)
            if next_up:
                position = next(
                    (
                        i
                        for i, song in enumerate(self._rampup_order)
                        if song["_precomputed_uri"] not in self._played_uris
                    ),
                    len(self._rampup_order),
                )
                self._rampup_order[position:position] = arranged
            else:
                self._rampup_order.extend(arranged)
        _LOGGER.info(
            "%s: released %d reserved song(s) (%d still held back)",
            reason,
            len(released),
            len(self._reserve_songs),
        )
        return len(released)

    def reserve_songs_for_playoff(self, count: int = 1) -> int:
        """Release reserved songs for a finale playoff (#1725/#2547).

        Kept as its own name because that is what the tiebreaker calls and what
        its tests assert; the mechanics live in :meth:`release_reserved_songs`.
        """
        return self.release_reserved_songs(count, reason="Finale tiebreaker")

    def has_playable_songs(self) -> bool:
        """True if this manager has any songs for its provider (#709)."""
        return len(self._songs) > 0

    def get_total_count(self) -> int:
        """Get total song count.

        Returns:
            Total number of songs in playlist

        """
        return len(self._songs)

    def get_year_span(self) -> tuple[int, int] | None:
        """Earliest and latest ``year`` across this manager's songs (#2337).

        The player's year slider was markup with ``max="2025"`` in it while
        46 shipped songs carried ``year: 2026`` — the correct answer could
        not be entered at all. The schema had already learned this lesson:
        :func:`_max_year` is dynamic precisely so a hardcoded bound cannot
        silently reject newer songs (#706). The UI kept a static one.

        Returns ``None`` when no song carries a usable year, so the caller
        keeps its own defaults rather than inventing a range from nothing.
        """
        years = [
            s["year"]
            for s in self._songs
            if isinstance(s.get("year"), int) and MIN_YEAR <= s["year"] <= _max_year()
        ]
        if not years:
            return None
        return min(years), max(years)


# Validation constants
MIN_YEAR = 1900


def _max_year() -> int:
    """Dynamic upper bound — current year + 1 (#706).

    The previous hardcoded 2030 would silently reject newer songs.
    """
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).year + 1


def get_playlist_directory(hass: HomeAssistant) -> Path:
    """Get the playlist directory path."""
    return Path(hass.config.path(PLAYLIST_DIR))


async def async_ensure_playlist_directory(hass: HomeAssistant) -> Path:
    """Ensure playlist directory exists, create if missing.

    #717: `exists()` and `mkdir()` are blocking syscalls — run in executor.
    """
    playlist_dir = get_playlist_directory(hass)

    def _ensure() -> bool:
        """Return True if we created the directory."""
        if playlist_dir.exists():
            return False
        playlist_dir.mkdir(parents=True, exist_ok=True)
        return True

    created = await hass.async_add_executor_job(_ensure)
    if created:
        _LOGGER.info("Created playlist directory: %s", playlist_dir)

    # Copy bundled playlists if they don't exist in destination
    await _copy_bundled_playlists(playlist_dir)

    return playlist_dir


def _get_playlist_version(path: Path) -> str:
    """Get version from playlist file. Returns '0.0' if no version field."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data.get("version", "0.0")
    except (OSError, ValueError):
        return "0.0"


def _compare_versions(v1: str, v2: str) -> int:
    """Compare version strings. Returns: -1 if v1<v2, 0 if equal, 1 if v1>v2."""

    def parse(v: str) -> tuple[int, ...]:
        return tuple(int(x) for x in v.split("."))

    try:
        p1, p2 = parse(v1), parse(v2)
        if p1 < p2:
            return -1
        if p1 > p2:
            return 1
        return 0
    except ValueError:
        return 0


def _index_bundled_by_name(
    playlist_files: list[Path], bundled_dir: Path
) -> dict[str, Path]:
    """Map ``basename -> relative path`` for the currently shipped playlists (#1864).

    A basename that appears at two different relative paths inside the bundle is
    left out entirely: we could not tell which runtime copy is the current one,
    and guessing would delete a good file. (The shipped tree has no such
    collisions today — this is a guard, not a workaround.)
    """
    by_name: dict[str, Path] = {}
    ambiguous: set[str] = set()
    for playlist_file in playlist_files:
        rel = playlist_file.relative_to(bundled_dir)
        if playlist_file.name in by_name and by_name[playlist_file.name] != rel:
            ambiguous.add(playlist_file.name)
        by_name[playlist_file.name] = rel
    for name in ambiguous:
        del by_name[name]
    return by_name


def _prune_relocated_playlists(
    dest_dir: Path, bundled_by_name: dict[str, Path]
) -> list[str]:
    """Delete runtime copies of bundled playlists stranded at a former path (#1864).

    ``_copy_bundled_playlists`` only ever creates or version-bumps its
    destination. When a shipped playlist moves inside the bundle — e.g.
    ``playlists/gen-z-anthems.json`` to ``playlists/community/gen-z-anthems.json``
    — the copy at the old path is never removed. It stays discoverable, stays in
    the picker under the same display name, and stays playable, so a host can
    pick "Gen Z Anthems" and silently get an outdated copy. On the reporting
    instance this left 28 files at the legacy flat path, 13 of them duplicates
    of a current playlist and 8 at an older version (``schlager-klassiker``
    served 60 songs instead of 96).

    Note the direction is not always "flat is stale" — several playlists moved
    the other way, so the rule is simply "not where we ship it now".

    Three conditions must all hold before anything is deleted:

    1. The basename is one we currently ship. User-created playlists and
       retired ones we no longer ship are never touched.
    2. It sits somewhere other than where we ship it now.
    3. The current copy is actually present on disk, so we never strand a
       playlist by deleting the only copy of it.

    Anything under ``user/`` is skipped outright — that subtree belongs to the
    user (see :func:`_discover_playlists_sync`), even if a file there happens to
    share a name with a bundled playlist.

    Runs in an executor (blocking I/O). Returns the removed relative paths.
    """
    removed: list[str] = []
    for runtime_file in sorted(dest_dir.glob("**/*.json")):
        rel = runtime_file.relative_to(dest_dir)
        if rel.parts and rel.parts[0] == "user":
            continue
        canonical = bundled_by_name.get(runtime_file.name)
        if canonical is None or rel == canonical:
            continue
        if not (dest_dir / canonical).exists():
            continue
        try:
            runtime_file.unlink()
        except OSError as err:
            _LOGGER.warning("Failed to remove stale playlist %s: %s", rel, err)
            continue
        removed.append(str(rel))
    return removed


def _copy_bundled_playlists_sync(
    bundled_dir: Path, dest_dir: Path
) -> tuple[list[tuple[str, str]], list[Path]]:
    """Copy/refresh every bundled playlist into ``dest_dir``, in ONE executor job.

    #2572: this used to be a loop on the event loop that awaited a separate
    executor round-trip per playlist, and each round-trip parsed both JSON
    documents in full just to read the ``version`` field. With 66 bundled
    playlists at 13.7 MB that is 66 hops and ~110 ms of parsing on every setup,
    growing with the catalogue. ``_discover_playlists_sync`` further down
    already had the right shape: one job for the whole walk, plus a stat-based
    signature that skips the parse when nothing changed. This does the same.

    The stat shortcut is deliberately conservative. A destination counts as
    current only when it has **exactly** the byte size of the bundled file and
    was written no earlier than it — which is what :func:`_copy_playlist_file`
    leaves behind, and what an untouched install looks like at every restart
    after the first. Anything else (a release that re-installed the bundle, a
    file the user edited, a truncated copy) fails the check and falls through
    to the version comparison, so no update can be missed by it.

    Returns ``(log_records, playlist_files)``. Log records are finished
    ``(level, message)`` pairs the caller emits on the event loop: only the
    handful of playlists that actually changed produce one, so nothing is
    formatted for the up-to-date case.
    """
    log: list[tuple[str, str]] = []
    playlist_files = list(bundled_dir.glob("**/*.json"))

    for playlist_file in playlist_files:
        # Preserve relative path (e.g. community/greatest-metal-songs.json)
        rel = playlist_file.relative_to(bundled_dir)
        dest_file = dest_dir / rel
        try:
            src_stat = playlist_file.stat()
            try:
                dst_stat: os.stat_result | None = dest_file.stat()
            except FileNotFoundError:
                dst_stat = None

            if dst_stat is None:
                # New playlist — copy it. The bundled document is parsed only
                # here, on the path that writes something anyway.
                _copy_playlist_file(playlist_file, dest_file)
                bundled_ver = _get_playlist_version(dest_file)
                log.append(
                    (
                        "info",
                        f"Copied bundled playlist {playlist_file.name} (v{bundled_ver})",
                    )
                )
                continue

            if (
                dst_stat.st_size == src_stat.st_size
                and dst_stat.st_mtime_ns >= src_stat.st_mtime_ns
            ):
                # Byte-identical copy written after the bundled file: the common
                # case at every restart, and it costs two stats instead of two
                # full JSON parses.
                continue

            bundled_ver = _get_playlist_version(playlist_file)
            existing_ver = _get_playlist_version(dest_file)
            if _compare_versions(bundled_ver, existing_ver) > 0:
                _copy_playlist_file(playlist_file, dest_file)
                log.append(
                    (
                        "info",
                        f"Updated playlist {playlist_file.name}: "
                        f"v{existing_ver} -> v{bundled_ver}",
                    )
                )
        except OSError as err:
            log.append(
                ("warning", f"Failed to process playlist {playlist_file.name}: {err}")
            )

    return log, playlist_files


def _copy_playlist_file(src: Path, dst: Path) -> None:
    """Copy file contents, creating parent dirs (runs in executor).

    #1402 B3: folds the previously-on-event-loop ``mkdir`` in here.
    """
    dst.parent.mkdir(parents=True, exist_ok=True)
    content = src.read_text(encoding="utf-8")
    dst.write_text(content, encoding="utf-8")


async def _copy_bundled_playlists(dest_dir: Path) -> None:
    """Copy bundled playlists to destination, updating if bundled version is newer."""
    # Bundled playlists are in custom_components/beatify/playlists/
    bundled_dir = Path(__file__).parent.parent / "playlists"

    loop = asyncio.get_running_loop()

    # #1402 B3: `exists()` is a blocking syscall — run it (and the walk) in the
    # executor instead of on the event loop.
    if not await loop.run_in_executor(None, bundled_dir.exists):
        return

    # #2572: walk + stat + copy in a single hop instead of one per playlist.
    log, playlist_files = await loop.run_in_executor(
        None, _copy_bundled_playlists_sync, bundled_dir, dest_dir
    )
    for level, message in log:
        getattr(_LOGGER, level)(message)

    # #1864: every current playlist is on disk now, so anything left at a former
    # path is a stranded duplicate. Runs after the copy loop precisely so the
    # "current copy exists" check can never fail for a playlist we still ship.
    bundled_by_name = _index_bundled_by_name(playlist_files, bundled_dir)
    removed = await loop.run_in_executor(
        None, _prune_relocated_playlists, dest_dir, bundled_by_name
    )
    if removed:
        _LOGGER.info(
            "Removed %d stale playlist copy/copies left at a former path: %s",
            len(removed),
            ", ".join(removed),
        )


def single_artist(songs: list[Any]) -> str | None:
    """The one primary artist of a playlist, or None when there are several."""
    names = [
        primary_artist(s.get("artist")) if isinstance(s, dict) else "" for s in songs
    ]
    if len({n.casefold() for n in names}) != 1:
        return None
    return names[0] or None


def validate_playlist(
    data: dict[str, Any],
    *,
    rejected_songs: list[dict[str, Any]] | None = None,
) -> tuple[bool, list[str]]:
    """Validate playlist structure. Returns (is_valid, list_of_errors).

    Args:
        data: The parsed playlist document.
        rejected_songs: Optional out-param. When a list is passed, it is
            populated in place with one structured record per song that has
            at least one validation problem::

                {"index": 1, "title": "...", "artist": "...",
                 "reasons": ["year 1500 out of range", "no valid URI"]}

            This lets callers surface *which* tracks dropped and *why* to the
            host (#1576) instead of the positional ``errors`` strings alone.
            ``title``/``artist`` are ``None`` when missing. Passing this param
            never changes which songs/playlists are accepted or rejected — it
            only makes the existing rejections observable.

    """
    errors: list[str] = []
    max_year = _max_year()

    # Check required top-level fields
    if not isinstance(data.get("name"), str) or not data["name"].strip():
        errors.append("Missing or empty 'name' field")

    songs = data.get("songs")
    if not isinstance(songs, list):
        errors.append("Missing or invalid 'songs' array")
        return (False, errors)

    if len(songs) == 0:
        errors.append("Playlist has no songs")

    # Validate each song
    for i, song in enumerate(songs):
        if not isinstance(song, dict):
            errors.append(f"Song {i + 1}: not a valid object")
            if rejected_songs is not None:
                rejected_songs.append(
                    {
                        "index": i + 1,
                        "title": None,
                        "artist": None,
                        "reasons": ["not a valid object"],
                    }
                )
            continue

        # Per-song reasons collected without the "Song N:" prefix so callers
        # can render them per track. The prefixed variant is appended to the
        # flat ``errors`` list below to keep the legacy string output identical.
        song_reasons: list[str] = []

        # #697: title and artist are required for gameplay (challenge + reveal).
        title = song.get("title")
        if not isinstance(title, str) or not title.strip():
            song_reasons.append("missing or empty 'title'")
        artist = song.get("artist")
        if not isinstance(artist, str) or not artist.strip():
            song_reasons.append("missing or empty 'artist'")

        # Check year
        year = song.get("year")
        if not isinstance(year, int):
            song_reasons.append("missing or invalid 'year' (must be integer)")
        elif not (MIN_YEAR <= year <= max_year):
            song_reasons.append(f"year {year} out of range")

        # Check URIs - validate patterns and ensure at least one valid URI exists
        has_valid_uri = False
        for field, pattern, expected in _URI_FIELDS:
            value = song.get(field)
            if isinstance(value, str) and value.strip():
                if re.match(pattern, value):
                    has_valid_uri = True
                else:
                    song_reasons.append(f"'{field}' invalid (expected {expected})")

        # Error if no valid URI found
        if not has_valid_uri:
            song_reasons.append("no valid URI")

        # Story 20.2: Validate alt_artists if present (optional field)
        alt_artists = song.get("alt_artists")
        if alt_artists is not None:
            if not isinstance(alt_artists, list):
                song_reasons.append("'alt_artists' must be an array")
            else:
                for j, alt in enumerate(alt_artists):
                    if not isinstance(alt, str) or not alt.strip():
                        song_reasons.append(
                            f"'alt_artists[{j}]' must be non-empty string"
                        )
                # Log warning if fewer than 2 alternatives (weak challenge)
                valid_alts = [
                    a for a in alt_artists if isinstance(a, str) and a.strip()
                ]
                if len(valid_alts) < 2:
                    _LOGGER.debug(
                        "Song %d has only %d alt_artists (2 recommended)",
                        i + 1,
                        len(valid_alts),
                    )

        # Flush this song's reasons into the flat error list (prefixed, in the
        # same order as before) and, if requested, into the structured out-param.
        for reason in song_reasons:
            errors.append(f"Song {i + 1}: {reason}")
        if song_reasons and rejected_songs is not None:
            rejected_songs.append(
                {
                    "index": i + 1,
                    "title": title if isinstance(title, str) else None,
                    "artist": artist if isinstance(artist, str) else None,
                    "reasons": song_reasons,
                }
            )

    return (len(errors) == 0, errors)


def summarize_rejected_songs(
    rejected_songs: list[dict[str, Any]],
    *,
    limit: int = 5,
) -> str:
    """Render the structured rejections from :func:`validate_playlist`.

    Produces a short, host-readable one-liner such as::

        "Bohemian Rhapsody — Queen (year 1500 out of range); Song #4 (no
        valid URI); +3 more"

    Used for the INFO load summary (#1576) and the import error response so a
    host loading a flawed playlist sees *which* tracks dropped and *why*.
    """
    parts: list[str] = []
    for song in rejected_songs[:limit]:
        title = song.get("title")
        artist = song.get("artist")
        if title and artist:
            label = f"{title} — {artist}"
        elif title:
            label = str(title)
        else:
            label = f"Song #{song.get('index', '?')}"
        reasons = ", ".join(song.get("reasons", [])) or "invalid"
        parts.append(f"{label} ({reasons})")
    remaining = len(rejected_songs) - limit
    if remaining > 0:
        parts.append(f"+{remaining} more")
    return "; ".join(parts)


def _ytmusic_free_uri(youtube_music_uri: str | None) -> str | None:
    """Build a `ytmusic_free://track/<video id>` URI from a YouTube Music link.

    Returns ``None`` when there is no link or the link carries no ``v=``
    parameter, so a song without YouTube data is simply not playable on this
    provider rather than producing a malformed URI that fails at the speaker.
    """
    if not youtube_music_uri:
        return None
    match = re.search(r"[?&]v=([a-zA-Z0-9_-]{11})(?:&|$)", youtube_music_uri)
    if not match:
        return None
    return f"ytmusic_free://track/{match.group(1)}"


def _resolve_apple_music(song: dict[str, Any], storefront: str | None) -> str | None:
    """Apple Music: storefront-aware resolution (#808 follow-up).

    Beatify's playlists historically stored a single Apple Music URI per song
    (typically a US-storefront track ID); for users on other storefronts (DE,
    GB, FR, ...) some subset isn't in their regional catalog. The
    ``uri_apple_music_by_region`` map (populated by
    ``scripts/fetch_apple_music_regions.py``) gives per-region track IDs, or an
    explicit None for confirmed-unavailable — which is why an explicit key wins
    even when its value is None: the caller then skips the song silently
    instead of asking MA for a track that is not there.
    """
    if storefront:
        regional = song.get("uri_apple_music_by_region") or {}
        if storefront in regional:
            # Explicit per-region answer (URI string OR None).
            return regional[storefront]
    # No storefront, or no per-region data: fall back to legacy field.
    return song.get("uri_apple_music") or None


def _resolve_ytmusic_free(song: dict[str, Any], _storefront: str | None) -> str | None:
    """ytmusic_free: derived, not stored (#2426).

    The third-party ``ytmusic_free`` provider keys tracks by the YouTube video
    id, which is exactly what sits in ``uri_youtube_music`` — so the URI is
    built here instead of adding a second catalogue field holding a copy of the
    same id that could then drift out of step with it.

    Deriving in this one function is enough for the whole stack:
    ``filter_songs_for_provider`` calls it, ``PlaylistManager`` caches the
    result as ``_precomputed_uri``, and ``_get_ma_uri_candidates`` always tries
    ``_resolved_uri`` first — so nothing downstream needs a branch.
    """
    return _ytmusic_free_uri(song.get("uri_youtube_music"))


def _resolve_amazon_music(song: dict[str, Any], _storefront: str | None) -> str | None:
    """Amazon Music: a synthetic identity, because there is no track URI.

    Alexa is asked for the song in words, so nothing per-track exists to
    return. We still must return a *distinct* value per song, because
    ``PlaylistManager`` uses it both as the dedup key (``__init__``) and as the
    played-tracking key (``mark_played``). Returning a single constant for
    every song collapsed the whole playlist to one playable track and ended
    every Alexa game after round 1 (#1361). ``_resolved_uri`` is only ever
    consumed for Alexa text search (artist+title), never as a real media URI,
    so this synthetic key is purely internal.
    """
    artist = (song.get("artist") or "").strip().casefold()
    title = (song.get("title") or "").strip().casefold()
    if artist or title:
        return f"amazon:{artist}|{title}"
    # No metadata at all — fall back to the song's id so it stays distinct.
    song_id = song.get("id")
    if song_id is not None:
        return f"amazon:id:{song_id}"
    return None


#: Providers whose URI is not simply "the first stored field that has a value".
#: A provider absent here is resolved from its ``playback_uri_fields``; one
#: present here says so with a function instead of an ``if`` in a chain that
#: used to grow by one branch per provider (#2713).
_SPECIAL_RESOLVERS: dict[str, Callable[[dict[str, Any], str | None], str | None]] = {
    PROVIDER_APPLE_MUSIC: _resolve_apple_music,
    PROVIDER_YTMUSIC_FREE: _resolve_ytmusic_free,
    PROVIDER_AMAZON_MUSIC: _resolve_amazon_music,
}


def get_song_uri(
    song: dict[str, Any],
    provider: str,
    storefront: str | None = None,
) -> str | None:
    """
    Get the URI for a song based on the provider.

    Args:
        song: Song dictionary with uri fields
        provider: Provider identifier (a key of ``providers.PROVIDERS_BY_ID``)
        storefront: For Apple Music, the user's regional storefront code
            (e.g. "us", "de", "gb"). Used to resolve per-region track IDs
            from ``uri_apple_music_by_region`` when present (#808 follow-up).
            None means "use the legacy single-URI field" (typically a US
            track ID). Other providers ignore this param.

    Returns:
        URI string for the provider/storefront, or None if not available.
        For Apple Music with a storefront set: returns None when the
        ``uri_apple_music_by_region`` map explicitly lists the region as
        unavailable (key present, value is None) — this lets the caller
        skip the song silently without ever calling MA.

    """
    spec = get_provider(provider)
    if spec is None:
        return None

    special = _SPECIAL_RESOLVERS.get(provider)
    if special is not None:
        return special(song, storefront)

    # The ordinary case: the first stored field that has a value. Spotify's
    # explicit `uri_spotify` outranks the legacy `uri`; every other provider
    # has a single field.
    for field in spec.playback_uri_fields:
        value = song.get(field)
        if value:
            return value
    return None


def get_playback_uri(song: dict[str, Any]) -> str | None:
    """
    Get the URI a song is currently played back with.

    Prefers the provider-resolved URI (``_resolved_uri``, set once the song
    has been resolved against the active provider/storefront) and falls back
    to the song's generic ``uri`` field.

    Args:
        song: Song dictionary.

    Returns:
        The resolved playback URI, the generic URI, or None if neither set.

    """
    return song.get("_resolved_uri") or song.get("uri")


def filter_songs_for_provider(
    songs: list[dict[str, Any]],
    provider: str,
    storefront: str | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """
    Filter songs to only those available for the specified provider.

    Args:
        songs: List of song dictionaries
        provider: Provider identifier (PROVIDER_SPOTIFY or PROVIDER_APPLE_MUSIC)
        storefront: For Apple Music, the user's regional storefront code. Must
            be threaded through to ``get_song_uri`` so storefront-only tracks
            (present in ``uri_apple_music_by_region`` but absent from the legacy
            ``uri_apple_music`` field) are kept instead of dropped by a
            storefront-blind pre-filter (#1402 B3). Other providers ignore it.

    Returns:
        Tuple of (filtered_songs, skipped_count)

    """
    filtered: list[dict[str, Any]] = []
    skipped = 0

    for song in songs:
        uri = get_song_uri(song, provider, storefront)
        if uri:
            filtered.append(song)
        else:
            year = song.get("year", "unknown")
            _LOGGER.warning(
                "Skipping song (year %s) - no URI for provider '%s'", year, provider
            )
            skipped += 1

    return (filtered, skipped)


def count_songs_per_provider(songs: list[dict[str, Any]]) -> dict[str, int]:
    """``{"<provider>_count": n}`` — how many songs each provider can play.

    A song counts when any of that provider's catalogue URI fields holds a
    value matching its pattern (#708); Spotify's legacy ``uri`` counts as well
    as ``uri_spotify``, which falls out of the registry rather than out of a
    special case here. Alexa text search plays anything, so Amazon Music counts
    every song. Providers that keep no catalogue coverage — Crate Digger reads
    the host's own library, ytmusic_free derives its URI — report no count at
    all, which is what the admin already expects.

    Derived from the registry (#2713): a new provider gets its count in the
    same commit it is declared, instead of a coverage number that silently
    stays at zero.
    """
    counts: dict[str, int] = {}
    for provider in PROVIDERS:
        if not provider.counted:
            continue
        if provider.counts_every_song:
            counts[provider.count_key] = len(songs)
            continue
        counts[provider.count_key] = sum(
            1
            for song in songs
            if any(
                isinstance(song.get(f.name), str) and re.match(f.pattern, song[f.name])
                for f in provider.catalogue_uris
            )
        )
    return counts


# hass.data[DOMAIN] key holding the memoised discovery result (#1704). Metadata
# only (#4113): the songs are loaded per file on demand, see
# ``async_load_playlist_songs``.
_DISCOVERY_CACHE_KEY = "_playlist_discovery_cache"

# Parsed songs per playlist file (#4113), filled on demand and dropped after a
# while — the same trade the library pool makes (``library/pool.py``): a second
# load during a party is a dict lookup, an idle Raspberry Pi holds nothing.
_SONG_CACHE_KEY = "_playlist_song_cache"
_SONG_CACHE_TTL = 900.0  # seconds

# --- Transient smart-mix files (#1538 / #1547, excluded here since #2639) ----
# The Smart Playlist Mixer writes one throwaway document per game start to
# ``<playlist dir>/mix/__mix__-<uuid>.json`` and unlinks stale ones an hour
# later. It is an implementation detail of a single start-game call, never
# catalogue content — which is why the mixer itself already refuses to re-mix
# one.
#
# #2639: it must therefore stay out of discovery altogether. Fingerprinting it
# meant every mix write AND every cleanup unlink changed the signature, so the
# start-game call that follows milliseconds later — the one that exists to reuse
# the cached parse (#1766) — plus the 3 s lobby poll re-read, re-parsed and
# re-validated the entire catalogue (66 files / 13 MB / 8.4k songs) while the
# host was already looking at a spinner. Skipping these files keeps the
# signature made of catalogue content only: a real add / edit / delete still
# changes it and still invalidates, a mix no longer does. Skipping them from the
# walk (rather than from the fingerprint alone) also keeps the transient
# document out of the hub playlist list, where it used to appear as a
# ``source: "bundled"`` playlist until cleanup.
#
# These constants live here, not in ``server/mix_views.py``, because that module
# imports from this one — the reverse direction would be an import cycle.
TRANSIENT_MIX_PREFIX = "__mix__"
TRANSIENT_MIX_SUBDIR = "mix"


def is_transient_mix(path: str | Path) -> bool:
    """True if ``path`` points at a transient smart-mix file.

    Matches on the ``mix/`` parent dir OR a ``__mix__``-prefixed filename so
    EVERY uniquely-named transient mix (``__mix__-<uuid>.json``) is recognised,
    not just the legacy fixed ``__mix__.json`` (#1547).
    """
    if not path:
        return False
    p = Path(path)
    return p.parent.name == TRANSIENT_MIX_SUBDIR or p.name.startswith(
        TRANSIENT_MIX_PREFIX
    )


# Signature entry per playlist file: (absolute path, mtime_ns, size). The whole
# tuple of these — sorted, over every *.json under the playlist dir — is the
# cache key. It changes on add / delete (path set changes) AND on in-place edit
# (mtime_ns / size change), so a save / mix / delete self-invalidates the cache
# with no explicit hook needed in those write paths (#1704).
_DiscoverySig = tuple[tuple[str, int, int], ...]


def _discover_playlists_sync(
    playlist_dir: Path, cached_sig: _DiscoverySig | None
) -> tuple[list[dict], _DiscoverySig] | None:
    """Walk + read + parse + validate + count every playlist, in ONE executor job.

    #1704: previously only the raw file reads ran in the executor while
    ``json.loads`` + ``validate_playlist`` (~6 regexes/song) + 5 provider-count
    passes ran on the event loop on every ``/api/status`` request. This does the
    whole job off-loop and returns finished dicts.

    Returns ``None`` when ``cached_sig`` matches the current on-disk signature
    (i.e. nothing changed → the caller reuses its cached result). Otherwise
    returns ``(metas, signature)`` where ``metas`` is the public discovery
    payload. The parsed songs are deliberately dropped file by file (#4113):
    keeping them held the whole catalogue in memory, and held it twice while a
    changed catalogue was being re-parsed.
    """
    if not playlist_dir.exists():
        empty_sig: _DiscoverySig = ()
        if cached_sig == empty_sig:
            return None
        return [], empty_sig

    # Offload blocking glob to executor to avoid scandir in event loop (#516).
    # Transient smart-mix files are skipped here so neither the signature nor
    # the parsed result ever sees them (#2639, see ``is_transient_mix``).
    json_files = sorted(
        f for f in playlist_dir.glob("**/*.json") if not is_transient_mix(f)
    )

    sig_parts: list[tuple[str, int, int]] = []
    for f in json_files:
        try:
            st = f.stat()
        except OSError:
            continue
        sig_parts.append((str(f), st.st_mtime_ns, st.st_size))
    signature: _DiscoverySig = tuple(sig_parts)

    # Cache hit: nothing added/removed/edited since the last full parse.
    if cached_sig is not None and cached_sig == signature:
        return None

    playlists: list[dict] = []
    for json_file in json_files:
        try:
            rel = json_file.relative_to(playlist_dir)
            source = (
                "community"
                if rel.parts and rel.parts[0] in ("community", "user")
                else "bundled"
            )
            data = json.loads(json_file.read_text(encoding="utf-8"))
            rejected_songs: list[dict[str, Any]] = []
            is_valid, errors = validate_playlist(data, rejected_songs=rejected_songs)

            # Count songs per provider (Story 17.1), validating URI patterns (#708).
            songs = data.get("songs", [])
            provider_counts = count_songs_per_provider(songs)

            # #716: skip playlists with no songs entirely — they only confuse the UI.
            if not is_valid and len(songs) == 0:
                _LOGGER.debug(
                    "Skipping empty playlist from discovery: %s", json_file.name
                )
                continue

            playlists.append(
                {
                    "path": str(json_file),
                    "filename": json_file.name,
                    "name": data.get("name", json_file.stem),
                    "source": source,
                    "author": data.get("author"),
                    "description": data.get("description"),
                    "language": data.get("language"),
                    "added_date": data.get("added_date"),
                    "version": data.get("version"),
                    "tags": data.get("tags", []),  # Issue #70: Tag-based filtering
                    "song_count": len(songs),
                    # #4293: set when every song has this primary artist.
                    "single_artist": single_artist(songs),
                    **provider_counts,
                    "is_valid": is_valid,
                    "errors": errors,
                    # #1576: structured per-song rejections so the playlist
                    # browser can show *which* tracks dropped and why, not just
                    # the positional "Song N: ..." strings.
                    "rejected_songs": rejected_songs,
                }
            )
        except json.JSONDecodeError as e:
            try:
                rel = json_file.relative_to(playlist_dir)
                source = (
                    "community"
                    if rel.parts and rel.parts[0] in ("community", "user")
                    else "bundled"
                )
            except ValueError:
                source = "bundled"
            playlists.append(
                {
                    "path": str(json_file),
                    "filename": json_file.name,
                    "name": json_file.stem,
                    "source": source,
                    "author": None,
                    "description": None,
                    "language": None,
                    "added_date": None,
                    "version": None,
                    "tags": [],  # Issue #70
                    "song_count": 0,
                    **count_songs_per_provider([]),
                    "is_valid": False,
                    "errors": [f"Invalid JSON: {e}"],
                    "rejected_songs": [],
                }
            )
        except OSError as e:  # pragma: no cover - I/O edge (file vanished mid-walk)
            _LOGGER.debug("Skipping unreadable playlist %s: %s", json_file, e)
            continue

    _LOGGER.debug("Found %d playlists", len(playlists))
    return playlists, signature


async def async_discover_playlists(hass: HomeAssistant) -> list[dict]:
    """Discover all playlist files in the playlist directory (memoised, #1704).

    The entire walk/read/parse/validate/count runs in ONE executor job (never on
    the event loop) and the resulting metadata is cached in ``hass.data[DOMAIN]``
    keyed by an on-disk signature (path set + each file's mtime + size). A cache
    hit re-uses the result; any save / mix / delete changes the signature and
    transparently invalidates it — no explicit hook in the write paths, and no
    staleness.
    """
    playlist_dir = get_playlist_directory(hass)
    domain_data = hass.data.setdefault(DOMAIN, {})
    cache = domain_data.get(_DISCOVERY_CACHE_KEY)
    cached_sig: _DiscoverySig | None = cache["sig"] if cache else None

    # Offload the whole walk/read/parse/validate/count to the executor (matches
    # the original discovery, which used loop.run_in_executor(None, …) for its
    # glob + reads — #516/#1402 B3). Doing it in one job keeps the event loop
    # free of the ~47 json.loads + validate + 50k regex evals per request.
    loop = asyncio.get_running_loop()
    result = await loop.run_in_executor(
        None, _discover_playlists_sync, playlist_dir, cached_sig
    )

    if result is None:
        # Signature unchanged → serve the memoised metadata.
        return cache["metas"]

    metas, signature = result
    domain_data[_DISCOVERY_CACHE_KEY] = {"sig": signature, "metas": metas}
    return metas


# (mtime_ns, size) of one playlist file: the key of its cached song list.
_FileSig = tuple[int, int]


class PlaylistSongs(NamedTuple):
    """The parsed content of one playlist file that a game needs."""

    songs: list[dict[str, Any]]
    name: Any  # the document's raw "name" value, if any


def _read_playlist_songs(
    path: Path, cached_sig: _FileSig | None
) -> tuple[_FileSig, PlaylistSongs | None] | None:
    """Stat and, if changed, read + parse one playlist file (blocking).

    Returns ``None`` when the file does not exist, ``(sig, None)`` when
    ``cached_sig`` is still current, and ``(sig, content)`` otherwise. Read and
    parse errors raise ``OSError`` / ``ValueError``.
    """
    try:
        st = path.stat()
    except FileNotFoundError:
        return None
    sig = (st.st_mtime_ns, st.st_size)
    if sig == cached_sig:
        return sig, None
    parsed = json.loads(path.read_text(encoding="utf-8"))
    return sig, PlaylistSongs(parsed.get("songs", []), parsed.get("name"))


def _drop_cached_songs(store: dict[str, Any], key: str) -> None:
    """Forget one file's cached songs (and cancel its eviction timer)."""
    cached = store.pop(key, None)
    if cached is not None:
        cached["evict"].cancel()


async def async_load_playlist_songs(
    hass: HomeAssistant, path: Path
) -> PlaylistSongs | None:
    """Load one playlist file's songs for READ-ONLY use (#4113).

    Cached per file, keyed by mtime and size so any write is picked up by the
    next load, and evicted ``_SONG_CACHE_TTL`` seconds after it was read.
    Returns ``None`` when the file does not exist.

    THE RETURNED LIST IS SHARED. Callers must not mutate it or its songs.

    Transient smart-mix files are never cached: each is read by exactly one
    game start.
    """
    store: dict[str, Any] = hass.data.setdefault(DOMAIN, {}).setdefault(
        _SONG_CACHE_KEY, {}
    )
    key = str(path)
    cached = store.get(key)
    result = await asyncio.get_running_loop().run_in_executor(
        None, _read_playlist_songs, path, cached["sig"] if cached else None
    )
    if result is None:
        _drop_cached_songs(store, key)
        return None
    sig, content = result
    if content is None:
        # Unchanged signature: only possible when a cached entry was passed in.
        assert cached is not None
        return cached["content"]

    _drop_cached_songs(store, key)
    if not is_transient_mix(path):
        store[key] = {
            "sig": sig,
            "content": content,
            "evict": hass.loop.call_later(_SONG_CACHE_TTL, store.pop, key, None),
        }
    return content


# Every field a song may carry a playable URI in, as the create-game loader has
# always checked it. Kept as a literal list rather than derived from the
# provider registry: this is the historic gate for "is this song usable at
# all", and widening it here would quietly change which songs a game gets.
# ``uri_ma_library`` is the one deliberate addition (#3155): saved Crate Digger
# playlists carry only that field, and ``validate_playlist`` already accepts it.
_SONG_URI_FIELDS = (
    "uri",
    "uri_spotify",
    "uri_youtube_music",
    "uri_tidal",
    "uri_deezer",
    "uri_apple_music",
    "uri_ma_library",
)


async def async_load_songs_from_paths(
    hass: HomeAssistant, playlist_paths: list[str]
) -> tuple[list[dict[str, Any]], list[str]]:
    """Load the songs of ``playlist_paths`` (relative to the playlist dir).

    #2648: the create-game view grew this loader; the rematch needs the same
    one now, because a rematch may arrive with a different playlist. A second
    copy of a path-traversal guard is not defence, it is a copy that goes
    stale — so the loop lives here and both callers share it.

    Each returned song is tagged with ``_playlist_source`` (the relative path
    the caller sent), exactly as the game has always tagged them, and with
    ``_playlist_name`` (the playlist's display name, #3906) when it has one. Returns
    ``(songs, warnings)``; the warnings name every path or song that was
    skipped, and the caller decides whether an empty song list is an error.
    """
    playlist_dir = get_playlist_directory(hass)
    warnings: list[str] = []
    songs: list[dict[str, Any]] = []

    # #4113: only the selected files are loaded, off the event loop, through the
    # per-file cache. The memoised metadata supplies the display names.
    metas = await async_discover_playlists(hass)
    discovered = {str(m.get("path")) for m in metas}
    # #3906: the playlist's own display name travels with its songs, so the
    # share card can say "80s Hits" instead of title-casing the file name.
    names_by_path = {
        str(m.get("path")): m["name"]
        for m in metas
        if isinstance(m.get("name"), str) and m["name"].strip()
    }

    for playlist_path in playlist_paths:
        try:
            full_path = playlist_dir / playlist_path
            # Security: prevent path traversal attacks.
            try:
                if not full_path.resolve().is_relative_to(playlist_dir.resolve()):
                    warnings.append(f"Invalid playlist path: {playlist_path}")
                    continue
            except ValueError:
                warnings.append(f"Invalid playlist path: {playlist_path}")
                continue

            content = await async_load_playlist_songs(hass, full_path.resolve())
            if content is None:
                warnings.append(f"Playlist not found: {playlist_path}")
                continue
            playlist_songs = content.songs
            display_name = names_by_path.get(str(full_path))
            if (
                str(full_path) not in discovered
                and isinstance(content.name, str)
                and content.name.strip()
            ):
                display_name = content.name

            for song in playlist_songs:
                has_uri = any(song.get(k) for k in _SONG_URI_FIELDS)
                if "year" in song and has_uri:
                    tagged = dict(song)
                    tagged["_playlist_source"] = playlist_path
                    if display_name:
                        tagged["_playlist_name"] = display_name
                    songs.append(tagged)
                else:
                    warnings.append(
                        f"Invalid song in {playlist_path}: missing year or uri"
                    )

        except (OSError, ValueError) as err:
            warnings.append(f"Failed to load {playlist_path}: {err}")

    return songs, warnings


#: How many named tiles the end screen offers before the "search all" tile
#: (#2648). Six tiles fit a phone in two rows; the sixth is always search, so
#: five of them name a playlist.
NEXT_PLAYLIST_TILE_COUNT = 5


def playlist_rel_path(playlist_dir: Path, meta: dict[str, Any]) -> str:
    """Return a discovery meta's path relative to the playlist directory.

    Discovery reports absolute paths; every client-facing API — the wizard, the
    create-game body, ``GameState.playlists`` — speaks the relative one. Falls
    back to the filename when the meta somehow sits outside the directory,
    which keeps a malformed entry out of the picker rather than crashing it.
    """
    try:
        return str(Path(meta["path"]).relative_to(playlist_dir))
    except (KeyError, ValueError):
        return str(meta.get("filename", ""))


def build_next_playlist_tiles(
    playlists: list[dict[str, Any]],
    playlist_dir: Path,
    current_paths: list[str],
    recent_stems: list[str],
    limit: int = NEXT_PLAYLIST_TILE_COUNT,
) -> list[dict[str, Any]]:
    """Pick the playlists the end screen offers as tiles (#2648).

    The rule is mechanical, in three passes, so the same room always sees the
    same grid:

    1. **The one just played** comes first and is marked ``current``. A game
       built from several playlists collapses into a single tile that re-plays
       the whole selection — that is what "again" means for such a game.
    2. **Most recently played, newest first**, from the local analytics game
       log (``recent_stems`` — file stems, which is what a GameRecord stores).
       This is the answer to "what does this household actually put on".
    3. **The catalogue, in discovery order**, to fill whatever the first two
       passes left empty. A fresh install has no history at all, and a grid of
       two tiles next to a search box is worse than a full one.

    Playlists that discovery found unusable (no playable songs) never make it
    into a tile — offering one is offering a dead end.
    """
    by_rel: dict[str, dict[str, Any]] = {}
    by_stem: dict[str, dict[str, Any]] = {}
    for meta in playlists:
        if not meta.get("song_count"):
            continue
        rel = playlist_rel_path(playlist_dir, meta)
        if not rel:
            continue
        by_rel[rel] = meta
        by_stem.setdefault(Path(rel).stem, meta)

    tiles: list[dict[str, Any]] = []
    used: set[str] = set()

    def tile(paths: list[str], reason: str) -> dict[str, Any]:
        metas = [by_rel[p] for p in paths]
        return {
            "paths": paths,
            "name": str(metas[0].get("name") or Path(paths[0]).stem),
            "extra": len(paths) - 1,
            "song_count": sum(int(m.get("song_count") or 0) for m in metas),
            "reason": reason,
        }

    playable_current = [p for p in current_paths if p in by_rel]
    if playable_current:
        tiles.append(tile(playable_current, "current"))
        used.update(playable_current)

    for stem in recent_stems:
        if len(tiles) >= limit:
            break
        recent_meta = by_stem.get(stem)
        if recent_meta is None:
            continue
        rel = playlist_rel_path(playlist_dir, recent_meta)
        if rel in used:
            continue
        used.add(rel)
        tiles.append(tile([rel], "recent"))

    for rel in by_rel:
        if len(tiles) >= limit:
            break
        if rel in used:
            continue
        used.add(rel)
        tiles.append(tile([rel], "catalog"))

    return tiles


# #2583: `async_load_and_validate_playlist` ended this file. It read,
# parsed and validated a playlist in one call, but all three production
# paths call `validate_playlist()` on an already-parsed document instead,
# and no caller for it exists anywhere in the history available here.
