"""#4134: the scored year of "Walking On Sunshine" is the 1985 re-recording.

The fun fact is shown on the same reveal screen as the year, so wherever it
mentions the 1983 original it must also say that the 1985 version is played.
"""

from __future__ import annotations

import json
from pathlib import Path

PLAYLISTS = Path(__file__).parents[2] / "custom_components" / "beatify" / "playlists"
RECORDING = "USCA28500452"
RE_RECORDING = {
    "fun_fact": "1985 re-recording",
    "fun_fact_de": "Neuaufnahme von 1985",
    "fun_fact_es": "regrabación de 1985",
    "fun_fact_fr": "réenregistrement de 1985",
    "fun_fact_nl": "nieuwe opname uit 1985",
    "fun_fact_it": "nuova registrazione del 1985",
}


def _songs():
    for path in sorted(PLAYLISTS.rglob("*.json")):
        for song in json.loads(path.read_text(encoding="utf-8"))["songs"]:
            if song.get("isrc") == RECORDING:
                yield path.name, song


def test_scored_year_is_the_re_recording():
    songs = list(_songs())
    assert songs
    assert {song["year"] for _, song in songs} == {1985}


def test_1983_is_only_mentioned_as_a_different_recording():
    for name, song in _songs():
        for field, phrase in RE_RECORDING.items():
            text = song.get(field, "")
            if "1983" in text:
                assert phrase in text, f"{name}: {field}"
