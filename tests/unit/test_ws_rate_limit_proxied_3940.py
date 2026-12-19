"""A party behind one proxied address must be able to join (#3940).

The WebSocket upgrade capped connections at 10 per ``request.remote``. Through
Nabu Casa or a reverse proxy every guest can arrive from the same address, so
the 11th phone got HTTP 429 while joining. A proxied upgrade (forwarding
headers or a Home Assistant Cloud connection, ``is_proxied_request``) now gets
room for every player plus the TV and admin pages. Direct clients keep the
old cap, and the proxied cap is still a cap.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from aiohttp.test_utils import make_mocked_request

from custom_components.beatify.const import DOMAIN, MAX_PLAYERS
from custom_components.beatify.server.websocket import BeatifyWebSocketHandler
from custom_components.beatify.services.playback import BrowserClientRegistry

PROXY_ADDR = "172.30.32.1"
# The TV page, the admin page and the admin spectator socket.
TV_AND_ADMIN = 3


class _Upgraded(Exception):
    """Raised in place of the WebSocket handshake: the request was let in."""


def _handler() -> BeatifyWebSocketHandler:
    hass = MagicMock()
    hass.data = {DOMAIN: {}}
    return BeatifyWebSocketHandler(hass, browser_clients=BrowserClientRegistry())


def _request(*, proxied: bool):
    headers = {"User-Agent": "Mozilla/5.0"}
    if proxied:
        headers["X-Forwarded-For"] = "203.0.113.7"
    transport = MagicMock()
    transport.get_extra_info.return_value = (PROXY_ADDR, 50000)
    return make_mocked_request(
        "GET", "/beatify/ws", headers=headers, transport=transport
    )


async def _connect(handler, *, proxied: bool) -> int | None:
    """Run one upgrade; return 429 when refused, None when let through."""
    with patch(
        "custom_components.beatify.server.websocket.web.WebSocketResponse.prepare",
        side_effect=_Upgraded,
    ):
        try:
            response = await handler.handle(_request(proxied=proxied))
        except _Upgraded:
            return None
    return response.status


async def test_full_party_joins_through_one_proxied_address():
    handler = _handler()
    party = MAX_PLAYERS + TV_AND_ADMIN

    results = [await _connect(handler, proxied=True) for _ in range(party)]

    assert results == [None] * party


async def test_fifteen_proxied_sockets_from_one_address():
    """The issue's own check: 15 sockets from one address."""
    handler = _handler()
    results = [await _connect(handler, proxied=True) for _ in range(15)]
    assert 429 not in results


async def test_proxied_limit_is_still_a_limit():
    handler = _handler()
    limit = handler.RATE_LIMIT_CONNECTIONS_PROXIED
    assert limit >= MAX_PLAYERS + TV_AND_ADMIN

    for _ in range(limit):
        assert await _connect(handler, proxied=True) is None
    assert await _connect(handler, proxied=True) == 429


async def test_direct_clients_keep_the_old_cap():
    handler = _handler()
    limit = handler.RATE_LIMIT_CONNECTIONS
    assert limit == 10

    for _ in range(limit):
        assert await _connect(handler, proxied=False) is None
    assert await _connect(handler, proxied=False) == 429


async def test_cloud_connection_counts_as_proxied():
    """Nabu Casa adds no forwarding header; the cloud verdict alone counts."""
    handler = _handler()
    with patch(
        "custom_components.beatify.server.companion_auth._is_cloud_connection",
        return_value=True,
    ):
        results = [
            await _connect(handler, proxied=False)
            for _ in range(MAX_PLAYERS + TV_AND_ADMIN)
        ]
    assert 429 not in results


async def test_upgrade_meta_still_carries_the_proxy_verdict():
    """#3202: the Companion bypass reads ``proxied`` from the same meta."""
    handler = _handler()
    captured = {}

    async def _prepare(self, request):  # noqa: ANN001, ARG001
        captured.update(self.beatify_request_meta)
        raise _Upgraded

    with patch(
        "custom_components.beatify.server.websocket.web.WebSocketResponse.prepare",
        new=_prepare,
    ):
        try:
            await handler.handle(_request(proxied=True))
        except _Upgraded:
            pass
    assert captured["proxied"] is True
    assert captured["remote"] == PROXY_ADDR
