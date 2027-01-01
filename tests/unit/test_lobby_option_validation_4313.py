"""Lobby updates enforce the same option validation as starting a game (#4313)."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.beatify.const import (
    DIFFICULTY_DEFAULT,
    DOMAIN,
    PROVIDER_DEFAULT,
    ROUND_DURATION_MAX,
    ROUND_DURATION_MIN,
)
from custom_components.beatify.game.config import GameOptions
from custom_components.beatify.game.state import GamePhase
from custom_components.beatify.server.game_views import UpdateLobbyView
from tests.conftest import make_game_state, make_songs

VIEWS = "custom_components.beatify.server.game_views"


def _lobby(
    *,
    provider: str = "spotify",
    platform: str = "music_assistant",
    media_player: str = "media_player.kitchen",
    difficulty: str = "easy",
    round_duration: int = 30,
    max_rounds: int = 10,
):
    state = make_game_state()
    state.create_game(
        playlists=["test.json"],
        songs=make_songs(20),
        media_player=media_player,
        base_url="http://localhost:8123",
        options=GameOptions(
            provider=provider,
            platform=platform,
            difficulty=difficulty,
            round_duration=round_duration,
            max_rounds=max_rounds,
        ),
    )
    assert state.phase is GamePhase.LOBBY
    return state


async def _update_lobby(
    state,
    payload: dict[str, Any],
    *,
    platform: str | None = None,
    speaker_state: str = "idle",
) -> tuple[int, dict[str, Any]]:
    hass = MagicMock()
    hass.data = {DOMAIN: {"game": state}}
    hass.states.get.return_value = SimpleNamespace(state=speaker_state, name="Speaker")
    registry = MagicMock()
    registry.async_get.return_value = MagicMock(platform=platform or state.platform)
    request = MagicMock()
    request.json = AsyncMock(return_value=payload)
    with (
        patch(f"{VIEWS}.is_authorized_http", return_value=True),
        patch(f"{VIEWS}.er.async_get", return_value=registry),
        patch(f"{VIEWS}.async_get_native_twin_remap", AsyncMock(return_value={})),
    ):
        response = await UpdateLobbyView(hass).post(request)
    return response.status, json.loads(response.body)


class TestGameOptionsValidation:
    @pytest.mark.parametrize(
        # #4299: 0 is the "♪ Song" timer now, so it is no longer out of range.
        "duration",
        [ROUND_DURATION_MIN - 1, ROUND_DURATION_MAX + 1, 1, -5],
    )
    def test_round_duration_out_of_range_rejected(self, duration: int):
        errors = GameOptions(round_duration=duration).validate()
        assert len(errors) == 1
        assert errors[0].message_key == "ROUND_DURATION_RANGE"
        assert errors[0].details == {
            "min": ROUND_DURATION_MIN,
            "max": ROUND_DURATION_MAX,
        }

    def test_apply_lobby_options_rejects_out_of_range_round_duration(self):
        state = _lobby()
        with pytest.raises(ValueError, match="Round duration must be between"):
            state.apply_lobby_options(
                GameOptions(round_duration=ROUND_DURATION_MIN - 1)
            )
        assert state.chosen_round_duration == 30

    def test_normalized_coerces_provider_difficulty_reveal_and_max_rounds(self):
        opts = GameOptions(
            provider="not_a_provider",
            difficulty="impossible",
            reveal_auto_advance=999,
            max_rounds=-3,
        ).normalized()
        assert opts.provider == PROVIDER_DEFAULT
        assert opts.difficulty == DIFFICULTY_DEFAULT
        assert opts.reveal_auto_advance == 0
        assert opts.max_rounds == 0


class TestUpdateLobbyValidation:
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "duration", [ROUND_DURATION_MIN - 1, ROUND_DURATION_MAX + 1]
    )
    async def test_round_duration_out_of_range_returns_400(self, duration: int):
        state = _lobby()
        status, body = await _update_lobby(
            state, {"game_options": {"round_duration": duration}}
        )
        assert status == 400
        assert body["error"] == "INVALID_REQUEST"
        assert body["message_key"] == "ROUND_DURATION_RANGE"
        assert state.chosen_round_duration == 30

    @pytest.mark.asyncio
    async def test_sample_duration_invalid_returns_400(self):
        state = _lobby(round_duration=30)
        status, body = await _update_lobby(
            state, {"game_options": {"sample_duration": 99}}
        )
        assert status == 400
        assert body["error"] == "INVALID_REQUEST"
        assert body["message_key"] == "SAMPLE_DURATION_INVALID"

    @pytest.mark.asyncio
    async def test_sample_duration_longer_than_round_returns_400(self):
        state = _lobby(round_duration=30)
        status, body = await _update_lobby(
            state, {"game_options": {"sample_duration": 15, "round_duration": 15}}
        )
        assert status == 400
        assert body["error"] == "INVALID_REQUEST"
        assert body["message_key"] == "SAMPLE_DURATION_TOO_LONG"

    @pytest.mark.asyncio
    async def test_unknown_provider_coerced_to_default(self):
        state = _lobby()
        state.provider = "apple_music"
        status, body = await _update_lobby(
            state, {"game_options": {"provider": "unknown_service"}}
        )
        assert status == 200
        assert state.provider == PROVIDER_DEFAULT
        assert "provider" in body["fields"]

    @pytest.mark.asyncio
    async def test_unknown_difficulty_coerced_to_default(self):
        state = _lobby(difficulty="hard")
        status, body = await _update_lobby(
            state, {"game_options": {"difficulty": "extreme"}}
        )
        assert status == 200
        assert state.difficulty == DIFFICULTY_DEFAULT
        assert "difficulty" in body["fields"]

    @pytest.mark.asyncio
    async def test_unsupported_reveal_auto_advance_normalized_to_zero(self):
        state = _lobby()
        state.reveal_auto_advance = 10
        status, body = await _update_lobby(
            state, {"game_options": {"reveal_auto_advance": 999}}
        )
        assert status == 200
        assert state.reveal_auto_advance == 0
        assert "reveal_auto_advance" in body["fields"]

    @pytest.mark.asyncio
    async def test_negative_max_rounds_clamped_to_zero(self):
        state = _lobby(max_rounds=10)
        status, body = await _update_lobby(state, {"game_options": {"max_rounds": -5}})
        assert status == 200
        assert state.max_rounds == 0
        assert "max_rounds" in body["fields"]

    @pytest.mark.asyncio
    async def test_switching_provider_to_incompatible_current_speaker_rejected(self):
        state = _lobby(
            provider="spotify",
            platform="alexa_media",
            media_player="media_player.echo",
        )
        status, body = await _update_lobby(
            state, {"game_options": {"provider": "ytmusic_free"}}
        )
        assert status == 400
        assert body["error"] == "PROVIDER_NOT_SUPPORTED"
        assert state.provider == "spotify"

    @pytest.mark.asyncio
    async def test_speaker_checked_against_new_provider_when_both_change(self):
        state = _lobby(
            provider="spotify",
            platform="music_assistant",
            media_player="media_player.kitchen",
        )
        status, body = await _update_lobby(
            state,
            {
                "media_player": "media_player.echo",
                "game_options": {"provider": "ytmusic_free"},
            },
            platform="alexa_media",
        )
        assert status == 400
        assert body["error"] == "PROVIDER_NOT_SUPPORTED"
        assert state.media_player == "media_player.kitchen"
        assert state.provider == "spotify"

    @pytest.mark.asyncio
    async def test_rejected_speaker_keeps_provider_when_retained_speaker_incompatible(
        self,
    ):
        state = make_game_state()
        songs = make_songs(20)
        for song in songs:
            song["uri_ytmusic"] = f"ytmusic:track:{song['year']}"
        state.create_game(
            playlists=["test.json"],
            songs=songs,
            media_player="media_player.echo",
            base_url="http://localhost:8123",
            options=GameOptions(
                provider="spotify",
                platform="alexa_media",
                max_rounds=10,
            ),
        )
        status, body = await _update_lobby(
            state,
            {
                "media_player": "media_player.echo_2",
                "game_options": {"provider": "ytmusic_free", "max_rounds": 15},
            },
            platform="alexa_media",
        )
        assert status == 400
        assert body["error"] == "PROVIDER_NOT_SUPPORTED"
        assert state.media_player == "media_player.echo"
        assert state.provider == "spotify"
        assert state.max_rounds == 15
        assert "provider" not in body.get("fields", [])
        assert "max_rounds" in body.get("fields", [])
