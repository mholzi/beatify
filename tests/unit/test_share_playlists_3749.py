"""#3749: the share card names every playlist of a mixed game, not only the first."""

from __future__ import annotations

from types import SimpleNamespace

from custom_components.beatify.game.share import build_share_data


def _state(playlists: list[str]) -> SimpleNamespace:
    return SimpleNamespace(playlists=playlists, round=10, players={})


def test_single_playlist_keeps_its_name() -> None:
    assert build_share_data(_state(["70s-hits.json"]))["playlist_name"] == "70S Hits"


def test_two_playlists_add_a_count() -> None:
    data = build_share_data(_state(["70s-hits.json", "community/best-songs-ever.json"]))
    assert data["playlist_name"] == "70S Hits + 1"


def test_three_playlists_count_the_rest() -> None:
    data = build_share_data(_state(["70s-hits", "80s-hits", "community/90s.json"]))
    assert data["playlist_name"] == "70S Hits + 2"


def test_no_playlist_falls_back() -> None:
    assert build_share_data(_state([]))["playlist_name"] == "Unknown Playlist"
