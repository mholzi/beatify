"""The Pinkpop playlist has its fun facts in all UI languages or in none (#4195).

A few obscure songs are left without a fact on purpose: no fact beats a
made-up one. A song must not be translated only halfway.
"""

from __future__ import annotations

import json
from pathlib import Path

PLAYLIST = (
    Path(__file__).resolve().parents[2]
    / "custom_components/beatify/playlists/community/best-of-pinkpop-50-years.json"
)
FIELDS = ["fun_fact"] + [f"fun_fact_{lang}" for lang in ("de", "es", "fr", "nl", "it")]


def test_pinkpop_fun_facts_are_complete_per_song():
    songs = json.loads(PLAYLIST.read_text(encoding="utf-8"))["songs"]
    partial = [
        song["title"]
        for song in songs
        if 0 < sum(bool(song.get(field)) for field in FIELDS) < len(FIELDS)
    ]
    assert not partial, f"{len(partial)} songs translated halfway: {partial[:10]}"
