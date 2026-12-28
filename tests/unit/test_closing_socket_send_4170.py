"""#4170 — a broadcast to a socket that is just closing is not a WARNING."""

from __future__ import annotations

import logging
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.beatify.server.websocket import BeatifyWebSocketHandler


@pytest.mark.asyncio
async def test_closing_transport_is_logged_at_debug(caplog):
    caplog.set_level(logging.DEBUG)
    ws = MagicMock()
    ws.send_str = AsyncMock(
        side_effect=ConnectionResetError("Cannot write to closing transport")
    )
    handler = BeatifyWebSocketHandler.__new__(BeatifyWebSocketHandler)

    await handler._safe_send(ws, "{}")

    (record,) = [r for r in caplog.records if "closing transport" in r.message]
    assert record.levelno == logging.DEBUG
