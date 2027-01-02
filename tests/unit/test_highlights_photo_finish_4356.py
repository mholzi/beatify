"""#4356: "Photo finish" is about the running total, not one round's points."""

from __future__ import annotations

import pytest

from tests.unit.test_finale_1725 import _make_game


def _photo_finishes(totals, *, round_num=9, round_points=10, last_round=False):
    gs = _make_game(list(totals), songs=10)
    gs.round = round_num
    gs.last_round = last_round
    for name, total in totals.items():
        player = gs.get_player(name)
        player.reset_round()
        player.score, player.round_score = total, round_points
    gs._record_round_highlights(1980)
    return [h for h in gs.highlights_tracker.to_dict() if h["type"] == "photo_finish"]


def test_same_round_points_with_totals_far_apart_is_no_photo_finish():
    assert _photo_finishes({"Alice": 90, "Bob": 35}) == []


def test_level_leaders_late_in_the_game_are_a_photo_finish():
    found = _photo_finishes({"Alice": 60, "Bob": 60, "Cleo": 20})

    assert found[0]["description_params"] == {"round": "9", "players": "Alice, Bob"}


def test_tie_behind_the_leader_is_no_photo_finish():
    assert _photo_finishes({"Alice": 90, "Bob": 35, "Cleo": 35}) == []


@pytest.mark.parametrize(("round_num", "expected"), [(1, 0), (6, 0), (7, 1)])
def test_only_the_last_third_counts(round_num, expected):
    found = _photo_finishes({"Alice": 40, "Bob": 40}, round_num=round_num)

    assert len(found) == expected


def test_announced_last_round_counts_even_with_a_large_song_pool():
    assert _photo_finishes({"Alice": 40, "Bob": 40}, round_num=3, last_round=True)


def test_eliminated_player_is_not_a_contender():
    gs = _make_game(["Alice", "Bob"])
    gs.last_round = True
    for name in ("Alice", "Bob"):
        gs.get_player(name).score = 50
    gs.get_player("Bob").eliminated = True

    gs._record_round_highlights(1980)

    assert gs.highlights_tracker.to_dict() == []
