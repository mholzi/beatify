"""Title & Artist tiles (#4325) and Title only (#4293)."""

from __future__ import annotations

from typing import Any

from custom_components.beatify.const import TITLE_POINTS, ARTIST_POINTS
from custom_components.beatify.game.challenges import (
    ChallengeManager,
    build_artist_choices,
    build_title_choices,
    primary_artist,
)
from custom_components.beatify.game.playlist import single_artist
from custom_components.beatify.server.saved_start import start_body_from_setup


def _song(title: str, artist: str, year: int = 1990, **extra: Any) -> dict[str, Any]:
    return {"title": title, "artist": artist, "year": year, **extra}


SONG = _song("Africa - Remastered 2011", "Toto", 1982, alt_artists=["Foreigner"])
POOL = [
    SONG,
    _song("Rosanna (Live)", "Toto", 1982),
    _song("Africa (Radio Edit)", "Weezer", 1983),
    _song("Down Under", "Men at Work", 1981),
    _song("Eye of the Tiger", "Survivor", 1982),
    _song("Thriller", "Michael Jackson", 1983),
    _song("Old One", "Elvis Presley", 1956),
]


def _manager(**kwargs: Any) -> ChallengeManager:
    manager = ChallengeManager()
    manager.configure(title_artist_mode=True, **kwargs)
    manager.song_pool = POOL
    manager.init_round(SONG)
    return manager


def test_title_options_are_cleaned_distinct_and_prefer_the_years_nearby():
    for _ in range(30):
        options, correct = build_title_choices(SONG, POOL)
        assert correct == "Africa"
        assert len(options) == len(set(options)) == 4
        assert options.count("Africa") == 1
        assert "Old One" not in options  # 26 years off, enough nearby
        assert not any("(" in o or " - " in o for o in options)


def test_title_options_fill_from_outside_the_year_window():
    options, _ = build_title_choices(SONG, [SONG, POOL[-1]])
    assert sorted(options) == ["Africa", "Old One"]


def test_title_options_stay_within_the_playlist_and_need_a_wrong_answer():
    other = _song("Elsewhere", "X", 1982, _playlist_source="b.json")
    assert build_title_choices(SONG, [SONG, other])[0] is None


def test_artist_options_use_alt_artists_first_then_the_playlist():
    for _ in range(30):
        options = build_artist_choices(SONG, POOL)
        assert len(options) == 4
        assert "Foreigner" in options
        assert options.count("Toto") == 1


def test_artist_options_never_repeat_the_right_artist():
    song = _song("A", "Toto", alt_artists=["toto", "Toto feat. Someone"])
    assert build_artist_choices(song, [song]) is None


def test_primary_artist_ignores_guests():
    for name in ("Toto feat. X", "Toto ft. X", "Toto & X", "Toto with X"):
        assert primary_artist(name) == "Toto"


def test_single_artist_detection():
    assert single_artist([_song("a", "ABBA"), _song("b", "Abba feat. X")]) == "ABBA"
    assert single_artist([_song("a", "ABBA"), _song("b", "Toto")]) is None
    assert single_artist([]) is None


def test_race_wins_over_choose():
    manager = _manager(title_artist_race_mode=True, title_artist_choice_mode=True)
    assert manager.title_artist_challenge.title_options is None


def test_too_few_songs_falls_back_to_typing():
    manager = ChallengeManager()
    manager.configure(title_artist_mode=True, title_artist_choice_mode=True)
    song = _song("Only", "One")
    manager.song_pool = [song]
    manager.init_round(song)
    challenge = manager.title_artist_challenge
    assert challenge.title_options is None and challenge.artist_options is None
    assert manager.submit_title_artist_guess("p", "Onyl", "One", 1.0)


def test_tile_picks_score_like_typing_and_never_go_to_the_vote():
    manager = _manager(title_artist_choice_mode=True)
    manager.submit_title_artist_guess("right", "Africa", "Toto", 1.0)
    assert manager.title_artist_points("right") == (TITLE_POINTS, ARTIST_POINTS)
    # Shares a word with the truth: a typed guess would be a near miss.
    manager.submit_title_artist_guess("wrong", "Africa Dreams", "Foreigner", 2.0)
    assert manager.title_artist_points("wrong") == (0, 0)
    assert not manager.has_near_misses()
    playing = manager.get_title_artist_challenge_dict(include_answer=False)
    assert "Africa" in playing["title_options"]
    assert "correct_title_option" not in playing
    reveal = manager.get_title_artist_challenge_dict(include_answer=True)
    assert reveal["correct_title_option"] == "Africa"


def test_title_only_drops_the_artist_and_keeps_title_points():
    manager = _manager(title_only_mode=True, title_artist_choice_mode=True)
    assert manager.title_artist_challenge.artist_options is None
    manager.submit_title_artist_guess("p", "Africa", "Toto", 1.0)
    assert manager.title_artist_points("p") == (TITLE_POINTS, 0)
    assert manager.title_artist_round_result("p") == "exact"


def test_title_only_race_ends_on_the_first_title():
    manager = _manager(title_only_mode=True, title_artist_race_mode=True)
    result = manager.submit_race_guess("p", "Africa", "Toto", 1.0)
    assert result["won_title"] and not result["won_artist"]
    assert manager.race_complete()


def test_saved_setup_keeps_race_and_choose_apart():
    body = start_body_from_setup(
        {
            "game_settings": {
                "titleArtistMode": True,
                "titleArtistRaceMode": True,
                "titleArtistChoiceMode": True,
                "titleOnlyMode": True,
            }
        },
        {},
    )
    assert body["title_only_mode"] is True
    assert body["title_artist_choice_mode"] is False
