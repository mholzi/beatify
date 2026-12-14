"""#3906: the share card names the playlist by its real display name.

It used to title-case the file name ("80Er Hits", "Top Songs Der 60Er").
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

from custom_components.beatify.const import SHARE_URL
from custom_components.beatify.game import playlist as pl
from custom_components.beatify.game.share import build_share_data


def _state(playlists, songs):
    return SimpleNamespace(playlists=playlists, round=10, players={}, songs=songs)


def test_display_name_wins_over_the_file_name() -> None:
    songs = [{"_playlist_source": "80er-hits.json", "_playlist_name": "80s Hits"}]
    data = build_share_data(_state(["80er-hits.json"], songs))
    assert data["playlist_name"] == "80s Hits"


def test_mixed_game_keeps_the_count_with_the_real_name() -> None:
    songs = [
        {"_playlist_source": "a.json", "_playlist_name": "Top Songs of the 60s"},
        {"_playlist_source": "b.json", "_playlist_name": "Other"},
    ]
    data = build_share_data(_state(["a.json", "b.json"], songs))
    assert data["playlist_name"] == "Top Songs of the 60s + 1"


def test_songs_without_a_name_fall_back_to_the_file_name() -> None:
    songs = [{"_playlist_source": "70s-hits.json"}]
    assert build_share_data(_state(["70s-hits.json"], songs))["playlist_name"] == (
        "70S Hits"
    )


def test_one_domain_on_text_and_card() -> None:
    assert build_share_data(_state([], []))["share_url"] == SHARE_URL
    assert SHARE_URL == "beatify-prod.web.app"


async def test_loader_tags_songs_with_the_playlist_display_name(tmp_path) -> None:
    pdir = tmp_path / "beatify" / "playlists"
    pdir.mkdir(parents=True)
    (pdir / "80er-hits.json").write_text(
        json.dumps(
            {
                "name": "80s Hits",
                "version": "1.0",
                "songs": [
                    {
                        "year": 1985,
                        "title": "T",
                        "artist": "A",
                        "uri_spotify": "spotify:track:1",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    hass = MagicMock()
    hass.config.path = MagicMock(return_value=str(pdir))
    hass.data = {}

    loaded, _warnings = await pl.async_load_songs_from_paths(hass, ["80er-hits.json"])

    assert loaded[0]["_playlist_name"] == "80s Hits"
    data = build_share_data(_state(["80er-hits.json"], loaded))
    assert data["playlist_name"] == "80s Hits"
