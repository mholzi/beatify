"""#4284: optional minus points for a wrong Artist Challenge guess."""

from __future__ import annotations

import pytest

from custom_components.beatify.const import ARTIST_WRONG_PENALTY
from custom_components.beatify.game.challenges import ArtistChallenge
from custom_components.beatify.game.config import GameOptions
from custom_components.beatify.game.player import PlayerSession
from custom_components.beatify.game.scoring import ScoringService
from custom_components.beatify.game.serializers import GameStateSerializer
from custom_components.beatify.server.saved_start import start_body_from_setup
from custom_components.beatify.server.ws_handlers.guessing import handle_artist_guess
from tests.unit.test_sabotage_start_path_2497 import _handler_game, _join


def _player(score: int, *, wrong: str | None = "Madonna") -> PlayerSession:
    p = PlayerSession(name="Ben", ws=None)
    p.score = score
    p.artist_wrong_pick = wrong
    p.round_totals.append(0)
    return p


@pytest.mark.parametrize(("score", "paid"), [(10, 2), (2, 2), (1, 1), (0, 0)])
def test_penalty_deducts_and_never_goes_below_zero(score: int, paid: int) -> None:
    p = _player(score)
    ScoringService.apply_artist_penalty([p])
    assert p.artist_penalty == paid
    assert p.score == score - paid >= 0
    assert p.round_totals[-1] == -paid


def test_no_recorded_wrong_pick_costs_nothing() -> None:
    p = _player(10, wrong=None)
    ScoringService.apply_artist_penalty([p])
    assert (p.score, p.artist_penalty) == (10, 0)


def test_reset_round_clears_the_penalty() -> None:
    p = _player(10)
    ScoringService.apply_artist_penalty([p])
    p.reset_round()
    assert (p.artist_wrong_pick, p.artist_penalty) == (None, 0)


def test_default_is_off_in_options_and_saved_setup() -> None:
    assert ARTIST_WRONG_PENALTY == 2
    assert GameOptions().artist_penalty_enabled is False
    assert start_body_from_setup({}, {})["artist_penalty_enabled"] is False
    on = start_body_from_setup({"game_settings": {"artistPenalty": True}}, {})
    assert on["artist_penalty_enabled"] is True


async def _round(**options):
    """A real round with an artist challenge, driven through the WS handler."""
    handler, gs = _handler_game(**options)
    sockets = _join(gs, ["Alice", "Bob"])
    await gs.start_round()
    gs._challenge_manager.artist_challenge = (
        ArtistChallenge(correct_artist="Prince", options=["Prince", "Madonna"])
        if gs.artist_challenge_enabled
        else None
    )
    for name in sockets:
        gs.get_player(name).score = 10
    return handler, gs, sockets


async def _guess(handler, gs, ws, artist: str) -> dict:
    await handle_artist_guess(handler, ws, {"artist": artist}, gs)
    return ws.send_json.await_args_list[-1].args[0]


def _reveal_row(gs, name: str) -> dict:
    state = GameStateSerializer.serialize(gs)
    return next(p for p in state["players"] if p["name"] == name)


async def test_wrong_guess_costs_two_points_end_to_end() -> None:
    handler, gs, ws = await _round(artist_penalty_enabled=True)

    ack = await _guess(handler, gs, ws["Bob"], "Madonna")
    assert ack["penalty"] == 2
    await gs.end_round()

    assert gs.get_player("Bob").score == 8
    assert gs.get_player("Alice").score == 10
    row = _reveal_row(gs, "Bob")
    assert (row["artist_penalty"], row["artist_wrong_pick"]) == (2, "Madonna")
    assert GameStateSerializer.serialize(gs)["artist_penalty_enabled"] is True
    gs._cancel_auto_advance()


async def test_switch_off_behaves_as_before() -> None:
    handler, gs, ws = await _round()

    ack = await _guess(handler, gs, ws["Bob"], "Madonna")
    assert "penalty" not in ack
    await gs.end_round()

    assert gs.get_player("Bob").score == 10
    assert "artist_penalty" not in _reveal_row(gs, "Bob")
    assert GameStateSerializer.serialize(gs)["artist_penalty_enabled"] is False
    gs._cancel_auto_advance()


async def test_nobody_pays_once_the_challenge_is_won() -> None:
    handler, gs, ws = await _round(artist_penalty_enabled=True)

    await _guess(handler, gs, ws["Alice"], "Prince")
    ack = await _guess(handler, gs, ws["Bob"], "Madonna")

    assert "penalty" not in ack
    assert gs.get_player("Bob").artist_wrong_pick is None
    gs._cancel_auto_advance()


@pytest.mark.parametrize("race", [False, True])
async def test_title_artist_and_live_race_are_untouched(race: bool) -> None:
    _, gs, _ = await _round(
        artist_penalty_enabled=True,
        title_artist_mode=True,
        title_artist_race_mode=race,
    )
    assert GameStateSerializer.serialize(gs)["artist_penalty_enabled"] is False
    gs.submit_title_artist_guess("Bob", "nope", "nobody", gs.current_time())
    await gs.end_round()
    assert gs.get_player("Bob").score == 10
    gs._cancel_auto_advance()


async def test_closest_wins_voids_the_round_but_keeps_the_floor() -> None:
    handler, gs, ws = await _round(artist_penalty_enabled=True, closest_wins_mode=True)
    for name in ("Alice", "Bob"):
        gs.get_player(name).score = 0
    year = gs.current_song["year"]
    for name, guess in (("Alice", year), ("Bob", year + 1)):
        player = gs.get_player(name)
        player.submitted = True
        player.current_guess = guess
        player.submission_time = gs.current_time()
    await _guess(handler, gs, ws["Bob"], "Madonna")

    await gs.end_round()

    assert gs.get_player("Bob").score == 0
    gs._cancel_auto_advance()


def test_the_option_survives_a_rematch() -> None:
    _, gs = _handler_game(artist_penalty_enabled=True)
    gs.rematch_game()
    assert gs.artist_penalty_enabled is True
