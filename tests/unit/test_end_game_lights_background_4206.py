"""#4206: the party-light celebration must not hold back the END state.

Callers broadcast END only after ``advance_to_end`` returns. It awaited the ~5 s
rainbow, so the TV sat on the last reveal saying "Starting…".
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.beatify.game.state import GamePhase
from tests.conftest import make_game_state, make_songs


def _game_with_lights():
    game = make_game_state()
    game.create_game(
        playlists=["test.json"],
        songs=make_songs(2),
        media_player="media_player.esszimmer",
        base_url="http://localhost:8123",
    )
    game._set_phase(GamePhase.PLAYING)
    game._set_phase(GamePhase.REVEAL)
    game._media_player_service = AsyncMock()

    finish = asyncio.Event()
    lights = MagicMock()
    lights.celebrate = AsyncMock(side_effect=finish.wait)
    lights.stop = AsyncMock()
    lights.start = AsyncMock()
    lights.snapshot_saved_states = MagicMock(return_value={"light.a": {}})
    game._party_lights = lights
    return game, lights, finish


@pytest.mark.asyncio
async def test_end_does_not_wait_for_the_celebration():
    game, lights, finish = _game_with_lights()

    await asyncio.wait_for(game.advance_to_end(), timeout=1)

    assert game.phase is GamePhase.END
    assert game._party_lights is None
    lights.stop.assert_not_awaited()

    # The effect still runs to its end, then the lights are restored.
    finish.set()
    await game.wait_for_light_celebration()
    lights.celebrate.assert_awaited_once()
    lights.stop.assert_awaited_once()


@pytest.mark.asyncio
async def test_disable_during_the_celebration_restores_once():
    game, lights, finish = _game_with_lights()
    await asyncio.wait_for(game.advance_to_end(), timeout=1)

    await game.disable_party_lights()
    finish.set()
    await game.wait_for_light_celebration()

    lights.stop.assert_awaited_once()


@pytest.mark.asyncio
async def test_reconfigure_during_the_celebration_keeps_the_new_lights():
    game, old, finish = _game_with_lights()
    await asyncio.wait_for(game.advance_to_end(), timeout=1)

    new = MagicMock()
    new.start = AsyncMock()
    new.stop = AsyncMock()
    game._service_factories = MagicMock(party_lights=lambda: new)
    await game.configure_party_lights(["light.a"])
    finish.set()
    await game.wait_for_light_celebration()

    old.stop.assert_awaited_once()
    assert new.start.await_args.kwargs["inherited_states"] == {"light.a": {}}
    new.stop.assert_not_awaited()
    assert game._party_lights is new
