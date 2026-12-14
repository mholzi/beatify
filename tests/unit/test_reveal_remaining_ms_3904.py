"""#3904: the reveal auto-advance countdown must not depend on the device clock.

The serializer sends the relative time left (``reveal_remaining_ms``) next to
the absolute ``reveal_started_at``, like ``seconds_remaining`` does for the
round timer (#1662).
"""

from __future__ import annotations

from unittest.mock import MagicMock

from custom_components.beatify.game.serializers import GameStateSerializer
from custom_components.beatify.game.state import GamePhase
from tests.conftest import make_game_state
from tests.unit.test_state import _create_fresh_game


def _reveal_state(advance: int, started_ms: int | None):
    state = make_game_state()
    _create_fresh_game(state, reveal_auto_advance=advance)
    state.phase = GamePhase.REVEAL
    state.reveal_started_at = started_ms
    state.add_player("Alice", MagicMock())
    state.get_player("Alice").submitted = True
    return state


def test_remaining_ms_is_relative_to_the_server_clock():
    state = _reveal_state(10, None)
    state.reveal_started_at = int(state._now() * 1000) - 3_000
    payload = GameStateSerializer.serialize(state)
    assert 6_000 <= payload["reveal_remaining_ms"] <= 7_000


def test_remaining_ms_clamps_at_zero_once_the_countdown_ran_out():
    state = _reveal_state(10, None)
    state.reveal_started_at = int(state._now() * 1000) - 60_000
    payload = GameStateSerializer.serialize(state)
    assert payload["reveal_remaining_ms"] == 0


def test_remaining_ms_absent_when_auto_advance_is_off_or_unstamped():
    off = _reveal_state(0, None)
    off.reveal_started_at = int(off._now() * 1000)
    assert "reveal_remaining_ms" not in GameStateSerializer.serialize(off)
    unstamped = _reveal_state(10, None)
    assert "reveal_remaining_ms" not in GameStateSerializer.serialize(unstamped)
