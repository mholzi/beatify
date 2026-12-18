"""#3943: the "Wrong year?" report must not carry the guest's player name.

The Cloudflare worker turns the payload into a public GitHub issue, and the
guest is never told their name would be published. The name may stay in the
local ``data_quality_reports.json`` on the host's own machine, but nothing
that leaves the house may contain it.
"""

from __future__ import annotations

import inspect
import json
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.beatify.game.state import GamePhase
from custom_components.beatify.server import ws_handlers
from custom_components.beatify.server.ws_handlers import handle_report_data
from tests.conftest import make_player

PLAYER_NAME = "Anna Partyguest"


@pytest.mark.asyncio
async def test_outgoing_report_payload_contains_no_player_name():
    """Drive the real handler and inspect what is POSTed to the worker."""
    handler = MagicMock()
    handler.hass = MagicMock()
    handler.hass.async_add_executor_job = AsyncMock()
    coros: list = []
    handler.hass.async_create_background_task = MagicMock(
        side_effect=lambda coro, name=None: coros.append(coro)
    )

    game_state = MagicMock()
    game_state.phase = GamePhase.REVEAL
    game_state.current_song = {
        "artist": "ABBA",
        "title": "Waterloo",
        "year": 1974,
        "_playlist_source": "70s.json",
    }
    game_state.game_id = "g1"
    game_state.reported_songs = set()
    game_state.get_player_by_ws.return_value = make_player(PLAYER_NAME)

    ws = AsyncMock()
    ws.closed = False
    await handle_report_data(handler, ws, {}, game_state)
    assert len(coros) == 1

    sent: list[dict] = []
    resp = AsyncMock()
    resp.status = 201

    @asynccontextmanager
    async def _post(url, **kwargs):
        sent.append({"url": url, **kwargs})
        yield resp

    session = MagicMock()
    session.post = _post
    with patch.object(ws_handlers, "async_get_clientsession", return_value=session):
        await coros[0]

    assert len(sent) == 1
    payload = sent[0]["json"]
    assert payload["artist"] == "ABBA"
    assert "reporter" not in payload
    assert PLAYER_NAME not in json.dumps(payload)
    assert "Anna" not in json.dumps(sent[0], default=str)


def test_create_gh_issue_takes_no_reporter_argument():
    """The relay function cannot be handed a name to forward."""
    params = inspect.signature(ws_handlers._create_gh_issue).parameters
    assert "reporter" not in params
