"""#3890 — ending the game during a pending start is not a start failure.

#3877 made ``start_round()`` abort quietly when ``end_game`` lands while the
round is being prepared. The abort comes back as a bare ``False``, so
``start-gameplay`` answered it with HTTP 500 "Failed to start game". The host
ended the game on purpose: both start surfaces must stay non-error.
"""

from __future__ import annotations

import json
import logging
from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.beatify.const import DOMAIN
from custom_components.beatify.server.game_views import StartGameplayView
from custom_components.beatify.server.ws_handlers.admin import admin_start_game

from tests.conftest import make_game_state, make_songs


def _lobby():
    state = make_game_state()
    state.create_game(
        playlists=["test.json"],
        songs=make_songs(5),
        media_player="media_player.test",
        base_url="http://localhost:8123",
    )
    for i in range(2):
        ws = AsyncMock()
        ws.closed = False
        state.add_player(f"P{i}", ws)
        state.get_player(f"P{i}").connected = True
    return state


def _handler() -> MagicMock:
    handler = MagicMock()
    handler.broadcast = AsyncMock()
    handler.broadcast_state = AsyncMock()
    handler.broadcast_metadata_update = AsyncMock()
    return handler


def _ended_during_start(state):
    async def start_round(*_a, **_kw):
        state._game_epoch += 1  # what end_game() does
        return False

    state.start_round = start_round
    return state


@patch(
    "custom_components.beatify.server.game_views.is_authorized_http",
    return_value=True,
)
async def _rest(state, handler, _auth):
    hass = MagicMock()
    hass.data = {DOMAIN: {"game": state, "ws_handler": handler}}
    return await StartGameplayView(hass).post(MagicMock())


async def test_rest_start_aborted_by_end_game_is_409_not_500(caplog):
    handler = _handler()
    with caplog.at_level(logging.WARNING):
        resp = await _rest(_ended_during_start(_lobby()), handler)
    body = json.loads(resp.body)
    assert resp.status == 409
    assert body["code"] == "START_ABORTED"
    assert body["message_key"] == "START_ABORTED"
    assert "failed to start" not in body["message"].lower()
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]
    handler.broadcast_state.assert_awaited()


async def test_rest_real_failure_is_still_500():
    state = _lobby()

    async def start_round(*_a, **_kw):
        return False

    state.start_round = start_round
    resp = await _rest(state, _handler())
    assert resp.status == 500


async def test_websocket_start_aborted_by_end_game_sends_no_error():
    handler = _handler()
    ws = AsyncMock()
    await admin_start_game(handler, ws, {}, _ended_during_start(_lobby()))
    ws.send_json.assert_not_called()
    handler.broadcast_state.assert_awaited()
