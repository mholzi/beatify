"""#3723 — host rights are limited to Home Assistant admin users by default.

``is_authorized_http`` (every host HTTP endpoint) and ``_is_ha_authenticated``
(``admin_connect``, the host ``join`` claim, the ``phone`` browser role) used
to accept any valid Home Assistant access token. A restricted HA account (a
child's, a guest's, a dashboard-only user) could therefore host. Both helpers
now require ``refresh_token.user.is_admin``, the same rule as
``async_require_admin`` in ``ha_services.py``. The ``allow_non_admin_host``
integration option (default OFF, read live from ``hass.data``) restores the
earlier behaviour. Players never pass through these helpers.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from custom_components.beatify.const import (
    CONF_ALLOW_NON_ADMIN_HOST,
    DEFAULT_ALLOW_NON_ADMIN_HOST,
    DOMAIN,
    ERR_UNAUTHORIZED,
)
from custom_components.beatify.server.companion_auth import (
    is_authorized_http,
    non_admin_host_allowed,
    refresh_token_may_host,
)
from custom_components.beatify.server.game_views import EndGameView
from custom_components.beatify.server.stats_views import StatsView
from custom_components.beatify.server.ws_handlers import _is_ha_authenticated
from tests.unit import _ha_stubs
from tests.unit.test_websocket import _make_handler_and_game, _make_ws

ADMIN_TOKEN = "admin-token"
USER_TOKEN = "user-token"


def _refresh_token(*, is_admin: bool) -> SimpleNamespace:
    return SimpleNamespace(user=SimpleNamespace(is_admin=is_admin))


def _validate(token):
    if token == ADMIN_TOKEN:
        return _refresh_token(is_admin=True)
    if token == USER_TOKEN:
        return _refresh_token(is_admin=False)
    return None


def _install_auth(hass, *, allow_non_admin: bool | None) -> None:
    hass.auth.async_validate_access_token = MagicMock(side_effect=_validate)
    domain = hass.data.setdefault(DOMAIN, {})
    # The Companion bypass stays off: these tests are about the token path.
    domain["companion_auth_bypass_enabled"] = False
    if allow_non_admin is None:
        domain.pop("allow_non_admin_host", None)
    else:
        domain["allow_non_admin_host"] = allow_non_admin


def _http_request(token: str | None) -> MagicMock:
    request = MagicMock()
    request.headers = {"Authorization": f"Bearer {token}"} if token else {}
    request.remote = "192.168.1.20"
    request.path = "/beatify/api/end-game"
    return request


def _errors(ws) -> list[dict]:
    return [
        call.args[0]
        for call in ws.send_json.call_args_list
        if call.args
        and isinstance(call.args[0], dict)
        and call.args[0].get("type") == "error"
    ]


# ---------------------------------------------------------------------------
# Shared decision
# ---------------------------------------------------------------------------


class TestDecision:
    def test_default_is_admins_only(self):
        assert DEFAULT_ALLOW_NON_ADMIN_HOST is False
        assert CONF_ALLOW_NON_ADMIN_HOST == "allow_non_admin_host"

    def test_absent_option_means_admins_only(self):
        # Existing installs never stored the option and fresh test hass mocks
        # carry no flag: both must fall back to the default without errors.
        hass = MagicMock()
        hass.data = {}
        assert non_admin_host_allowed(hass) is False
        hass.data = {DOMAIN: {}}
        assert non_admin_host_allowed(hass) is False
        assert refresh_token_may_host(hass, _refresh_token(is_admin=False)) is False
        assert refresh_token_may_host(hass, _refresh_token(is_admin=True)) is True

    def test_token_without_user_is_refused(self):
        hass = MagicMock()
        hass.data = {DOMAIN: {"allow_non_admin_host": True}}
        assert refresh_token_may_host(hass, SimpleNamespace(user=None)) is False


# ---------------------------------------------------------------------------
# HTTP host path
# ---------------------------------------------------------------------------


class TestHttp:
    @pytest.mark.parametrize("allow", [None, False])
    def test_non_admin_bearer_is_refused_by_default(self, allow):
        hass = MagicMock()
        hass.data = {}
        _install_auth(hass, allow_non_admin=allow)
        assert is_authorized_http(_http_request(USER_TOKEN), hass) is False

    def test_admin_bearer_is_accepted(self):
        hass = MagicMock()
        hass.data = {}
        _install_auth(hass, allow_non_admin=None)
        assert is_authorized_http(_http_request(ADMIN_TOKEN), hass) is True

    def test_option_on_lets_non_admin_through(self):
        hass = MagicMock()
        hass.data = {}
        _install_auth(hass, allow_non_admin=True)
        assert is_authorized_http(_http_request(USER_TOKEN), hass) is True

    def test_option_is_read_live(self):
        hass = MagicMock()
        hass.data = {}
        _install_auth(hass, allow_non_admin=False)
        request = _http_request(USER_TOKEN)
        assert is_authorized_http(request, hass) is False
        hass.data[DOMAIN]["allow_non_admin_host"] = True
        assert is_authorized_http(request, hass) is True
        hass.data[DOMAIN]["allow_non_admin_host"] = False
        assert is_authorized_http(request, hass) is False

    async def test_end_game_view_refuses_non_admin(self):
        hass = MagicMock()
        hass.data = {DOMAIN: {"game": None}}
        _install_auth(hass, allow_non_admin=None)

        resp = await EndGameView(hass).post(_http_request(USER_TOKEN))

        assert resp.status == 401

    async def test_end_game_view_admits_admin(self):
        hass = MagicMock()
        hass.data = {DOMAIN: {"game": None}}
        _install_auth(hass, allow_non_admin=None)

        resp = await EndGameView(hass).post(_http_request(ADMIN_TOKEN))

        # Past the auth gate: no game is running, so it is not a 401.
        assert resp.status != 401

    async def test_end_game_view_admits_non_admin_with_option_on(self):
        hass = MagicMock()
        hass.data = {DOMAIN: {"game": None}}
        _install_auth(hass, allow_non_admin=True)

        resp = await EndGameView(hass).post(_http_request(USER_TOKEN))

        assert resp.status != 401


class TestStatsView:
    """``/beatify/api/stats`` keeps HA's middleware auth, plus the admin rule."""

    def _request(self, *, is_admin: bool | None) -> dict:
        user = None if is_admin is None else SimpleNamespace(is_admin=is_admin)
        return {"hass_user": user}

    async def test_non_admin_is_refused(self):
        hass = MagicMock()
        hass.data = {DOMAIN: {}}
        resp = await StatsView(hass).get(self._request(is_admin=False))
        assert resp.status == 403

    async def test_admin_is_served(self):
        hass = MagicMock()
        hass.data = {DOMAIN: {}}
        resp = await StatsView(hass).get(self._request(is_admin=True))
        assert resp.status == 200

    async def test_non_admin_with_option_on_is_served(self):
        hass = MagicMock()
        hass.data = {DOMAIN: {"allow_non_admin_host": True}}
        resp = await StatsView(hass).get(self._request(is_admin=False))
        assert resp.status == 200


# ---------------------------------------------------------------------------
# WebSocket host paths
# ---------------------------------------------------------------------------


class TestWebSocket:
    async def test_admin_connect_refuses_non_admin(self):
        handler, _game, ws = _make_handler_and_game()
        _install_auth(handler.hass, allow_non_admin=None)

        await handler._handle_message(
            ws, {"type": "admin_connect", "ha_token": USER_TOKEN}
        )

        assert [e["code"] for e in _errors(ws)] == [ERR_UNAUTHORIZED]
        assert not handler.is_admin_socket(ws)

    async def test_admin_connect_accepts_admin(self):
        handler, _game, ws = _make_handler_and_game()
        _install_auth(handler.hass, allow_non_admin=None)

        await handler._handle_message(
            ws, {"type": "admin_connect", "ha_token": ADMIN_TOKEN}
        )

        assert _errors(ws) == []
        assert handler.is_admin_socket(ws)

    async def test_admin_connect_option_on_accepts_non_admin(self):
        handler, _game, ws = _make_handler_and_game()
        _install_auth(handler.hass, allow_non_admin=True)

        await handler._handle_message(
            ws, {"type": "admin_connect", "ha_token": USER_TOKEN}
        )

        assert _errors(ws) == []
        assert handler.is_admin_socket(ws)

    async def test_host_join_claim_refuses_non_admin(self):
        handler, game_state, ws = _make_handler_and_game()
        _install_auth(handler.hass, allow_non_admin=None)

        await handler._handle_message(
            ws,
            {"type": "join", "name": "Host", "is_admin": True, "ha_token": USER_TOKEN},
        )

        assert [e["code"] for e in _errors(ws)] == [ERR_UNAUTHORIZED]
        player = game_state.get_player("Host")
        assert player is None or not player.is_admin

    async def test_host_join_claim_accepts_admin(self):
        handler, game_state, ws = _make_handler_and_game()
        _install_auth(handler.hass, allow_non_admin=None)

        await handler._handle_message(
            ws,
            {
                "type": "join",
                "name": "Host",
                "is_admin": True,
                "ha_token": ADMIN_TOKEN,
            },
        )

        assert _errors(ws) == []
        assert game_state.get_player("Host").is_admin

    def test_helper_follows_the_option_live(self):
        handler, _game, ws = _make_handler_and_game()
        _install_auth(handler.hass, allow_non_admin=False)
        data = {"ha_token": USER_TOKEN}
        assert _is_ha_authenticated(handler, data, ws) is False
        handler.hass.data[DOMAIN]["allow_non_admin_host"] = True
        assert _is_ha_authenticated(handler, data, ws) is True


# ---------------------------------------------------------------------------
# Players never touch the host helpers
# ---------------------------------------------------------------------------


class TestPlayersUnaffected:
    async def test_plain_player_join_needs_no_token(self):
        handler, game_state, ws = _make_handler_and_game()
        _install_auth(handler.hass, allow_non_admin=None)

        await handler._handle_message(ws, {"type": "join", "name": "Alice"})

        assert _errors(ws) == []
        assert game_state.get_player("Alice") is not None
        handler.hass.auth.async_validate_access_token.assert_not_called()

    async def test_player_join_alongside_non_admin_rejection(self):
        handler, game_state, host_ws = _make_handler_and_game()
        _install_auth(handler.hass, allow_non_admin=None)
        await handler._handle_message(
            host_ws,
            {"type": "join", "name": "Kid", "is_admin": True, "ha_token": USER_TOKEN},
        )
        guest = _make_ws()

        await handler._handle_message(guest, {"type": "join", "name": "Guest"})

        assert _errors(guest) == []
        assert game_state.get_player("Guest") is not None


# ---------------------------------------------------------------------------
# Options flow and live update
# ---------------------------------------------------------------------------


class TestOptions:
    async def test_options_flow_offers_toggle_with_default_off(self):
        _ha_stubs.install()
        from custom_components.beatify.config_flow import BeatifyOptionsFlow

        flow = BeatifyOptionsFlow()
        flow.config_entry = SimpleNamespace(options={})
        result = await flow.async_step_init(None)

        assert result["type"] == "form"
        schema = result["data_schema"]
        assert "allow_non_admin_host" in schema
        assert "enable_companion_auth_bypass" in schema

    async def test_options_flow_saves_both_toggles(self):
        _ha_stubs.install()
        from custom_components.beatify.config_flow import BeatifyOptionsFlow

        flow = BeatifyOptionsFlow()
        flow.config_entry = SimpleNamespace(
            options={"enable_companion_auth_bypass": True}
        )
        result = await flow.async_step_init(
            {"allow_non_admin_host": True, "enable_companion_auth_bypass": True}
        )

        assert result["type"] == "create_entry"
        assert result["data"] == {
            "allow_non_admin_host": True,
            "enable_companion_auth_bypass": True,
        }

    async def test_update_listener_mirrors_the_option(self):
        import custom_components.beatify as beatify_init

        hass = MagicMock()
        hass.data = {DOMAIN: {"allow_non_admin_host": False}}
        entry = SimpleNamespace(options={"allow_non_admin_host": True})

        await beatify_init._async_update_options(hass, entry)
        assert hass.data[DOMAIN]["allow_non_admin_host"] is True

        entry.options = {}
        await beatify_init._async_update_options(hass, entry)
        assert hass.data[DOMAIN]["allow_non_admin_host"] is False


def test_translations_carry_the_option():
    import json
    from pathlib import Path

    tdir = (
        Path(__file__).resolve().parents[2]
        / "custom_components"
        / "beatify"
        / "translations"
    )
    files = sorted(tdir.glob("*.json"))
    assert files
    for path in files:
        init = json.loads(path.read_text(encoding="utf-8"))["options"]["step"]["init"]
        assert init["data"].get("allow_non_admin_host"), path.name
        assert init["data_description"].get("allow_non_admin_host"), path.name
