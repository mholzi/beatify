"""#4090: a CSV-escaped quote (``""``) must not reach a song title or artist."""

from __future__ import annotations

import json
from pathlib import Path

PLAYLISTS = Path(__file__).resolve().parents[2] / "custom_components/beatify/playlists"


def test_no_doubled_quotes_in_titles_or_artists() -> None:
    offenders = [
        f"{path.name}: {song[field]}"
        for path in sorted(PLAYLISTS.rglob("*.json"))
        for song in json.loads(path.read_text(encoding="utf-8")).get("songs", [])
        for field in ("title", "artist")
        if '""' in str(song.get(field, ""))
    ]
    assert offenders == []
