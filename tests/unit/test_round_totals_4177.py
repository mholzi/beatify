"""#4177 — the END chart and the highlights must count bonuses."""

from __future__ import annotations

import pytest

from tests.unit.test_finale_1725 import _make_game


def _submit(gs, name: str, guess: int) -> None:
    p = gs.get_player(name)
    p.reset_round()
    p.current_guess = guess
    p.submitted = True


def _play_round(gs, guesses: dict[str, int]) -> None:
    for name, guess in guesses.items():
        _submit(gs, name, guess)
    gs.round_start_time = None
    gs._score_round(1980)


def _board(gs) -> dict[str, dict]:
    return {e["name"]: e for e in gs.get_final_leaderboard()}


def test_round_totals_add_up_to_the_score_with_streak_bonus():
    gs = _make_game(["Alice", "Bob"])
    for _ in range(3):
        _play_round(gs, {"Alice": 1980, "Bob": 1981})

    alice = gs.get_player("Alice")
    assert alice.streak_bonus > 0
    for name, entry in _board(gs).items():
        assert sum(entry["round_totals"]) == entry["score"], name


def test_round_totals_follow_closest_wins_and_finale_double():
    gs = _make_game(["Alice", "Bob"])
    gs.closest_wins_mode = True
    gs.finale_double_enabled = True
    for last in (False, False, True):
        gs.last_round = last
        _play_round(gs, {"Alice": 1980, "Bob": 1981})

    for name, entry in _board(gs).items():
        assert sum(entry["round_totals"]) == entry["score"], name


def test_photo_finish_and_bet_win_use_the_round_total():
    gs = _make_game(["Alice", "Bob"])
    alice, bob = gs.get_player("Alice"), gs.get_player("Bob")
    for p in (alice, bob):
        p.reset_round()
    # Same total on the phones, different bare round_score.
    alice.round_score, alice.streak_bonus = 10, 20
    bob.round_score = 30
    alice.bet_outcome = "won"
    alice.submitted = True
    alice.current_guess = 1980
    alice.years_off = 0

    gs._record_round_highlights(1980)

    by_type = {h["type"]: h for h in gs.highlights_tracker.to_dict()}
    assert by_type["photo_finish"]["description_params"]["players"] == "Alice, Bob"
    assert by_type["bet_win"]["description_params"]["points"] == "30"


def test_point_awards_count_bonuses():
    """#4205 — "pts in final 3" is what the player gained, streak bonus included."""
    gs = _make_game(["Alice", "Bob"])
    # Alice misses the first half, then scores six in a row (streak bonuses).
    for n in range(12):
        _play_round(gs, {"Alice": 1900 if n < 6 else 1980, "Bob": 1981})
        if n == 8:
            before = gs.get_player("Alice").score
    alice = gs.get_player("Alice")
    gained = alice.score - before
    assert gained > sum(alice.round_scores[-3:])

    gs.round = 12
    awards = {a["id"]: a for a in gs.calculate_superlatives()}

    assert awards["clutch_player"]["player_name"] == "Alice"
    assert awards["clutch_player"]["value"] == gained
    first, second = alice.round_totals[:6], alice.round_totals[6:]
    assert awards["comeback_king"]["value"] == round((sum(second) - sum(first)) / 6, 1)


def test_lightning_fast_skips_a_fast_miss():
    """#4226 — a quick guess worth 0 points is not "lightning fast"."""
    gs = _make_game(["Alice", "Bob"])
    gs.round_start_time = 0.0
    for name, taken, points in (("Alice", 1.0, 0), ("Bob", 3.0, 7)):
        p = gs.get_player(name)
        p.reset_round()
        p.submitted, p.current_guess, p.years_off = True, 1980, 5
        p.submission_time, p.round_score = taken, points

    gs._record_round_highlights(1975)

    speed = [h for h in gs.highlights_tracker.to_dict() if h["type"] == "speed_record"]
    assert [h["player"] for h in speed] == ["Bob"]


@pytest.mark.parametrize("closest_wins", [False, True])
def test_speed_demon_counts_only_scoring_guesses(closest_wins):
    """#4238 — instant misses (or Closest-Wins voided guesses) are not speed."""
    gs = _make_game(["Alice", "Bob"])
    gs.closest_wins_mode = closest_wins
    # Alice is instant but worth 0 points; under Closest Wins she is merely
    # second closest.
    alice_guess = 1981 if closest_wins else 1900
    for _ in range(3):
        _submit(gs, "Alice", alice_guess)
        _submit(gs, "Bob", 1980)
        gs.round_start_time = 100.0
        gs.get_player("Alice").submission_time = 101.0
        gs.get_player("Bob").submission_time = 105.0
        gs._score_round(1980)

    assert gs.get_player("Alice").submission_times == []
    awards = gs.calculate_superlatives()
    speed = [a for a in awards if a["id"] == "speed_demon"]
    assert [a["player_names"] for a in speed] == [["Bob"]]


def test_no_speed_demon_without_a_scoring_guess():
    gs = _make_game(["Alice", "Bob"])
    for _ in range(3):
        _submit(gs, "Alice", 1900)
        _submit(gs, "Bob", 1900)
        gs.round_start_time = 100.0
        for name in ("Alice", "Bob"):
            gs.get_player(name).submission_time = 101.0
        gs._score_round(1980)

    assert "speed_demon" not in [a["id"] for a in gs.calculate_superlatives()]
