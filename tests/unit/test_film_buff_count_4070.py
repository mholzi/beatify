"""#4070: the Film Buff value is a number of films, not bonus points."""

from __future__ import annotations

from custom_components.beatify.game.challenges import MovieChallenge
from custom_components.beatify.game.player import PlayerSession
from custom_components.beatify.game.scoring import (
    ScoringService,
    _score_movie_challenge,
)


def _round(*names: str) -> MovieChallenge:
    """A movie round where `names` guessed right, fastest first."""
    return MovieChallenge(
        correct_movie="Jaws",
        options=["Jaws", "Rocky", "Alien"],
        correct_guesses=[{"name": n, "time": float(i)} for i, n in enumerate(names)],
    )


def _film_buff(players: list[PlayerSession]) -> dict:
    awards = ScoringService.calculate_superlatives(
        players, rounds_played=10, movie_quiz_enabled=True
    )
    return next(a for a in awards if a["id"] == "film_buff")


def test_value_counts_films_not_points():
    alice = PlayerSession(name="Alice", ws=None)
    for _ in range(3):
        _score_movie_challenge(alice, _round("Alice"), add_to_score=True)

    award = _film_buff([alice])

    assert award["value"] == 3
    assert award["value_label"] == "movie_bonus"
    assert alice.score > 3  # the points themselves are unchanged


def test_slower_correct_guess_counts_but_earns_no_points():
    bob = PlayerSession(name="Bob", ws=None)
    _score_movie_challenge(bob, _round("Alice", "Bob"), add_to_score=True)

    assert bob.movie_correct_count == 1
    assert bob.movie_bonus == 0
    assert bob.score == 0
