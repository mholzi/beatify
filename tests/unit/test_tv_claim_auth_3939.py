"""A guest's socket must not take the TV playback role (#3939).

``_handle_playback_register`` only protected ``role == "phone"``. A ``tv``
claim was accepted from any socket, so a guest with a browser console could
move the round's audio to their own device and the room went quiet.

Taking the TV role away from another live page now needs the host's login
(an admin socket or a valid HA token — the same check as ``phone`` and
``admin_connect``). The real TV page has no login, so every step it takes
without one must keep working: register on load, claim on "Sound on", claim
again after a reconnect.

The auth path is the real ``_is_ha_authenticated``: the fake HA auth manager
refuses an unknown token and a non-admin user like the real one does.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from custom_components.beatify.const import DOMAIN
from custom_components.beatify.server.websocket import BeatifyWebSocketHandler
from custom_components.beatify.services.playback import BrowserClientRegistry

ADMIN_TOKEN = "admin-token"
GUEST_TOKEN = "non-admin-token"


def _ws() -> AsyncMock:
    ws = AsyncMock()
    ws.send_json = AsyncMock()
    ws.closed = False
    # A plain browser on the LAN: no Companion signature, so no bypass.
    ws.beatify_request_meta = {"ua": "Mozilla/5.0", "remote": "192.168.1.50"}
    return ws


def _validate(token: str):
    if token == ADMIN_TOKEN:
        return SimpleNamespace(user=SimpleNamespace(is_admin=True))
    if token == GUEST_TOKEN:
        return SimpleNamespace(user=SimpleNamespace(is_admin=False))
    return None  # unknown token: HA's auth manager finds no refresh token


def _handler() -> BeatifyWebSocketHandler:
    hass = MagicMock()
    hass.data = {DOMAIN: {}}
    hass.auth.async_validate_access_token = MagicMock(side_effect=_validate)
    return BeatifyWebSocketHandler(hass, browser_clients=BrowserClientRegistry())


def _frames(ws: AsyncMock) -> list[dict]:
    return [c[0][0] for c in ws.send_json.call_args_list]


async def _register(handler, ws, **extra) -> None:
    await handler._handle_message(
        ws, {"type": "playback_register", "role": "tv", **extra}
    )


async def _tv_with_sound_on(handler) -> AsyncMock:
    """The real TV page: registers on load, then claims on "Sound on"."""
    tv = _ws()
    await _register(handler, tv, claim=False)
    await _register(handler, tv, claim=True)
    assert handler.browser_clients.holds("tv", tv)
    return tv


# -- refused ------------------------------------------------------------------


async def test_unauthenticated_claim_cannot_take_the_tv_role():
    handler = _handler()
    tv = await _tv_with_sound_on(handler)
    guest = _ws()

    await _register(handler, guest, claim=True)

    assert handler.browser_clients.holds("tv", tv)
    assert {"type": "playback_released", "role": "tv"} not in _frames(tv)
    assert _frames(guest)[-1] == {
        "type": "playback_registered",
        "role": "tv",
        "active": False,
        "held_elsewhere": True,
    }


async def test_claim_with_an_unknown_token_is_refused():
    handler = _handler()
    tv = await _tv_with_sound_on(handler)
    guest = _ws()

    await _register(handler, guest, claim=True, ha_token="forged")

    assert handler.browser_clients.holds("tv", tv)


async def test_claim_by_a_non_admin_ha_user_is_refused():
    handler = _handler()
    tv = await _tv_with_sound_on(handler)
    guest = _ws()

    await _register(handler, guest, claim=True, ha_token=GUEST_TOKEN)

    assert handler.browser_clients.holds("tv", tv)


async def test_refused_claim_mid_round_sends_the_guest_no_clip():
    handler = _handler()
    await _tv_with_sound_on(handler)
    guest = _ws()
    started = []
    handler._start_running_clip_on = AsyncMock(side_effect=started.append)

    await _register(handler, guest, claim=True)

    assert started == []
    assert all(f.get("type") != "browser_audio" for f in _frames(guest))


# -- still allowed --------------------------------------------------------------


async def test_admin_token_claim_takes_the_role():
    handler = _handler()
    tv = await _tv_with_sound_on(handler)
    other = _ws()

    await _register(handler, other, claim=True, ha_token=ADMIN_TOKEN)

    assert handler.browser_clients.holds("tv", other)
    assert {"type": "playback_released", "role": "tv"} in _frames(tv)


async def test_admin_socket_claim_takes_the_role():
    handler = _handler()
    await _tv_with_sound_on(handler)
    admin = _ws()
    handler.add_admin_socket(admin)

    await _register(handler, admin, claim=True)

    assert handler.browser_clients.holds("tv", admin)


async def test_real_tv_flow_without_login_keeps_working():
    """dashboard.js: register on load, claim on "Sound on", reclaim on reconnect."""
    handler = _handler()
    tv = _ws()

    # Page load: plain registration takes the free role.
    await _register(handler, tv, claim=False)
    assert _frames(tv)[-1]["active"] is True

    # "Sound on": the page claims the role it already holds.
    await _register(handler, tv, claim=True)
    assert _frames(tv)[-1]["active"] is True

    # Wi-Fi blip: the old socket is gone, the new one claims again.
    tv.closed = True
    reconnected = _ws()
    await _register(handler, reconnected, claim=True)
    assert handler.browser_clients.holds("tv", reconnected)
    assert _frames(reconnected)[-1]["active"] is True


async def test_unauthenticated_claim_takes_a_free_role():
    """A TV whose first frame is already a claim (reload after "Sound on")."""
    handler = _handler()
    tv = _ws()

    await _register(handler, tv, claim=True)

    assert handler.browser_clients.holds("tv", tv)
