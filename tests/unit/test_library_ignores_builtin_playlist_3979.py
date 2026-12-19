"""#3979 -- My Music must not choke on a built-in playlist in the request.

The wizard's hidden Playlist Hub preselects a built-in playlist even while the
provider is My Music (``ma_library``), and the pick lands in ``setup.json`` as
``selectedPlaylists``. Start-game then loaded that playlist, found no
``uri_ma_library`` in it and reported "no playable songs", although the library
pool was full. A saved Crate Digger playlist (songs that DO carry a library
URI) is a deliberate choice and must keep working.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.beatify.const import DOMAIN, PROVIDER_MA_LIBRARY
from custom_components.beatify.game.state import GameState
from custom_components.beatify.server.game_views import StartGameView
from custom_components.beatify.services.factories import ha_service_factories

SPEAKER = "media_player.music_assistant"
BUILTIN = "70s-hits.json"
SAVED = "crate-digger-night.json"


def _closing_background_task(coro, *_a, **_k):
    coro.close()
    return MagicMock()


def _song(i, *, library):
    song = {"year": 1970 + i, "title": f"T{i}", "artist": f"A{i}", "uri": f"x:{i}"}
    song["_playlist_source"] = SAVED if library else BUILTIN
    if library:
        song["uri_ma_library"] = f"library://track/{i}"
    return song


POOL_SONGS = [_song(100 + i, library=True) for i in range(5)]


async def _start(paths, loaded):
    hass = MagicMock()
    hass.states.get.return_value = MagicMock(state="playing")
    hass.async_create_background_task = MagicMock(side_effect=_closing_background_task)
    game_state = GameState(service_factories=ha_service_factories(hass))
    game_state._hass = hass
    hass.data = {DOMAIN: {"game": game_state}}
    request = MagicMock()
    request.remote = "1.2.3.4"
    request.json = AsyncMock(
        return_value={
            "playlists": paths,
            "media_player": SPEAKER,
            "provider": PROVIDER_MA_LIBRARY,
        }
    )
    entry = MagicMock()
    entry.platform = "music_assistant"
    registry = MagicMock()
    registry.async_get.return_value = entry
    generate = AsyncMock(return_value=(list(POOL_SONGS), None))
    base = "custom_components.beatify.server.game_views."
    with (
        patch(base + "is_authorized_http", return_value=True),
        patch("homeassistant.helpers.entity_registry.async_get", return_value=registry),
        patch(base + "_generate_library_songs", new=generate),
        patch(base + "async_load_songs_from_paths", new=AsyncMock(return_value=loaded)),
        patch(base + "async_get_native_twin_remap", new=AsyncMock(return_value={})),
    ):
        resp = await StartGameView(hass).post(request)
    return resp, game_state, generate


@pytest.mark.asyncio
async def test_builtin_playlist_is_ignored_and_the_pool_is_used():
    builtin = [_song(i, library=False) for i in range(3)]
    resp, game_state, generate = await _start([BUILTIN], (builtin, []))
    assert resp.status == 200, resp.body
    generate.assert_awaited_once()
    assert all(s.get("uri_ma_library") for s in game_state.songs)
    # The lobby-start hook regenerates from the pool, like a no-playlist game.
    assert game_state.pre_start_hook is not None


@pytest.mark.asyncio
async def test_saved_library_playlist_still_plays_and_skips_the_pool():
    saved = [_song(i, library=True) for i in range(3)]
    resp, game_state, generate = await _start([SAVED], (saved, []))
    assert resp.status == 200, resp.body
    generate.assert_not_awaited()
    assert len(game_state.songs) == 3


@pytest.mark.asyncio
async def test_mixed_selection_keeps_only_the_library_songs():
    mixed = [_song(1, library=False), _song(2, library=True)]
    resp, game_state, generate = await _start([BUILTIN, SAVED], (mixed, []))
    assert resp.status == 200, resp.body
    generate.assert_not_awaited()
    assert [s["uri_ma_library"] for s in game_state.songs] == ["library://track/2"]
