"""#4151 — a speaker switch during a round start must not break the start.

``UpdateLobbyView`` releases the media-player service on a speaker change, also
while a start is parked in one of its awaits. The start then went on to call
``play_song`` on ``None``.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.beatify.const import DOMAIN
from custom_components.beatify.game.state import GamePhase
from custom_components.beatify.server.game_views import UpdateLobbyView
from tests.conftest import make_game_state, make_songs

VIEWS = "custom_components.beatify.server.game_views"
OLD = "media_player.old"
NEW = "media_player.new"


def _game(platform: str = "music_assistant"):
    built: list[MagicMock] = []

    def factory(entity_id, **kwargs):
        service = MagicMock()
        service.entity_id = entity_id
        service.is_available.return_value = True
        service.verify_responsive = AsyncMock(return_value=(True, ""))
        service.play_song = AsyncMock(return_value=True)
        service.stop = AsyncMock()
        service.abandon_start = AsyncMock()
        service.wait_for_metadata_update = AsyncMock(return_value={})
        service.snapshot_saved_states.return_value = {}
        built.append(service)
        return service

    gs = make_game_state(media_player=factory)
    gs.create_game(
        playlists=["p.json"],
        songs=make_songs(),
        media_player=OLD,
        base_url="http://x",
    )
    gs.platform = platform
    gs.provider = "spotify"
    gs._ensure_media_player_service()
    return gs, built


def _switch_speaker(gs) -> None:
    gs.media_player = NEW
    gs.release_media_player_service()


def _busy_wait(gs, during):
    """Make the start wait for an announcement and run ``during`` inside it."""
    gs.announcement_busy_seconds = lambda: 1.0

    async def sleep(_seconds, *args, **kwargs):
        during()

    return patch("custom_components.beatify.game.state_lifecycle.asyncio.sleep", sleep)


@pytest.mark.asyncio
async def test_a_switch_during_the_announcement_wait_plays_on_the_new_speaker():
    gs, built = _game()

    with _busy_wait(gs, lambda: _switch_speaker(gs)):
        assert await gs.start_round()

    old, new = built
    old.play_song.assert_not_awaited()
    new.play_song.assert_awaited_once()
    assert new.entity_id == NEW
    assert gs.phase is GamePhase.PLAYING
    gs.cancel_timer()


@pytest.mark.asyncio
@pytest.mark.parametrize("old_responds", [True, False])
async def test_a_switch_during_the_probe_checks_the_new_speaker(old_responds):
    gs, built = _game("sonos")

    async def probe():
        _switch_speaker(gs)
        return old_responds, "old speaker is silent"

    built[0].verify_responsive = AsyncMock(side_effect=probe)

    assert await gs.start_round()

    old, new = built
    old.play_song.assert_not_awaited()
    new.verify_responsive.assert_awaited_once()
    new.play_song.assert_awaited_once()
    gs.cancel_timer()


@pytest.mark.asyncio
@pytest.mark.parametrize("old_succeeds", [True, False])
async def test_a_switch_during_play_song_moves_the_song(old_succeeds):
    gs, built = _game()

    async def play(_song):
        _switch_speaker(gs)
        return old_succeeds

    built[0].play_song = AsyncMock(side_effect=play)

    assert await gs.start_round()

    old, new = built
    old.abandon_start.assert_awaited_once_with(NEW)
    new.play_song.assert_awaited_once()
    assert new.play_song.await_args == old.play_song.await_args
    assert gs.phase is GamePhase.PLAYING
    gs.cancel_timer()


@pytest.mark.asyncio
async def test_an_unavailable_new_speaker_pauses_the_game():
    gs, built = _game()
    ensure = gs._ensure_media_player_service

    def switch():
        _switch_speaker(gs)
        ensure()
        built[-1].is_available.return_value = False

    with _busy_wait(gs, switch):
        assert not await gs.start_round()

    built[-1].play_song.assert_not_awaited()
    assert gs.phase is GamePhase.PAUSED
    assert gs.pause_reason == "media_player_error"


async def _update_lobby(gs, entity_id: str) -> None:
    hass = MagicMock()
    hass.data = {DOMAIN: {"game": gs}}
    hass.states.get.return_value = SimpleNamespace(state="idle", name="Speaker")
    registry = MagicMock()
    registry.async_get.return_value = MagicMock(platform="music_assistant")
    request = MagicMock()
    request.json = AsyncMock(return_value={"media_player": entity_id})
    with (
        patch(f"{VIEWS}.is_authorized_http", return_value=True),
        patch(f"{VIEWS}.er.async_get", return_value=registry),
        patch(f"{VIEWS}.async_get_native_twin_remap", AsyncMock(return_value={})),
    ):
        assert (await UpdateLobbyView(hass).post(request)).status == 200


@pytest.mark.asyncio
async def test_resending_the_same_speaker_keeps_the_service():
    gs, built = _game()

    await _update_lobby(gs, OLD)

    assert gs._media_player_service is built[0]
    assert len(built) == 1


@pytest.mark.asyncio
async def test_a_different_speaker_still_releases_the_service():
    gs, built = _game()

    await _update_lobby(gs, NEW)

    assert gs._media_player_service is not built[0]
    assert gs.media_player == NEW
