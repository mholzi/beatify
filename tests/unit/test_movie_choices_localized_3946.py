"""Localized movie-quiz choices (#3946)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from custom_components.beatify.game.challenges import (
    ChallengeManager,
    build_movie_options,
    localize_movie,
)

PLAYLISTS = Path(__file__).parents[2] / "custom_components" / "beatify" / "playlists"
SCHEMA = Path(__file__).parents[2] / "scripts" / "playlist_schema.json"

SONG = {
    "movie": "Moana",
    "movie_choices": ["Frozen", "Moana", "Tangled"],
    "movie_choices_de": ["Die Eiskönigin", "Vaiana", "Rapunzel – Neu verföhnt"],
}


def _manager(language: str) -> ChallengeManager:
    mgr = ChallengeManager()
    mgr.configure(movie_quiz_enabled=True)
    mgr.language = language
    return mgr


def test_german_game_gets_german_titles_and_localized_correct_answer() -> None:
    mgr = _manager("de")
    mgr.init_round(SONG)
    mc = mgr.movie_challenge
    assert mc is not None
    assert mc.correct_movie == "Vaiana"
    assert sorted(mc.options) == sorted(SONG["movie_choices_de"])
    assert mgr.submit_movie_guess("a", "Vaiana", 1.0, 0.0)["correct"] is True
    assert mgr.submit_movie_guess("b", "Moana", 1.0, 0.0)["correct"] is False


@pytest.mark.parametrize("language", ["en", "fr", "es", "it", "nl", None])
def test_other_languages_fall_back_to_original_choices(language) -> None:
    mgr = _manager(language or "en")
    mgr.init_round(SONG)
    mc = mgr.movie_challenge
    assert mc is not None
    assert mc.correct_movie == "Moana"
    assert sorted(mc.options) == ["Frozen", "Moana", "Tangled"]


def test_specific_language_list_is_used_for_that_language_only() -> None:
    song = {**SONG, "movie_choices_fr": ["La Reine des neiges", "Vaiana", "Raiponce"]}
    assert localize_movie(song, "fr")[0] == "Vaiana"
    assert localize_movie(song, "de")[0] == "Vaiana"
    assert localize_movie(song, "it") == ("Moana", song["movie_choices"])


@pytest.mark.parametrize(
    "bad",
    [
        ["Die Eiskönigin", "Vaiana"],  # length mismatch
        ["Die Eiskönigin", "", "Rapunzel"],  # empty entry
        ["Die Eiskönigin", 3, "Rapunzel"],  # non-string
        "Vaiana",  # not a list
    ],
)
def test_malformed_localized_list_falls_back(bad) -> None:
    song = {**SONG, "movie_choices_de": bad}
    assert localize_movie(song, "de") == ("Moana", song["movie_choices"])
    assert sorted(build_movie_options(song, "de")) == ["Frozen", "Moana", "Tangled"]


def test_correct_movie_not_in_choices_falls_back() -> None:
    song = {**SONG, "movie": "Brave"}
    assert localize_movie(song, "de") == ("Brave", song["movie_choices"])


def test_decoy_trimming_keeps_same_decoys_as_original() -> None:
    song = {
        "movie": "B",
        "movie_choices": ["A", "B", "C", "D"],
        "movie_choices_de": ["a", "b", "c", "d"],
    }
    assert sorted(build_movie_options(song, "de")) == ["a", "b", "c"]
    assert sorted(build_movie_options(song, None)) == ["A", "B", "C"]


def test_default_language_arg_keeps_old_behaviour() -> None:
    assert sorted(build_movie_options(SONG)) == ["Frozen", "Moana", "Tangled"]


def test_schema_declares_optional_per_language_lists() -> None:
    song = json.loads(SCHEMA.read_text(encoding="utf-8"))["$defs"]["song"]
    for lang in ("de", "es", "fr", "it", "nl"):
        key = f"movie_choices_{lang}"
        assert key not in song["required"]
        assert song["properties"][key]["type"] == "array"


def test_shipped_playlists_keep_localized_lists_positional() -> None:
    checked = 0
    for path in PLAYLISTS.rglob("*.json"):
        for song in json.loads(path.read_text(encoding="utf-8")).get("songs", []):
            for lang in ("de", "es", "fr", "it", "nl"):
                loc = song.get(f"movie_choices_{lang}")
                if loc is None:
                    continue
                checked += 1
                assert len(loc) == len(song["movie_choices"]), (path, song["title"])
                assert song["movie"] in song["movie_choices"], (path, song["title"])
                assert len(set(loc)) == len(loc), (path, song["title"])
                assert all(isinstance(t, str) and t.strip() for t in loc)
    assert checked > 0


@pytest.mark.asyncio
async def test_game_state_hands_its_language_to_the_round_challenges() -> None:
    """The real round-start path must use the game language (#3946)."""
    from custom_components.beatify.game.state import GameState

    for language, expected in (("de", "Vaiana"), ("en", "Moana")):
        gs = GameState()
        gs.language = language
        gs.movie_quiz_enabled = True
        gs._initialize_round(  # noqa: SLF001
            dict(SONG), {"album_art": None}, "spotify:track:x", False
        )
        try:
            assert gs.movie_challenge is not None
            assert gs.movie_challenge.correct_movie == expected
        finally:
            gs._round_manager.cancel_timer()  # noqa: SLF001


def test_every_listed_language_has_data_for_every_german_movie_entry() -> None:
    """Every language in MOVIE_CHOICES_LANGUAGES covers every entry with German data (#4005)."""
    from custom_components.beatify.game.challenges import MOVIE_CHOICES_LANGUAGES

    checked = 0
    for path in PLAYLISTS.rglob("*.json"):
        for song in json.loads(path.read_text(encoding="utf-8")).get("songs", []):
            if "movie_choices_de" not in song:
                continue
            checked += 1
            for lang in MOVIE_CHOICES_LANGUAGES:
                loc = song.get(f"movie_choices_{lang}")
                assert isinstance(loc, list), (path.name, song["title"], lang)
                assert len(loc) == len(song["movie_choices"]), (
                    path.name,
                    song["title"],
                    lang,
                )
                assert song["movie"] in song["movie_choices"]
    assert checked > 0
