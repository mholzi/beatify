"""#3758: the client watchdog yields to the server timer inside a grace window."""

from __future__ import annotations

import logging
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.beatify.const import ROUND_WATCHDOG_GRACE_SECONDS
from custom_components.beatify.game.state import GamePhase
from custom_components.beatify.server.ws_handlers.lifecycle import (
    handle_round_timeout,
)

NOW = 1_000_000.0


def _game(overdue_s: float) -> MagicMock:
    gs = MagicMock()
    gs.phase = GamePhase.PLAYING
    gs.round = 2
    gs.is_deadline_passed.return_value = True
    gs.deadline = int((NOW - overdue_s) * 1000)
    gs._round_manager._now.return_value = NOW
    gs.end_round = AsyncMock()
    return gs


@pytest.mark.asyncio
async def test_inside_grace_no_warning_no_end(caplog) -> None:
    gs = _game(0.04)
    handler = MagicMock()
    handler.broadcast_state = AsyncMock()
    with caplog.at_level(logging.DEBUG):
        await handle_round_timeout(handler, MagicMock(), {}, gs)
    gs.end_round.assert_not_awaited()
    handler.broadcast_state.assert_not_awaited()
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


@pytest.mark.asyncio
async def test_past_grace_forces_end_with_warning(caplog) -> None:
    gs = _game(ROUND_WATCHDOG_GRACE_SECONDS + 0.5)
    handler = MagicMock()
    handler.broadcast_state = AsyncMock()
    with caplog.at_level(logging.DEBUG):
        await handle_round_timeout(handler, MagicMock(), {}, gs)
    gs.end_round.assert_awaited_once()
    handler.broadcast_state.assert_awaited_once()
    assert any(
        r.levelno == logging.WARNING and "client watchdog" in r.getMessage()
        for r in caplog.records
    )
