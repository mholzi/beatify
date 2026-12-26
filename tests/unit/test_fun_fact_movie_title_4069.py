"""#4069: templated fun facts name the film like the movie quiz does."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from custom_components.beatify.game.challenges import (
    fun_fact_fields,
    localize_movie,
)

PLAYLISTS = Path(__file__).parents[2] / "custom_components/beatify/playlists"


def _songs(name: str) -> list[dict]:
    return json.loads((PLAYLISTS / name).read_text(encoding="utf-8"))["songs"]


@pytest.mark.parametrize("language", ["de", "es", "fr", "it", "nl"])
def test_shipped_templated_fact_uses_the_pill_title(language: str) -> None:
    song = next(
        s
        for s in _songs("movies-100-greatest-themes.json")
        if s.get("movie") == "Snow White and the Seven Dwarfs"
        and s["title"].startswith("Heigh")
    )
    pill = localize_movie(song, language)[0]
    fact = fun_fact_fields(song)[f"fun_fact_{language}"]
    assert pill in fact
    if pill != song["movie"]:
        assert song["movie"] not in fact


def test_tv_series_template_is_localized() -> None:
    song = {
        "movie": "The X-Files",
        "movie_choices": ["The X-Files", "Lost"],
        "movie_choices_de": ["Akte X", "Lost"],
        "fun_fact_de": "Ist mit der Fernsehserie „The X-Files“ verbunden.",
    }
    assert fun_fact_fields(song)["fun_fact_de"] == (
        "Ist mit der Fernsehserie „Akte X“ verbunden."
    )


def test_running_text_english_and_unlocalized_songs_stay_as_written() -> None:
    song = {
        "movie": "Help!",
        "movie_choices": ["Help!", "Yellow Submarine"],
        "movie_choices_de": ["Hi-Hi-Hilfe!", "Yellow Submarine"],
        "fun_fact": "The Beatles wrote Help! for the film “Help!”.",
        "fun_fact_de": "Die Beatles schrieben Help! für ihren zweiten Film.",
        "fun_fact_fr": "Ce titre est associé au film « Help! ».",
    }
    fields = fun_fact_fields(song)
    assert fields["fun_fact"] == song["fun_fact"]
    assert fields["fun_fact_de"] == song["fun_fact_de"]
    assert fields["fun_fact_fr"] == song["fun_fact_fr"]
    assert fields["fun_fact_nl"] == ""


@pytest.mark.parametrize(
    ("language", "doubled"), [("fr", r"\bà au\b"), ("it", r"\ba (al|alla)\b")]
)
def test_templated_facts_do_not_double_the_preposition(
    language: str, doubled: str
) -> None:
    """#4077: 'associé à au film', 'associata a al film'."""
    bad = [
        fact
        for path in PLAYLISTS.rglob("*.json")
        for song in json.loads(path.read_text(encoding="utf-8"))["songs"]
        if re.search(doubled, fact := song.get(f"fun_fact_{language}", ""))
    ]
    assert bad == []


def test_films_are_not_called_tv_series() -> None:
    """#4096: film entries carried the "TV series" template."""
    films = {
        "Titanic",
        "Jaws",
        "Edward Scissorhands",
        "The Batman (2022)",
        "Oppenheimer",
        "Dirty Dancing",
    }
    bad = [
        (song["title"], language)
        for song in _songs("movies-100-greatest-themes.json")
        if song.get("movie") in films
        for language, slot in (
            ("", "TV series “"),
            ("_de", "Fernsehserie „"),
            ("_es", "la serie «"),
            ("_fr", "à la série «"),
            ("_it", "serie televisiva «"),
            ("_nl", "televisieserie “"),
        )
        if slot in song.get(f"fun_fact{language}", "")
    ]
    assert bad == []


def test_tv_themes_are_not_called_films() -> None:
    """#4102: TV theme entries carried the "film" template."""
    themes = {
        "Theme from Magnum, P. I. (feat. Larry Carlton)",
        "Airwolf: Main Title (Long)",
        "Charlie's Angels - Theme from the TV Series (Jack Elliot, Allyn Ferguson)",
        "Dallas - Theme from the TV Series - Season 1",
    }
    songs = [
        song
        for song in _songs("movies-100-greatest-themes.json")
        if song["title"] in themes
    ]
    assert len(songs) == len(themes)
    for song in songs:
        for language, slot in (
            ("", "TV series “"),
            ("_de", "Fernsehserie „"),
            ("_es", "la serie «"),
            ("_fr", "à la série «"),
            ("_it", "serie televisiva «"),
            ("_nl", "televisieserie “"),
        ):
            assert slot in song[f"fun_fact{language}"], (song["title"], language)
