"""Playlist songs are loaded per file on demand and evicted after a TTL (#4113).

Discovery used to keep every song of every playlist in ``hass.data`` for the
life of the process. It now keeps metadata only; the songs of a selected file
are read when a game or a mix needs them.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from unittest import mock
from unittest.mock import AsyncMock, MagicMock

from custom_components.beatify.const import DOMAIN
from custom_components.beatify.game import playlist as pl
from custom_components.beatify.server.mix_views import _async_load_mix_sources


def _song(tag: str, year: int = 1985) -> dict:
    return {
        "artist": "Artist " + tag,
        "title": "Song " + tag,
        "year": year,
        "uri": "spotify:track:" + tag.rjust(22, "0"),
    }


def _write(pdir: Path, filename: str, songs: list, **extra) -> Path:
    target = pdir / filename
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({**extra, "songs": songs}), encoding="utf-8")
    return target.resolve()


def _hass(pdir: Path) -> MagicMock:
    hass = MagicMock()
    hass.config.path = MagicMock(return_value=str(pdir))
    hass.data = {}
    hass.async_add_executor_job = AsyncMock(side_effect=lambda fn, *a: fn(*a))
    return hass


def _catalogue(tmp_path: Path) -> Path:
    pdir = tmp_path / "beatify" / "playlists"
    _write(pdir, "80s.json", [_song("0001"), _song("0002")], name="80s", tags=["pop"])
    _write(pdir, "rock.json", [_song("0003")], name="Rock", tags=["rock"])
    return pdir


def _cached_files(hass: MagicMock) -> set[str]:
    return {Path(k).name for k in hass.data[DOMAIN].get(pl._SONG_CACHE_KEY, {})}


async def test_discovery_keeps_no_songs(tmp_path):
    hass = _hass(_catalogue(tmp_path))

    metas = await pl.async_discover_playlists(hass)

    assert [m["song_count"] for m in metas] == [2, 1]
    assert set(hass.data[DOMAIN]) == {pl._DISCOVERY_CACHE_KEY}
    assert "Song 0001" not in repr(hass.data[DOMAIN])


async def test_game_start_loads_only_the_selected_file(tmp_path):
    hass = _hass(_catalogue(tmp_path))

    songs, warnings = await pl.async_load_songs_from_paths(hass, ["80s.json"])

    assert warnings == []
    assert songs == [
        {**_song(tag), "_playlist_source": "80s.json", "_playlist_name": "80s"}
        for tag in ("0001", "0002")
    ]
    assert _cached_files(hass) == {"80s.json"}
    # Tagging must not leak into the shared cached songs.
    cached = next(iter(hass.data[DOMAIN][pl._SONG_CACHE_KEY].values()))
    assert cached["content"].songs == [_song("0001"), _song("0002")]
    again, _ = await pl.async_load_songs_from_paths(hass, ["80s.json"])
    assert again == songs


async def test_playlist_names_match_the_discovered_and_late_files(tmp_path):
    pdir = _catalogue(tmp_path)
    _write(pdir, "unnamed.json", [_song("0004")])
    hass = _hass(pdir)

    songs, _ = await pl.async_load_songs_from_paths(hass, ["unnamed.json"])
    assert songs[0]["_playlist_name"] == "unnamed"  # discovery's stem fallback

    _write(pdir, "mix/__mix__-abc.json", [_song("0005")], name="Smart Mix")
    songs, _ = await pl.async_load_songs_from_paths(hass, ["mix/__mix__-abc.json"])
    assert songs[0]["_playlist_name"] == "Smart Mix"
    assert _cached_files(hass) == {"unnamed.json"}  # mixes are never cached


async def test_missing_and_broken_files_are_warned_about(tmp_path):
    pdir = _catalogue(tmp_path)
    (pdir / "broken.json").write_text("{", encoding="utf-8")
    hass = _hass(pdir)

    songs, warnings = await pl.async_load_songs_from_paths(
        hass, ["gone.json", "broken.json"]
    )

    assert songs == []
    assert warnings[0] == "Playlist not found: gone.json"
    assert warnings[1].startswith("Failed to load broken.json: ")


async def test_entry_is_evicted_after_the_ttl(tmp_path):
    pdir = _catalogue(tmp_path)
    hass = _hass(pdir)

    await pl.async_load_playlist_songs(hass, (pdir / "80s.json").resolve())

    hass.loop.call_later.assert_called_once()
    delay, evict, *args = hass.loop.call_later.call_args.args
    assert delay == pl._SONG_CACHE_TTL
    evict(*args)
    assert _cached_files(hass) == set()


async def test_changed_file_replaces_its_entry_and_timer(tmp_path):
    pdir = _catalogue(tmp_path)
    hass = _hass(pdir)
    path = (pdir / "80s.json").resolve()
    first = await pl.async_load_playlist_songs(hass, path)

    stat = path.stat()
    _write(pdir, "80s.json", [_song("0009")], name="80s")
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))
    second = await pl.async_load_playlist_songs(hass, path)

    assert first.songs != second.songs == [_song("0009")]
    hass.loop.call_later.return_value.cancel.assert_called_once()
    assert len(hass.data[DOMAIN][pl._SONG_CACHE_KEY]) == 1


async def test_deleted_file_drops_its_entry(tmp_path):
    pdir = _catalogue(tmp_path)
    hass = _hass(pdir)
    path = (pdir / "80s.json").resolve()
    await pl.async_load_playlist_songs(hass, path)

    path.unlink()

    assert await pl.async_load_playlist_songs(hass, path) is None
    assert _cached_files(hass) == set()


async def test_mixer_loads_only_matching_playlists(tmp_path):
    hass = _hass(_catalogue(tmp_path))
    metas = await pl.async_discover_playlists(hass)
    # The fixtures carry no language/author, validity is not the subject here.
    metas = [{**m, "is_valid": True} for m in metas]

    with mock.patch.object(
        pl, "_read_playlist_songs", wraps=pl._read_playlist_songs
    ) as spy:
        sources = await _async_load_mix_sources(hass, metas, {"pop"})

    assert spy.call_count == 1
    assert [Path(p).name for p in sources] == ["80s.json"]
