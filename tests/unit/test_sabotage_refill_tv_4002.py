"""#4002: the TV announces the sabotage refill every 7 songs.

#3881 hands a fresh sabotage token to every player without one after each 7th
song, but only the phones showed it: the grant left no trace in the payload,
and a TV comparing frames loses the comparison on every reload. Design variant
B is a pill in the TV header for the whole reveal, which needs the event itself
in the REVEAL frame: ``sabotage_refilled_this_round``, the same lifecycle as
``comeback_granted_this_round`` (#2721).
"""

from __future__ import annotations

from custom_components.beatify.const import SABOTAGE_REFILL_EVERY_SONGS
from custom_components.beatify.game.serializers import GameStateSerializer
from custom_components.beatify.game.state import GamePhase
from custom_components.beatify.server.serializers import (
    build_state_message,
    redact_state_for_player,
)
from tests.unit.test_sabotage_refill_3881 import _game, _hand_out
from tests.unit.test_sabotage_start_path_2497 import _handler_game, _join

KEY = "sabotage_refilled_this_round"


def _spend(gs, *names):
    for name in names:
        gs.get_player(name).consume_sabotage("Cara")


class TestRecorded:
    def test_refill_round_records_who_got_one(self):
        gs = _game()
        _hand_out(gs)
        _spend(gs, "Alice", "Bob")
        gs.round = SABOTAGE_REFILL_EVERY_SONGS
        assert gs._maybe_refill_sabotage() == ["Alice", "Bob"]
        assert gs.sabotage_refilled_this_round == ["Alice", "Bob"]

    def test_cleared_on_the_next_round(self):
        gs = _game()
        _hand_out(gs)
        _spend(gs, "Alice")
        gs.round = SABOTAGE_REFILL_EVERY_SONGS
        gs._maybe_refill_sabotage()
        gs.round += 1
        gs._maybe_refill_sabotage()
        assert gs.sabotage_refilled_this_round == []

    def test_nobody_out_of_tokens_means_no_event(self):
        gs = _game()
        _hand_out(gs)
        gs.round = SABOTAGE_REFILL_EVERY_SONGS
        gs._maybe_refill_sabotage()
        assert gs.sabotage_refilled_this_round == []

    def test_option_off_means_no_event(self):
        gs = _game(refill=False)
        _hand_out(gs)
        _spend(gs, "Alice")
        gs.round = SABOTAGE_REFILL_EVERY_SONGS
        gs._maybe_refill_sabotage()
        assert gs.sabotage_refilled_this_round == []


class TestPayload:
    def _reveal(self, gs):
        gs.phase = GamePhase.REVEAL
        return build_state_message(gs)

    def test_reveal_of_the_refill_round_carries_the_names_for_everyone(self):
        gs = _game()
        _hand_out(gs)
        _spend(gs, "Alice", "Bob")
        gs.round = SABOTAGE_REFILL_EVERY_SONGS
        gs._maybe_refill_sabotage()
        host = self._reveal(gs)
        assert host[KEY] == ["Alice", "Bob"]
        assert redact_state_for_player(host)[KEY] == ["Alice", "Bob"]

    def test_other_reveals_and_other_phases_carry_nothing(self):
        gs = _game()
        _hand_out(gs)
        _spend(gs, "Alice")
        gs.round = SABOTAGE_REFILL_EVERY_SONGS - 1
        gs._maybe_refill_sabotage()
        assert KEY not in self._reveal(gs)

        gs.round = SABOTAGE_REFILL_EVERY_SONGS
        gs._maybe_refill_sabotage()
        gs.phase = GamePhase.PLAYING
        assert KEY not in GameStateSerializer.serialize(gs)

    async def test_round_end_puts_it_into_the_reveal_frame(self):
        _, gs = _handler_game(sabotage_enabled=True, sabotage_refill_enabled=True)
        _join(gs, ["Alice", "Bob"])
        await gs.start_round()
        gs.get_player("Alice").consume_sabotage("Bob")
        gs.round = SABOTAGE_REFILL_EVERY_SONGS
        await gs.end_round()
        assert gs.phase == GamePhase.REVEAL
        assert build_state_message(gs)[KEY] == ["Alice"]
        gs._cancel_auto_advance()

    async def test_halftime_in_the_same_round_keeps_both_events(self):
        """A 14-round game has its halfway on round 7, the first refill round.
        Both events land in the same reveal frame and neither clears the other:
        the TV shows the halftime takeover and the header pill together."""
        _, gs = _handler_game(
            sabotage_enabled=True,
            sabotage_refill_enabled=True,
            comeback_token_enabled=True,
        )
        _join(gs, ["Alice", "Bob", "Cara"])
        await gs.start_round()
        gs.total_rounds = 2 * SABOTAGE_REFILL_EVERY_SONGS
        assert gs._halfway_round(gs.total_rounds) == SABOTAGE_REFILL_EVERY_SONGS
        gs.get_player("Alice").consume_sabotage("Bob")
        gs.get_player("Alice").score = 100
        gs.get_player("Bob").score = 50
        gs.round = SABOTAGE_REFILL_EVERY_SONGS
        await gs.end_round()
        frame = build_state_message(gs)
        assert frame[KEY] == ["Alice"]
        assert frame["comeback_granted_this_round"] == ["Cara"]
        gs._cancel_auto_advance()
