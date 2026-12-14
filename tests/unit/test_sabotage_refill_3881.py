"""A new sabotage token every 7 songs, behind an admin option (#3881).

Off by default, so a game keeps its single token. With sabotage and the refill
option both on, every player who is not holding a token gets a fresh one after
each 7th song: max 1 held, no stacking, no expiry.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from custom_components.beatify.const import SABOTAGE_REFILL_EVERY_SONGS
from custom_components.beatify.game.serializers import GameStateSerializer
from custom_components.beatify.game.state import GamePhase
from tests.conftest import make_game_state, make_songs


def _game(*, sabotage=True, refill=True, players=("Alice", "Bob", "Cara")):
    gs = make_game_state()
    gs.create_game(
        playlists=["t.json"],
        songs=make_songs(30),
        media_player="media_player.x",
        base_url="http://h",
        sabotage_enabled=sabotage,
        sabotage_refill_enabled=refill,
    )
    for name in players:
        ws = MagicMock()
        ws.closed = False
        gs.add_player(name, ws)
        gs.get_player(name).connected = True
    return gs


def _hand_out(gs):
    for p in gs.players.values():
        p.unlock_sabotage()


class TestOption:
    def test_default_is_off(self):
        gs = make_game_state()
        assert gs.sabotage_refill_enabled is False

    def test_create_game_carries_it_and_the_payload_exposes_it(self):
        gs = _game()
        assert gs.sabotage_refill_enabled is True
        assert GameStateSerializer.serialize(gs)["sabotage_refill_enabled"] is True

    def test_payload_exposes_it_off(self):
        gs = _game(refill=False)
        assert GameStateSerializer.serialize(gs)["sabotage_refill_enabled"] is False

    def test_rematch_keeps_it(self):
        gs = _game()
        gs.phase = GamePhase.END
        gs.rematch_game()
        assert gs.sabotage_refill_enabled is True


class TestRefill:
    def test_spent_token_comes_back_after_the_7th_song(self):
        gs = _game()
        _hand_out(gs)
        alice = gs.get_player("Alice")
        alice.consume_sabotage("Bob")
        assert alice.sabotage_available is False

        gs.round = SABOTAGE_REFILL_EVERY_SONGS
        granted = gs._maybe_refill_sabotage()

        assert granted == ["Alice"]
        assert alice.sabotage_available is True

    @pytest.mark.parametrize("rnd", [1, 3, 6, 8, 13])
    def test_nothing_between_the_multiples_of_7(self, rnd):
        gs = _game()
        _hand_out(gs)
        gs.get_player("Alice").consume_sabotage("Bob")

        gs.round = rnd

        assert gs._maybe_refill_sabotage() == []
        assert gs.get_player("Alice").sabotage_available is False

    def test_again_after_the_14th_song(self):
        gs = _game()
        _hand_out(gs)
        alice = gs.get_player("Alice")
        alice.consume_sabotage("Bob")
        gs.round = 7
        gs._maybe_refill_sabotage()
        alice.consume_sabotage("Cara")

        gs.round = 14

        assert gs._maybe_refill_sabotage() == ["Alice"]
        assert alice.sabotage_available is True

    def test_no_stacking_an_unused_token_is_kept_not_doubled(self):
        gs = _game()
        _hand_out(gs)
        gs.round = 7

        assert gs._maybe_refill_sabotage() == []
        assert gs.get_player("Alice").sabotage_available is True

    def test_unused_token_does_not_expire(self):
        gs = _game()
        _hand_out(gs)
        gs.round = 7
        gs._maybe_refill_sabotage()
        gs.round = 12
        assert gs.get_player("Alice").sabotage_available is True

    def test_eliminated_player_gets_none(self):
        gs = _game()
        _hand_out(gs)
        bob = gs.get_player("Bob")
        bob.consume_sabotage("Alice")
        bob.eliminated = True
        gs.round = 7

        assert gs._maybe_refill_sabotage() == []
        assert bob.sabotage_available is False

    def test_solo_game_gets_none(self):
        gs = _game(players=("Alice",))
        gs.get_player("Alice").sabotage_used = True
        gs.round = 7
        assert gs._maybe_refill_sabotage() == []
        assert gs.get_player("Alice").sabotage_available is False


class TestOffKeepsOneTokenPerGame:
    def test_refill_off(self):
        gs = _game(refill=False)
        _hand_out(gs)
        gs.get_player("Alice").consume_sabotage("Bob")
        gs.round = 7

        assert gs._maybe_refill_sabotage() == []
        assert gs.get_player("Alice").sabotage_available is False

    def test_sabotage_off_ignores_the_refill_flag(self):
        gs = _game(sabotage=False, refill=True)
        gs.round = 7
        assert gs._maybe_refill_sabotage() == []
        assert all(not p.sabotage_available for p in gs.players.values())

    def test_a_new_game_starts_without_leftover_tokens(self):
        gs = _game()
        _hand_out(gs)
        gs.round = 7
        gs.get_player("Alice").consume_sabotage("Bob")
        gs.get_player("Alice").reset_for_new_game()
        assert gs.get_player("Alice").sabotage_available is False


class TestRefilledTokenIsUsable:
    async def test_second_sabotage_works_after_the_refill(self):
        gs = _game()
        _hand_out(gs)
        gs.phase = GamePhase.PLAYING
        assert gs.use_sabotage("Alice", "Bob")["success"] is True
        gs.get_player("Bob").reset_round()
        gs.round = 7
        gs._maybe_refill_sabotage()
        gs.phase = GamePhase.PLAYING

        result = gs.use_sabotage("Alice", "Cara")

        assert result["success"] is True
        assert result["target"] == "Cara"


class TestWiredIntoRoundEnd:
    async def test_ending_the_7th_round_refills(self):
        from tests.unit.test_sabotage_start_path_2497 import _handler_game, _join

        _, gs = _handler_game(sabotage_enabled=True, sabotage_refill_enabled=True)
        _join(gs, ["Alice", "Bob"])
        await gs.start_round()
        assert gs.phase == GamePhase.PLAYING
        alice = gs.get_player("Alice")
        alice.consume_sabotage("Bob")
        gs.round = SABOTAGE_REFILL_EVERY_SONGS

        await gs.end_round()

        assert gs.phase == GamePhase.REVEAL
        assert alice.sabotage_available is True
        gs._cancel_auto_advance()

    async def test_ending_the_6th_round_does_not(self):
        from tests.unit.test_sabotage_start_path_2497 import _handler_game, _join

        _, gs = _handler_game(sabotage_enabled=True, sabotage_refill_enabled=True)
        _join(gs, ["Alice", "Bob"])
        await gs.start_round()
        alice = gs.get_player("Alice")
        alice.consume_sabotage("Bob")
        gs.round = SABOTAGE_REFILL_EVERY_SONGS - 1

        await gs.end_round()

        assert alice.sabotage_available is False
        gs._cancel_auto_advance()
