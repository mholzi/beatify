"""#4177 — the END chart and the highlights must count bonuses."""

from __future__ import annotations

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
