"""#4264: rate limit and input checks on the two unauthenticated auth views.

``/beatify/auth/callback`` and ``/beatify/auth/refresh`` relay to HA's
``/auth/token`` over loopback, so HA attributes every failed attempt to
127.0.0.1. These tests pin down that:

- obviously invalid input (oversized or non-token characters) is rejected
  locally, without a relay;
- each relayed call counts against the caller's remote address, and the next
  one past the limit gets 429 before anything is relayed;
- requests rejected locally (no cookie, no code, junk) do not use up the
  budget, so guests behind a shared Nabu Casa address are never counted;
- normal sign-in and refresh still work.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.beatify.server.views import (
    BeatifyAuthCallbackView,
    BeatifyAuthRefreshView,
)

# Real HA formats: auth code = uuid4().hex, refresh token = token_hex(64).
_HA_CODE = "0123456789abcdef0123456789abcdef"
_HA_REFRESH = "ab" * 64


def _hass() -> MagicMock:
    hass = MagicMock()
    hass.http.server_port = 8123
    hass.http.ssl_certificate = None
    return hass


def _request(
    *,
    remote: str = "203.0.113.7",
    query: dict | None = None,
    refresh_cookie: str | None = None,
) -> MagicMock:
    request = MagicMock()
    request.remote = remote
    request.query = query or {}
    request.cookies = {"beatify_refresh": refresh_cookie} if refresh_cookie else {}
    request.headers = {"Host": "ha.local:8123"}
    request.scheme = "http"
    request.host = "ha.local:8123"
    return request


class _MockResponseCtx:
    def __init__(self, *, status: int, text: str):
        self._status = status
        self._text = text

    async def __aenter__(self):
        resp = MagicMock()
        resp.status = self._status
        resp.text = AsyncMock(return_value=self._text)
        return resp

    async def __aexit__(self, exc_type, exc, tb):
        return False


def _session(status: int = 200, text: str | None = None) -> MagicMock:
    if text is None:
        text = (
            '{"access_token":"new-access","refresh_token":"new-refresh",'
            '"expires_in":1800}'
        )
    session = MagicMock()
    session.post = MagicMock(
        side_effect=lambda *a, **kw: _MockResponseCtx(status=status, text=text)
    )
    return session


def _patch_session(session: MagicMock):
    return patch(
        "custom_components.beatify.server.views.async_get_clientsession",
        return_value=session,
    )


class TestCallbackInputChecks:
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "code",
        ["a" * 257, "abc def", "abc<script>", "abc%00", "ä" * 10],
    )
    async def test_malformed_code_is_rejected_without_relay(self, code):
        view = BeatifyAuthCallbackView(_hass())
        session = _session()
        with _patch_session(session):
            resp = await view.get(_request(query={"code": code, "state": "s"}))
        assert resp.status == 302
        assert "auth_error=invalid_code" in resp.headers["Location"]
        session.post.assert_not_called()

    @pytest.mark.asyncio
    async def test_real_ha_code_is_relayed(self):
        view = BeatifyAuthCallbackView(_hass())
        session = _session()
        with _patch_session(session):
            resp = await view.get(_request(query={"code": _HA_CODE, "state": "s"}))
        assert resp.status == 302
        assert "auth_state=s" in resp.headers["Location"]
        assert "auth_error" not in resp.headers["Location"]
        session.post.assert_called_once()


class TestCallbackRateLimit:
    @pytest.mark.asyncio
    async def test_limit_answers_429_before_relay(self):
        view = BeatifyAuthCallbackView(_hass())
        limit = view.RATE_LIMIT_REQUESTS
        session = _session(status=400, text='{"error":"invalid_request"}')
        with _patch_session(session):
            for _ in range(limit):
                resp = await view.get(_request(query={"code": _HA_CODE}))
                assert resp.status == 302
            resp = await view.get(_request(query={"code": _HA_CODE}))
        assert resp.status == 429
        assert int(resp.headers["Retry-After"]) >= 1
        assert session.post.call_count == limit

    @pytest.mark.asyncio
    async def test_limit_is_per_remote_address(self):
        view = BeatifyAuthCallbackView(_hass())
        session = _session()
        with _patch_session(session):
            for _ in range(view.RATE_LIMIT_REQUESTS):
                await view.get(_request(remote="198.51.100.1", query={"code": "c"}))
            blocked = await view.get(
                _request(remote="198.51.100.1", query={"code": "c"})
            )
            other = await view.get(_request(remote="198.51.100.2", query={"code": "c"}))
        assert blocked.status == 429
        assert other.status == 302

    @pytest.mark.asyncio
    async def test_locally_rejected_calls_do_not_use_the_budget(self):
        view = BeatifyAuthCallbackView(_hass())
        session = _session()
        with _patch_session(session):
            for _ in range(view.RATE_LIMIT_REQUESTS * 3):
                await view.get(_request(query={}))
                await view.get(_request(query={"code": "x" * 1000}))
            resp = await view.get(_request(query={"code": _HA_CODE, "state": "s"}))
        assert resp.status == 302
        assert "auth_state=s" in resp.headers["Location"]
        session.post.assert_called_once()

    def test_limit_is_generous_enough_for_a_shared_address(self):
        # Several HA users signing in at once behind one Nabu Casa address.
        assert BeatifyAuthCallbackView.RATE_LIMIT_REQUESTS >= 10


class TestRefreshInputChecks:
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "cookie",
        ["a" * 513, "abc def", 'abc"; drop', "abc\x00", "ü" * 10],
    )
    async def test_malformed_cookie_is_rejected_without_relay(self, cookie):
        view = BeatifyAuthRefreshView(_hass())
        session = _session()
        with _patch_session(session):
            resp = await view.get(_request(refresh_cookie=cookie))
        assert resp.status == 401
        session.post.assert_not_called()
        # The bogus cookie is wiped so the browser stops sending it.
        assert "beatify_refresh" in resp.cookies
        assert resp.cookies["beatify_refresh"]["max-age"] == "0"

    @pytest.mark.asyncio
    async def test_real_ha_refresh_token_is_relayed(self):
        view = BeatifyAuthRefreshView(_hass())
        session = _session()
        with _patch_session(session):
            resp = await view.get(_request(refresh_cookie=_HA_REFRESH))
        assert resp.status == 200
        session.post.assert_called_once()
        assert f"refresh_token={_HA_REFRESH}" in session.post.call_args.kwargs["data"]


class TestRefreshRateLimit:
    @pytest.mark.asyncio
    async def test_limit_answers_429_before_relay(self):
        view = BeatifyAuthRefreshView(_hass())
        limit = view.RATE_LIMIT_REQUESTS
        session = _session()
        with _patch_session(session):
            for _ in range(limit):
                resp = await view.get(_request(refresh_cookie=_HA_REFRESH))
                assert resp.status == 200
            resp = await view.get(_request(refresh_cookie=_HA_REFRESH))
        assert resp.status == 429
        assert int(resp.headers["Retry-After"]) >= 1
        assert session.post.call_count == limit
        # Throttled, not signed out: the refresh cookie is left alone.
        assert "beatify_refresh" not in resp.cookies

    @pytest.mark.asyncio
    async def test_limit_is_per_remote_address(self):
        view = BeatifyAuthRefreshView(_hass())
        session = _session()
        with _patch_session(session):
            for _ in range(view.RATE_LIMIT_REQUESTS):
                await view.get(_request(remote="10.0.0.5", refresh_cookie=_HA_REFRESH))
            blocked = await view.get(
                _request(remote="10.0.0.5", refresh_cookie=_HA_REFRESH)
            )
            other = await view.get(
                _request(remote="10.0.0.6", refresh_cookie=_HA_REFRESH)
            )
        assert blocked.status == 429
        assert other.status == 200

    @pytest.mark.asyncio
    async def test_guests_without_cookie_never_use_the_budget(self):
        # Every guest on player.html behind a shared address hits refresh
        # without a cookie; that must not lock the host out.
        view = BeatifyAuthRefreshView(_hass())
        session = _session()
        with _patch_session(session):
            for _ in range(view.RATE_LIMIT_REQUESTS * 3):
                resp = await view.get(_request())
                assert resp.status == 401
            resp = await view.get(_request(refresh_cookie=_HA_REFRESH))
        assert resp.status == 200
        session.post.assert_called_once()

    def test_limit_is_generous_enough_for_a_shared_address(self):
        assert BeatifyAuthRefreshView.RATE_LIMIT_REQUESTS >= 30
