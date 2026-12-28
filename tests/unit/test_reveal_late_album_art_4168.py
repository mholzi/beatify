"""#4168: album art that arrives after an early reveal reaches the REVEAL view.

``metadata_update`` only refreshes the playing views, so without a new ``state``
frame TV, admin and phones kept ``no-artwork.svg`` on the reveal.
"""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.beatify.const import DOMAIN
from custom_components.beatify.game.state import GamePhase
from custom_components.beatify.server.websocket import BeatifyWebSocketHandler
from custom_components.beatify.services.playback import BrowserClientRegistry
from tests.conftest import make_game_state, make_songs

URI = "spotify:track:late"
ART = "/beatify/api/album-art?url=late.jpg"


def _setup(phase: GamePhase):
    gs = make_game_state()
    gs.create_game(
        playlists=["test.json"],
        songs=make_songs(3),
        media_player="media_player.test",
        base_url="http://localhost:8123",
    )
    gs.phase = phase
    gs.current_song = {
        "title": "Hey Jude",
        "artist": "The Beatles",
        "year": 1968,
        "album_art": "/beatify/static/img/no-artwork.svg",
        "_resolved_uri": URI,
        "uri": URI,
    }
    gs._media_player_service = MagicMock()
    gs._media_player_service.wait_for_metadata_update = AsyncMock(
        return_value={"album_art": ART}
    )

    hass = MagicMock()
    hass.data = {DOMAIN: {"game": gs}}
    handler = BeatifyWebSocketHandler(hass, browser_clients=BrowserClientRegistry())
    gs.set_metadata_update_callback(handler.broadcast_metadata_update)

    admin_ws, player_ws = AsyncMock(closed=False), AsyncMock(closed=False)
    handler.admin_ws = admin_ws
    handler.connections = {admin_ws, player_ws}
    return gs, admin_ws, player_ws


def _frames(ws: AsyncMock) -> list[dict]:
    return [json.loads(call.args[0]) for call in ws.send_str.call_args_list]


@pytest.mark.asyncio
async def test_late_art_during_reveal_sends_state_with_cover():
    gs, admin_ws, player_ws = _setup(GamePhase.REVEAL)

    await gs._fetch_metadata_async(URI)

    for ws in (admin_ws, player_ws):
        states = [f for f in _frames(ws) if f["type"] == "state"]
        assert len(states) == 1
        assert states[0]["phase"] == "REVEAL"
        assert states[0]["song"]["album_art"] == ART


@pytest.mark.asyncio
async def test_art_during_playing_sends_only_metadata_update():
    gs, admin_ws, player_ws = _setup(GamePhase.PLAYING)

    await gs._fetch_metadata_async(URI)

    for ws in (admin_ws, player_ws):
        assert [f["type"] for f in _frames(ws)] == ["metadata_update"]
