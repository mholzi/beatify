"""Crate Digger regeneration: round cap, live T&A flag, rematch (#3710-#3712)."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.beatify.const import DOMAIN, PROVIDER_MA_LIBRARY
from custom_components.beatify.game.state import GamePhase, GameState
from custom_components.beatify.server.game_views import StartGameView
from custom_components.beatify.services.factories import ha_service_factories

SPEAKER = "media_player.ma_speaker"


def _songs(prefix: str, n: int) -> list[dict[str, Any]]:
    return [
        {
            "year": 1980 + i,
            "title": f"{prefix} {i}",
            "artist": f"Artist {i}",
            "uri_ma_library": f"library://track/{prefix}{i}",
        }
        for i in range(n)
    ]


def _hass() -> MagicMock:
    hass = MagicMock()
    hass.states.get.return_value = MagicMock(state="playing")

    def _bg(coro, *_a, **_k):
        coro.close()
        return MagicMock()

    hass.async_create_background_task = MagicMock(side_effect=_bg)
    return hass


async def _create(body_extra: dict[str, Any], generator: AsyncMock):
    hass = _hass()
    game_state = GameState(service_factories=ha_service_factories(hass))
    game_state._hass = hass
    hass.data = {DOMAIN: {"game": game_state}}
    body = {
        "playlists": [],
        "media_player": SPEAKER,
        "provider": PROVIDER_MA_LIBRARY,
        **body_extra,
    }
    request = MagicMock()
    request.remote = "1.2.3.4"
    request.json = AsyncMock(return_value=body)
    reg = MagicMock()
    reg.async_get.return_value = MagicMock(platform="music_assistant")
    with (
        patch(
            "custom_components.beatify.server.game_views.is_authorized_http",
            return_value=True,
        ),
        patch("homeassistant.helpers.entity_registry.async_get", return_value=reg),
        patch(
            "custom_components.beatify.server.game_views._generate_library_songs",
            new=generator,
        ),
        patch(
            "custom_components.beatify.server.game_views.async_get_native_twin_remap",
            new=AsyncMock(return_value={}),
        ),
    ):
        resp = await StartGameView(hass).post(request)
    assert resp.status == 200, resp.body
    return game_state, hass


async def _run_hook(game_state: GameState, hass: MagicMock, generator: AsyncMock):
    with (
        patch(
            "custom_components.beatify.server.game_views._generate_library_songs",
            new=generator,
        ),
        patch(
            "custom_components.beatify.server.game_views."
            "async_load_game_output_settings",
            new=AsyncMock(return_value={}),
        ),
    ):
        hook = game_state.pre_start_hook
        game_state.pre_start_hook = None
        await hook(game_state)


@pytest.mark.asyncio
async def test_replace_songs_keeps_the_round_cap_3711():
    gen = AsyncMock(return_value=(_songs("a", 30), None))
    gs, hass = await _create({"max_rounds": 10}, gen)
    assert gs.max_rounds == 10
    assert gs.total_rounds == 10
    await _run_hook(gs, hass, AsyncMock(return_value=(_songs("b", 30), None)))
    assert gs.total_rounds == 10
    assert gs.songs[0]["title"] == "b 0"


@pytest.mark.asyncio
async def test_hook_uses_the_current_title_artist_flag_3712():
    gen = AsyncMock(return_value=(_songs("a", 30), None))
    gs, hass = await _create({"title_artist_mode": True}, gen)
    assert gs.title_artist_mode is True
    # The host switches the lobby to Year mode afterwards (update-lobby).
    gs.title_artist_mode = False
    regen = AsyncMock(return_value=(_songs("b", 30), None))
    await _run_hook(gs, hass, regen)
    assert regen.await_args.kwargs["title_artist_mode"] is False

    # And the other direction.
    gs2, hass2 = await _create({}, gen)
    gs2.title_artist_mode = True
    regen2 = AsyncMock(return_value=(_songs("c", 30), None))
    await _run_hook(gs2, hass2, regen2)
    assert regen2.await_args.kwargs["title_artist_mode"] is True


@pytest.mark.asyncio
async def test_rematch_regenerates_library_songs_3710():
    gen = AsyncMock(return_value=(_songs("a", 30), None))
    gs, hass = await _create({"max_rounds": 10}, gen)
    await _run_hook(gs, hass, gen)
    assert gs.pre_start_hook is None  # consumed by the first start
    gs._set_phase(GamePhase.END)

    gs.rematch_game()
    assert callable(gs.pre_start_hook)
    fresh = AsyncMock(return_value=(_songs("z", 30), None))
    await _run_hook(gs, hass, fresh)
    fresh.assert_awaited_once()
    assert gs.songs[0]["title"] == "z 0"
    assert gs.total_rounds == 10

    # A second rematch re-arms it again.
    gs._set_phase(GamePhase.END)
    gs.rematch_game()
    assert callable(gs.pre_start_hook)


@pytest.mark.asyncio
async def test_rematch_with_playlist_swap_does_not_regenerate_3710():
    gen = AsyncMock(return_value=(_songs("a", 30), None))
    gs, _hass_ = await _create({}, gen)
    gs.pre_start_hook = None
    gs._set_phase(GamePhase.END)
    swap = _songs("picked", 12)
    gs.rematch_game(songs=swap, playlists=["picked.json"])
    assert gs.pre_start_hook is None


@pytest.mark.asyncio
async def test_non_library_rematch_has_no_hook_3710():
    gs = GameState()
    gs.create_game(
        playlists=["x.json"],
        songs=[
            {
                "year": 1990 + i,
                "title": f"t{i}",
                "artist": "a",
                "uri": f"spotify:track:{i:022d}",
                "uri_spotify": f"spotify:track:{i:022d}",
            }
            for i in range(5)
        ],
        media_player="media_player.x",
        base_url="http://h",
    )
    gs._set_phase(GamePhase.END)
    gs.rematch_game()
    assert gs.pre_start_hook is None


@pytest.mark.asyncio
async def test_ending_an_unstarted_library_lobby_clears_hooks():
    gen = AsyncMock(return_value=(_songs("a", 30), None))
    gs, _hass_ = await _create({}, gen)
    assert gs.pre_start_hook is not None
    await gs.end_game()
    assert gs.pre_start_hook is None
    assert gs.library_regen_hook is None
