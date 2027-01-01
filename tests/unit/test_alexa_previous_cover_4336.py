"""#4336: on Alexa the previous song's cover must not be shown for the new one."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.beatify.services import media_player as mp

OLD = "https://art.example/old.jpg"
NEW = "https://art.example/new.jpg"
SONG = {"_resolved_uri": "amazon:Toto|Africa", "artist": "Toto", "title": "Africa"}


def _state(picture: str, title: str) -> MagicMock:
    state = MagicMock()
    state.attributes = {"entity_picture": picture, "media_title": title}
    return state


async def _start_and_fetch(update: MagicMock | None, during_play=None) -> str:
    """Play SONG, optionally push a later state, return the cover handed out."""
    hass = MagicMock()
    hass.states.get.return_value = _state(OLD, "Rosanna")

    async def _play(*_args, **_kwargs) -> None:
        if during_play:
            hass.states.get.return_value = during_play

    hass.services.async_call = AsyncMock(side_effect=_play)
    service = mp.MediaPlayerService(
        hass, "media_player.echo", platform="alexa_media", provider="amazon_music"
    )
    listeners = []

    def _track(_hass, _entities, action):
        listeners.append(action)
        return lambda: None

    with (
        patch.object(mp, "async_track_state_change_event", _track),
        patch.object(mp, "TEXT_SEARCH_ART_TIMEOUT", 0.2),
        patch.object(mp, "METADATA_WAIT_TIMEOUT", 0.01),
    ):
        assert await service.play_song(SONG)
        task = asyncio.create_task(
            service.wait_for_metadata_update(SONG["_resolved_uri"])
        )
        if update:
            await asyncio.sleep(0.05)
            hass.states.get.return_value = update
            for listener in listeners:
                listener(MagicMock(data={"new_state": update}))
        return (await task)["album_art"]


@pytest.mark.asyncio
async def test_late_cover_is_picked_up():
    assert await _start_and_fetch(_state(NEW, "Africa")) == mp.proxy_album_art(NEW)


@pytest.mark.asyncio
async def test_title_ahead_of_cover_still_waits_for_the_cover():
    art = await _start_and_fetch(
        _state(NEW, "Africa"), during_play=_state(OLD, "Africa")
    )
    assert art == mp.proxy_album_art(NEW)


@pytest.mark.asyncio
async def test_cover_already_updated_when_play_returns():
    art = await _start_and_fetch(None, during_play=_state(NEW, "Africa"))
    assert art == mp.proxy_album_art(NEW)


@pytest.mark.asyncio
async def test_previous_cover_is_never_returned():
    assert await _start_and_fetch(None) == mp.NO_ARTWORK_PLACEHOLDER
