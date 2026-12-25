"""#4067 — a host dropping off in the lobby must not pause the game.

The disconnect grace timer paused any phase, the lobby included. The admin page
then showed the in-game "Round 1 of 10 - Game Paused" screen, and neither
Resume nor a reload brought the lobby back.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.beatify.const import ADMIN_DISCONNECT_PAUSE_REASON
from custom_components.beatify.game.state import GamePhase
from custom_components.beatify.server import websocket as websocket_mod
from tests.unit.test_websocket import _make_handler_and_game, _make_ws


@pytest.fixture(autouse=True)
def _no_grace_wait(monkeypatch):
    monkeypatch.setattr(websocket_mod, "LOBBY_DISCONNECT_GRACE_PERIOD", 0)


def _lobby_with_host():
    handler, game_state, host_ws = _make_handler_and_game()
    game_state.add_player("Host", host_ws)
    game_state.set_admin("Host")
    game_state.add_player("Guest", _make_ws())
    handler.broadcast_state = AsyncMock()
    handler.debounced_broadcast_state = AsyncMock()
    return handler, game_state, host_ws


async def test_host_disconnect_in_lobby_does_not_pause():
    handler, game_state, host_ws = _lobby_with_host()

    await handler._handle_disconnect(host_ws)
    await handler._admin_disconnect_task

    assert game_state.get_player("Host").connected is False
    assert game_state.phase == GamePhase.LOBBY
    assert game_state.pause_reason is None

    # The host comes back to the lobby they left.
    session_id = game_state.get_player("Host").session_id
    await handler._handle_message(
        _make_ws(), {"type": "reconnect", "session_id": session_id}
    )

    assert game_state.get_player("Host").connected is True
    assert game_state.phase == GamePhase.LOBBY


async def test_game_started_within_the_grace_period_is_still_paused():
    """The phase is read when the timer fires, not when it is armed."""
    handler, game_state, host_ws = _lobby_with_host()
    speaker = MagicMock()
    speaker.stop = AsyncMock()
    game_state._media_player_service = speaker

    await handler._handle_disconnect(host_ws)
    game_state.phase = GamePhase.PLAYING
    await handler._admin_disconnect_task

    assert game_state.phase == GamePhase.PAUSED
    assert game_state.pause_reason == ADMIN_DISCONNECT_PAUSE_REASON
