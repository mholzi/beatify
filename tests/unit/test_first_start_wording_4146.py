"""#4146 — "first start of the game" belongs to the game, not to the service.

The admin re-applies the speaker with every settings change, also while round 1
is still starting. That releases the media-player service, round 2 builds a new
one, and its first start used to be logged as the first start of the game.
"""

from __future__ import annotations

import logging
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.beatify.services.media_player import MediaPlayerService
from custom_components.beatify.services.playback.music_assistant import (
    MA_COLD_SPEAKER_MAX_SECONDS,
)
from tests.conftest import make_game_state, make_songs

_GAME_FIRST = "first start of the game"


def _factory(seen: list[tuple[bool, float]]):
    """Real MA services whose start only records and logs a slow success."""

    def build(entity_id, **kwargs):
        hass = MagicMock()
        hass.services.async_call = AsyncMock()
        service = MediaPlayerService(
            hass, entity_id, platform="music_assistant", provider="spotify"
        )
        strategy = service._strategy

        async def play(_song):
            first_play = strategy._first_play_pending
            strategy._first_play_pending = False
            elapsed = MA_COLD_SPEAKER_MAX_SECONDS + 1
            seen.append((first_play, elapsed))
            strategy._note_start_duration(
                elapsed, "spotify:track:1", 45.0, first_play=first_play
            )
            return True

        strategy.play = AsyncMock(side_effect=play)
        return service

    return build


def _new_game(seen):
    gs = make_game_state(media_player=_factory(seen))
    gs.create_game(
        playlists=["p.json"],
        songs=make_songs(),
        media_player="media_player.test",
        base_url="http://x",
    )
    return gs


async def _start(gs) -> None:
    gs._ensure_media_player_service()
    assert await gs.play_deferred_song(make_songs(1)[0])


@pytest.mark.asyncio
async def test_a_rebuilt_service_does_not_claim_the_games_first_start(caplog):
    seen: list[tuple[bool, float]] = []
    gs = _new_game(seen)

    with caplog.at_level(logging.INFO):
        await _start(gs)
    assert _GAME_FIRST in caplog.text

    caplog.clear()
    gs.release_media_player_service()  # "Lobby updated: media_player"
    with caplog.at_level(logging.INFO):
        await _start(gs)

    # The new service keeps its own cold-start handling, only the wording moves.
    assert [first_play for first_play, _ in seen] == [True, True]
    assert "first start since Beatify set the speaker up again" in caplog.text
    assert _GAME_FIRST not in caplog.text


@pytest.mark.asyncio
async def test_a_release_before_any_start_is_still_the_games_first(caplog):
    gs = _new_game([])
    gs._ensure_media_player_service()
    gs.release_media_player_service()

    with caplog.at_level(logging.INFO):
        await _start(gs)

    assert _GAME_FIRST in caplog.text


@pytest.mark.asyncio
async def test_a_new_game_starts_over(caplog):
    gs = _new_game([])
    await _start(gs)
    gs.create_game(
        playlists=["p.json"],
        songs=make_songs(),
        media_player="media_player.test",
        base_url="http://x",
    )

    caplog.clear()
    with caplog.at_level(logging.INFO):
        await _start(gs)

    assert _GAME_FIRST in caplog.text


@pytest.mark.asyncio
async def test_the_round_path_release_during_round_one(caplog):
    """The reported case, through ``start_round``."""
    seen: list[tuple[bool, float]] = []
    build = _factory(seen)

    def factory(entity_id, **kwargs):
        service = build(entity_id, **kwargs)
        service.wait_for_metadata_update = AsyncMock(return_value={})
        return service

    gs = make_game_state(media_player=factory)
    gs.create_game(
        playlists=["p.json"],
        songs=make_songs(),
        media_player="media_player.test",
        base_url="http://x",
    )

    with caplog.at_level(logging.INFO):
        assert await gs.start_round()
    assert _GAME_FIRST in caplog.text

    caplog.clear()
    gs.release_media_player_service()
    with caplog.at_level(logging.INFO):
        assert await gs.start_round()

    assert len(seen) == 2
    assert _GAME_FIRST not in caplog.text
    gs.cancel_timer()
