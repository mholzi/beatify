"""#3889: an award held jointly names everyone who holds it."""

from __future__ import annotations

from unittest.mock import MagicMock

from custom_components.beatify.const import MAX_AWARD_HOLDERS_SHOWN
from custom_components.beatify.game.player import PlayerSession
from custom_components.beatify.game.scoring import ScoringService


def _p(name, **attrs):
    p = PlayerSession(name=name, ws=MagicMock())
    for k, v in attrs.items():
        setattr(p, k, v)
    return p


def _award(players, award_id, **kwargs):
    awards = ScoringService.calculate_superlatives(players, rounds_played=10, **kwargs)
    return next(a for a in awards if a["id"] == award_id)


def test_tied_streak_names_both():
    a = _award(
        [
            _p("QA-A", best_streak=10),
            _p("QA-B", best_streak=10),
            _p("C", best_streak=2),
        ],
        "lucky_streak",
    )
    assert a["player_name"] == "QA-A, QA-B"
    assert a["player_names"] == ["QA-A", "QA-B"]
    assert a["value"] == 10


def test_sole_holder_unchanged():
    a = _award([_p("A", best_streak=10), _p("B", best_streak=9)], "lucky_streak")
    assert a["player_name"] == "A"
    assert a["player_names"] == ["A"]


def test_title_artist_ties():
    players = [
        _p("QA-A", perfect_pairs=10, exact_titles=10, correct_artists=10),
        _p("QA-B", perfect_pairs=10, exact_titles=10, correct_artists=10),
    ]
    for award_id in ("perfect_pair", "name_dropper", "artist_whisperer"):
        a = _award(players, award_id, title_artist_mode_enabled=True)
        assert a["player_names"] == ["QA-A", "QA-B"], award_id


def test_clutch_player_tie():
    players = [
        _p("A", round_scores=[0] * 7 + [15, 15, 15]),
        _p("B", round_scores=[1] * 7 + [15, 15, 15]),
    ]
    a = _award(players, "clutch_player")
    assert a["player_names"] == ["A", "B"]
    assert a["value"] == 45


def test_speed_demon_tie_uses_lowest():
    players = [
        _p("A", submission_times=[2.0] * 5),
        _p("B", submission_times=[2.0] * 5),
        _p("C", submission_times=[5.0] * 5),
    ]
    a = _award(players, "speed_demon")
    assert a["player_names"] == ["A", "B"]


def test_cap_collapses_extra_names():
    names = [f"P{i}" for i in range(5)]
    a = _award([_p(n, best_streak=7) for n in names], "lucky_streak")
    assert MAX_AWARD_HOLDERS_SHOWN == 3
    assert a["player_name"] == "P0, P1, P2 +2"
    assert a["player_names"] == names


def test_ghost_tie_needs_same_average_and_sum():
    a = _award(
        [
            _p("A", ghost_score=10, ghost_rounds=2),
            _p("B", ghost_score=10, ghost_rounds=2),
        ],
        "best_ghost",
        sudden_death_mode_enabled=True,
    )
    assert a["player_names"] == ["A", "B"]
    # same average, bigger sum still wins alone (#2559)
    b = _award(
        [
            _p("A", ghost_score=10, ghost_rounds=2),
            _p("B", ghost_score=20, ghost_rounds=4),
        ],
        "best_ghost",
        sudden_death_mode_enabled=True,
    )
    assert b["player_names"] == ["B"]
