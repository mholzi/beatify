"""A stalled client must not block broadcast() (#3938).

A phone that loses Wi-Fi mid-send stops reading. Its ``send_str`` then never
completes, and ``broadcast`` awaited it without a bound — holding the room's
broadcast and the caller's socket reader (the host's taps) for up to ~45 s.
Each send is now bounded by ``SEND_TIMEOUT``; a socket that times out is
dropped from ``connections`` and closed in the background.
"""

from __future__ import annotations

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock

from custom_components.beatify.const import DOMAIN
from custom_components.beatify.server.websocket import BeatifyWebSocketHandler
from custom_components.beatify.services.playback import BrowserClientRegistry


async def _never(*_args: object, **_kwargs: object) -> None:
    await asyncio.Event().wait()


def _healthy_ws() -> MagicMock:
    ws = MagicMock()
    ws.closed = False
    ws.send_str = AsyncMock()
    ws.close = AsyncMock()
    return ws


def _stalled_ws(*, close_stalls: bool = False) -> MagicMock:
    """A socket whose peer stopped reading: the send never completes."""
    ws = MagicMock()
    ws.closed = False
    ws.send_str = AsyncMock(side_effect=_never)
    if close_stalls:
        ws.close = AsyncMock(side_effect=_never)
    else:
        ws.close = AsyncMock()
    return ws


def _handler() -> BeatifyWebSocketHandler:
    hass = MagicMock()
    hass.data = {DOMAIN: {}}
    handler = BeatifyWebSocketHandler(hass, browser_clients=BrowserClientRegistry())
    handler.SEND_TIMEOUT = 0.05
    return handler


async def test_stalled_send_does_not_block_broadcast():
    handler = _handler()
    healthy = _healthy_ws()
    stalled = _stalled_ws()
    handler.connections = {healthy, stalled}

    # Without the bound this never returns.
    await asyncio.wait_for(handler.broadcast({"type": "ping_test"}), timeout=1.0)

    assert json.loads(healthy.send_str.call_args[0][0]) == {"type": "ping_test"}
    # The dead socket is dropped and closed; the healthy one stays.
    assert stalled not in handler.connections
    assert healthy in handler.connections
    await asyncio.sleep(0)
    await asyncio.gather(*handler._close_tasks)
    stalled.close.assert_awaited_once()
    healthy.close.assert_not_called()


async def test_next_broadcast_skips_the_dropped_socket():
    handler = _handler()
    healthy = _healthy_ws()
    stalled = _stalled_ws()
    handler.connections = {healthy, stalled}

    await asyncio.wait_for(handler.broadcast({"type": "a"}), timeout=1.0)
    await asyncio.wait_for(handler.broadcast({"type": "b"}), timeout=1.0)

    assert stalled.send_str.call_count == 1
    assert healthy.send_str.call_count == 2


async def test_stalled_close_is_bounded_too():
    """A peer that ignores the close frame must not leave a task hanging."""
    handler = _handler()
    stalled = _stalled_ws(close_stalls=True)
    handler.connections = {stalled}

    await asyncio.wait_for(handler.broadcast({"type": "a"}), timeout=1.0)
    await asyncio.wait_for(asyncio.gather(*handler._close_tasks), timeout=1.0)
    assert not handler._close_tasks


async def test_send_error_keeps_old_behaviour():
    """A plain send error is logged, not treated as a stall (no close)."""
    handler = _handler()
    broken = _healthy_ws()
    broken.send_str = AsyncMock(side_effect=ConnectionResetError("gone"))
    handler.connections = {broken}

    await handler.broadcast({"type": "a"})

    assert broken in handler.connections
    broken.close.assert_not_called()
