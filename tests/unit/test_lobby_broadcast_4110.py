"""TV and phones follow every change of an open lobby (#4110).

``update-lobby`` broadcast only when the language was among the changes. A new
round count, difficulty or playlist was applied to the game, while the TV and
the phones kept showing the previous settings until something else sent a frame.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp import web

from custom_components.beatify.const import DOMAIN
from custom_components.beatify.game.state import GamePhase, GameState
from custom_components.beatify.server.game_views import UpdateLobbyView
from tests.conftest import make_game_state, make_songs

VIEWS = "custom_components.beatify.server.game_views"


def _lobby() -> GameState:
    state = make_game_state()
    state.create_game(
        playlists=["test.json"],
        songs=make_songs(20),
        media_player="media_player.party",
        base_url="http://localhost:8123",
    )
    assert state.phase is GamePhase.LOBBY
    return state


async def _post(
    state: GameState, body: dict[str, Any], *, speaker_ok: bool = True
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Post ``body``; return the answer and the frames that were broadcast."""
    frames: list[dict[str, Any]] = []
    handler = MagicMock()
    handler.broadcast_state = AsyncMock(
        side_effect=lambda: frames.append(state.get_state())
    )
    hass = MagicMock()
    hass.states.get.return_value = SimpleNamespace(state="idle", name="Living Room")
    hass.data = {DOMAIN: {"game": state, "ws_handler": handler}}
    request = MagicMock()
    request.json = AsyncMock(return_value=body)
    rejected = web.json_response({"code": "PROVIDER_NOT_SUPPORTED"}, status=400)
    speaker = (body.get("media_player"), "music_assistant", None)
    with (
        patch(f"{VIEWS}.is_authorized_http", return_value=True),
        patch(
            f"{VIEWS}._validate_media_player",
            AsyncMock(return_value=speaker if speaker_ok else (None, None, rejected)),
        ),
        patch(
            f"{VIEWS}.async_load_songs_from_paths",
            AsyncMock(return_value=(make_songs(12), [])),
        ),
        patch(f"{VIEWS}._apply_tts_config", AsyncMock(return_value=True)),
        patch(f"{VIEWS}.async_save_game_output_settings", AsyncMock()),
    ):
        response = await UpdateLobbyView(hass).post(request)
    return json.loads(response.body), frames


async def test_a_new_round_count_reaches_the_screens():
    state = _lobby()

    _, frames = await _post(state, {"game_options": {"max_rounds": 12}})

    assert [f["total_rounds"] for f in frames] == [12]


async def test_a_new_difficulty_reaches_the_screens():
    state = _lobby()
    new = "hard" if state.difficulty != "hard" else "easy"

    _, frames = await _post(state, {"game_options": {"difficulty": new}})

    assert [f["difficulty"] for f in frames] == [new]


async def test_a_new_playlist_reaches_the_screens():
    state = _lobby()

    answer, frames = await _post(state, {"playlists": ["other.json"]})

    assert "playlists" in answer["fields"]
    assert len(frames) == 1


async def test_the_rest_is_shown_when_the_speaker_is_rejected():
    state = _lobby()

    answer, frames = await _post(
        state,
        {"media_player": "media_player.echo", "game_options": {"max_rounds": 12}},
        speaker_ok=False,
    )

    assert answer["code"] == "PROVIDER_NOT_SUPPORTED"
    assert [f["total_rounds"] for f in frames] == [12]


async def test_new_party_lights_reach_the_screens():
    state = _lobby()

    async def _on(entities, intensity, *_):
        state.party_lights_config = {"entity_ids": entities, "intensity": intensity}

    lights = {"enabled": True, "entity_ids": ["light.a"]}
    with patch.object(state, "configure_party_lights", _on):
        _, frames = await _post(state, {"party_lights": lights})
        assert [f["party_lights"]["entity_ids"] for f in frames] == [["light.a"]]

        # The admin repeats the same lights with its next settings change.
        _, frames = await _post(state, {"party_lights": lights})
        assert frames == []


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"language": "en", "playlists": ["test.json"]},
        # Sent along with every settings change, and on no screen in the lobby.
        {"media_player": "media_player.party", "tts": {"enabled": True}},
    ],
)
async def test_nothing_new_to_show_sends_no_frame(body: dict[str, Any]):
    state = _lobby()
    state.language = "en"
    body = {**body, "game_options": {"difficulty": state.difficulty}}

    _, frames = await _post(state, body)

    assert frames == []
