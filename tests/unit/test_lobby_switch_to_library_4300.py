"""A lobby switched to My Music kept its old music service (#4300).

The lobby held Deezer songs. update-lobby rebuilt them for ``ma_library``, got
an empty pool, kept the previous setup, and the start then failed with "Deezer
is not available in Music Assistant" although the host had picked My Music.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from aiohttp import web

from tests.unit.test_lobby_playlists_2888 import _lobby, _pool_titles, _post

_VIEWS = "custom_components.beatify.server.game_views"


def _library_songs() -> list[dict[str, Any]]:
    return [
        {
            "year": 1990 + i,
            "title": f"own {i}",
            "artist": f"Artist {i}",
            "uri_ma_library": f"library://track/{i}",
            "_playlist_source": "library",
        }
        for i in range(12)
    ]


@pytest.mark.asyncio
async def test_switch_to_my_music_draws_from_the_library_pool():
    state = _lobby(["eighties.json"])
    generate = AsyncMock(return_value=(_library_songs(), None))

    with patch(f"{_VIEWS}._generate_library_songs", generate):
        data = await _post(state, {"game_options": {"provider": "ma_library"}})

    assert state.provider == "ma_library"
    assert "provider" in data["fields"]
    assert state.playlists == []
    assert _pool_titles(state) == {f"own {i}" for i in range(12)}
    assert state.pre_start_hook is not None
    assert state.library_regen_hook is state.pre_start_hook


@pytest.mark.asyncio
async def test_other_option_changes_do_not_touch_the_library():
    state = _lobby(["eighties.json"])
    provider = state.provider
    generate = AsyncMock()

    with patch(f"{_VIEWS}._generate_library_songs", generate):
        await _post(state, {"game_options": {"max_rounds": 12}})

    generate.assert_not_awaited()
    assert state.provider == provider
    assert state.pre_start_hook is None


@pytest.mark.asyncio
async def test_unusable_library_keeps_the_service_and_applies_the_rest():
    state = _lobby(["eighties.json"])
    provider = state.provider
    refused = web.json_response({"code": "LIBRARY_POOL_MISSING"}, status=400)

    with patch(
        f"{_VIEWS}._generate_library_songs",
        AsyncMock(return_value=([], refused)),
    ):
        data = await _post(
            state, {"game_options": {"provider": "ma_library", "max_rounds": 12}}
        )

    assert data["code"] == "LIBRARY_POOL_MISSING"
    assert state.provider == provider
    assert state.total_rounds == 12
    assert state.pre_start_hook is None
