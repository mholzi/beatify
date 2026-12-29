"""The admin page's Start game replaced the settings of an API lobby (#4210).

A lobby created with ``POST /beatify/api/start-game`` (one playlist, 30 s) was
opened on the admin page. Before the phase flip the page pushes its saved setup
through ``update-lobby`` (#2769, #2888), so the rounds came from the three saved
playlists and ran 15 s.

These tests create the lobby through the real start view and push through the
real update-lobby view, with the bodies the admin page sends.
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.beatify.const import DOMAIN
from custom_components.beatify.server.game_views import UpdateLobbyView

from .conftest import make_start_game_request

SAVED = [
    {
        "year": 1980 + i,
        "title": f"saved {i}",
        "artist": f"Artist {i}",
        "uri": f"spotify:track:save{i:018d}",
        "uri_spotify": f"spotify:track:save{i:018d}",
        "_playlist_source": "saved.json",
    }
    for i in range(20)
]


async def _fake_load(_hass, _paths):
    return list(SAVED), []


async def _push(hass: MagicMock, body: dict[str, Any]) -> dict[str, Any]:
    request = MagicMock()
    request.json = AsyncMock(return_value=body)
    with patch(
        "custom_components.beatify.server.game_views.async_load_songs_from_paths",
        _fake_load,
    ):
        response = await UpdateLobbyView(hass).post(request)
    return json.loads(response.body)


def _saved_setup_push(**marker: bool) -> dict[str, Any]:
    return {
        **marker,
        "media_player": "media_player.saved",
        "game_options": {"round_duration": 15},
        "playlists": ["saved.json"],
    }


async def _create(start_game_env, **extra):
    view, hass, body = start_game_env
    body.update({"round_duration": 30, **extra})
    response = await view.post(make_start_game_request(hass, body))
    assert response.status == 200
    return hass, hass.data[DOMAIN]["game"]


@pytest.mark.asyncio
async def test_an_api_lobby_keeps_its_settings_on_admin_start(start_game_env):
    hass, game = await _create(start_game_env)

    result = await _push(hass, _saved_setup_push(setup_sync=True))

    assert result == {"updated": False, "kept": True}
    assert game.playlists == ["test.json"]
    assert game.round_duration == 30
    assert game.media_player == "media_player.test"


@pytest.mark.asyncio
async def test_an_admin_page_lobby_still_gets_the_saved_setup(start_game_env):
    # #2769 / #2888: the wizard may have replaced the setup since creation.
    hass, game = await _create(start_game_env, from_admin_page=True)

    await _push(hass, _saved_setup_push(setup_sync=True))

    assert game.playlists == ["saved.json"]
    assert game.round_duration == 15


@pytest.mark.asyncio
async def test_finishing_the_wizard_takes_an_api_lobby_over(start_game_env):
    hass, game = await _create(start_game_env)

    await _push(hass, _saved_setup_push(setup_edited=True))

    assert game.playlists == ["saved.json"]
    assert game.round_duration == 15
    # and the pushes before start apply from then on
    await _push(hass, {"setup_sync": True, "game_options": {"round_duration": 45}})
    assert game.round_duration == 45


@pytest.mark.asyncio
async def test_an_explicit_change_without_a_marker_still_applies(start_game_env):
    # A speaker picked by hand, or the language chip.
    hass, game = await _create(start_game_env)

    await _push(hass, {"language": "de"})

    assert game.language == "de"
    assert game.keeps_own_setup is True


@pytest.mark.asyncio
async def test_the_host_sees_the_api_lobbys_settings(start_game_env):
    _, game = await _create(start_game_env)

    assert game.get_state()["own_setup"]["playlists"] == ["test.json"]
    assert game.get_state()["own_setup"]["media_player"] == "media_player.test"


@pytest.mark.asyncio
async def test_an_admin_page_lobby_has_no_own_setup(start_game_env):
    _, game = await _create(start_game_env, from_admin_page=True)

    assert "own_setup" not in game.get_state()


@pytest.mark.asyncio
async def test_a_rematch_of_an_api_lobby_keeps_its_settings(start_game_env):
    _, game = await _create(start_game_env)

    game.rematch_game()

    assert game.keeps_own_setup is True
