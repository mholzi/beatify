"""HTTP views for Beatify admin interface.

This module serves as the main entry point for all Beatify views.
It contains HTML-serving views and shared infrastructure, and re-exports
views from sub-modules for backward compatibility.
"""

from __future__ import annotations

import asyncio
import json
import logging
import socket
from ipaddress import ip_address
from pathlib import Path
from time import monotonic
from typing import TYPE_CHECKING
from urllib.parse import urlencode, urlsplit

from aiohttp import ClientError, ClientTimeout, web
from homeassistant.components.http import HomeAssistantView
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.beatify.const import DOMAIN
from custom_components.beatify.game.state import GamePhase
from custom_components.beatify.game.playlist import async_discover_playlists
from custom_components.beatify.server.base import (
    RateLimitMixin,
    _apply_html_lang,
    _get_html,
    _get_version,
    _json_error,
    _read_file,
    async_apply_cache_tokens,
)
from custom_components.beatify.server.companion_auth import is_authorized_http
from custom_components.beatify.server.serializers import (
    build_public_status_response,
    build_status_response,
)
from custom_components.beatify.server.setup_state import (
    async_load_speaker_visibility,
    async_save_speaker_visibility,
    read_setup,
    write_setup,
)
from custom_components.beatify.services.lights import PartyLightsService
from custom_components.beatify.services.browser_player import (
    BrowserTtsService,
    browser_target_players,
    is_browser_target,
)
from custom_components.beatify.services.playback.browser import registry_from_hass
from custom_components.beatify.services.media_player import (
    album_art_signature_is_valid,
    async_get_media_players_with_remap,
)
from custom_components.beatify.services.speaker_shortlist import (
    apply_shortlist,
    sanitize_overrides,
)

# Re-export game views
from custom_components.beatify.server.game_views import (  # noqa: F401
    EndGameView,
    ForceResetView,
    GameStatusView,
    RematchGameView,
    SetSuddenDeathView,
    StartGameplayView,
    UpdateLobbyView,
    StartGameView,
)
from .library_views import (  # noqa: F401 — re-exported for __init__
    LibraryPoolStatusView,
    LibraryPoolBuildView,
    LibraryPoolExportView,
    LibraryPoolRefreshView,
    LibraryPoolBackupView,
    LibraryRecentSongsView,
    LibrarySongCorrectView,
    LibrarySongLookupView,
    LibraryPoolRestoreView,
    LibrarySettingsView,
    LibraryPoolPreviewView,
    LibraryPlaylistResolveView,
    LibraryPlaylistGenerateView,
    LibraryMaPlaylistsView,
    LibraryMaPlaylistCheckView,
)

# Re-export playlist views
from custom_components.beatify.server.playlist_views import (  # noqa: F401
    NextPlaylistsView,
    PlaylistRequestsView,
    SavePlaylistView,
)

# Re-export mix view (#1538 — Smart Playlist Mixer)
from custom_components.beatify.server.mix_views import (  # noqa: F401
    MixPlaylistView,
)

# Re-export stats views
from custom_components.beatify.server.stats_views import (  # noqa: F401
    AnalyticsPageView,
    AnalyticsView,
    DashboardView,
    SongStatsView,
    StatsView,
    UsageView,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# HTML-serving views (kept here -- they are tightly coupled to static assets)
# ---------------------------------------------------------------------------

# Entry-point HTML must never be cached by the browser. Otherwise the `?v=rcN`
# cache-busters on the referenced JS/CSS never get read — the browser serves a
# months-old admin.html from its own cache and the new RC is invisible until
# the user opens a private window. no-cache + no-store + must-revalidate is
# the belt-and-suspenders version; we want revalidation on every navigation.
_NO_CACHE_HEADERS = {
    "Cache-Control": "no-cache, no-store, must-revalidate",
    "Pragma": "no-cache",
    "Expires": "0",
}


def _html_response(text: str) -> web.Response:
    """Return an HTML response that browsers will always revalidate."""
    return web.Response(text=text, content_type="text/html", headers=_NO_CACHE_HEADERS)


class AdminView(HomeAssistantView):
    """Serve the admin page."""

    url = "/beatify/admin"
    name = "beatify:admin"
    # Served unauthenticated on purpose: a browser navigation carries no HA
    # bearer token, so the page itself must load before its JS can run the
    # Home Assistant login flow. The shell embeds no secrets — every admin
    # action and the admin token are obtained over authenticated requests
    # (see ha-auth.js), so an unauthenticated visitor gets an inert page (#998).
    requires_auth = False

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the admin view."""
        self.hass = hass

    async def get(self, request: web.Request) -> web.Response:  # noqa: ARG002
        """Serve the admin HTML page as a static, secret-free shell (#998)."""
        html_path = Path(__file__).parent.parent / "www" / "admin.html"
        html_content = await _get_html(self.hass, html_path)
        if html_content is None:
            _LOGGER.error("Admin page not found: %s", html_path)
            return web.Response(text="Admin page not found", status=500)
        return _html_response(
            _apply_html_lang(
                await async_apply_cache_tokens(self.hass, html_content), self.hass
            )
        )


class LauncherView(HomeAssistantView):
    """Serve the launcher page for HA sidebar (opens admin in new tab)."""

    url = "/beatify/launcher"
    name = "beatify:launcher"
    requires_auth = False

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the launcher view."""
        self.hass = hass

    async def get(self, request: web.Request) -> web.Response:  # noqa: ARG002
        """Serve the launcher HTML page."""
        html_path = Path(__file__).parent.parent / "www" / "launcher.html"
        html_content = await _get_html(self.hass, html_path)
        if html_content is None:
            _LOGGER.error("Launcher page not found: %s", html_path)
            return web.Response(text="Launcher page not found", status=500)
        return _html_response(
            _apply_html_lang(
                await async_apply_cache_tokens(self.hass, html_content), self.hass
            )
        )


class PlayerView(HomeAssistantView):
    """Serve the player page."""

    url = "/beatify/play"
    name = "beatify:play"
    requires_auth = False  # Frictionless access per PRD

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the player view."""
        self.hass = hass

    async def get(self, request: web.Request) -> web.Response:  # noqa: ARG002
        """Serve the player HTML page."""
        html_path = Path(__file__).parent.parent / "www" / "player.html"
        html_content = await _get_html(self.hass, html_path)
        if html_content is None:
            _LOGGER.error("Player page not found: %s", html_path)
            return web.Response(text="Player page not found", status=500)
        return _html_response(
            _apply_html_lang(
                await async_apply_cache_tokens(self.hass, html_content), self.hass
            )
        )


# ---------------------------------------------------------------------------
# Auth flow (rc15+) — server-side OAuth, no browser POSTs
# ---------------------------------------------------------------------------
#
# Safari 18 (macOS Sequoia / iOS 18) silently refuses certain same-origin
# POSTs from the OAuth-callback page state — fetch (FormData and
# urlencoded), XHR, both /auth/token and /beatify/auth/exchange. Three
# RCs of frontend transport workarounds (rc11–rc14) failed because the
# browser was never the right layer to fix this. Chrome and other
# engines are unaffected.
#
# Solution: the browser only does GETs and redirects. The OAuth code
# exchange and refresh both run server-side, with tokens delivered via
# cookies. ``BeatifyAuthCallbackView`` is the new ``redirect_uri`` for
# ``/auth/authorize``; it exchanges the code over loopback HTTP and sets
# two cookies (JS-readable ``beatify_access`` + HttpOnly
# ``beatify_refresh``) before redirecting back to /beatify/admin.
# ``BeatifyAuthRefreshView`` handles silent refreshes the same way, via
# fetch-GET, so the frontend never needs to POST.
#
# Cookies: Path=/beatify (so they only ride along on Beatify requests),
# SameSite=Lax (enough for the same-origin OAuth redirect + fetch GET
# flows; tighter Strict would break the post-login redirect), and
# Secure when the page was loaded over HTTPS (so Nabu Casa users get
# the cookie-security upgrade for free, and LAN HTTP users still work).


_ACCESS_COOKIE = "beatify_access"
_REFRESH_COOKIE = "beatify_refresh"

# Belt + suspenders: HA access tokens are short (~30 min by default), but
# refresh tokens are long-lived. 30 days lines up with HA's own refresh-
# token rotation window and means a user who hits the admin once a month
# never has to re-do the full OAuth dance.
#
# #1932: this is 30 days of INACTIVITY, not 30 days of existence. The
# callback sets the cookie and every successful /beatify/auth/refresh
# re-issues it with a fresh Max-Age, so the clock restarts on each use.
# Before that, the cookie died 30 days after the FIRST login no matter how
# often the user came back — which is the opposite of what the paragraph
# above promises, and put every install on a 30-day fuse back through the
# full OAuth round trip.
_REFRESH_COOKIE_MAX_AGE = 30 * 24 * 60 * 60


def _ssl_kwargs(hass: HomeAssistant) -> dict:
    """Build aiohttp ssl kwargs for the loopback /auth/token call.

    HA on HTTPS still listens on localhost only with its own cert. We
    don't verify (the cert almost certainly doesn't SAN 127.0.0.1) —
    no security loss because the call never leaves the process.
    """
    if getattr(hass.http, "ssl_certificate", None):
        return {"ssl": False}
    return {}


def _loopback_url(hass: HomeAssistant) -> str:
    """Compose the loopback URL for HA's own /auth/token."""
    scheme = "https" if getattr(hass.http, "ssl_certificate", None) else "http"
    return f"{scheme}://127.0.0.1:{hass.http.server_port}/auth/token"


def _origin_from_request(request: web.Request) -> str:
    """Return the scheme+host the browser sees, for client_id/redirect_uri.

    The browser sent ``/auth/authorize`` with client_id and redirect_uri
    derived from ``window.location.origin``; the exchange request must
    use byte-identical values (per RFC 6749 §4.1.3). Reconstruct from
    Forwarded headers when present (Nabu Casa terminates TLS upstream
    and proxies plain HTTP to HA, so request.scheme alone says "http").
    """
    forwarded_proto = request.headers.get("X-Forwarded-Proto")
    scheme = forwarded_proto or request.scheme
    return f"{scheme}://{_host_from_request(request)}"


def _host_from_request(request: web.Request) -> str:
    """Return the host[:port] the browser sees (the netloc of client_id)."""
    forwarded_host = request.headers.get("X-Forwarded-Host") or request.headers.get(
        "Host"
    )
    return forwarded_host or request.host


def _is_secure_origin(request: web.Request) -> bool:
    """True if the browser loaded the page over HTTPS — drives cookie Secure."""
    forwarded_proto = request.headers.get("X-Forwarded-Proto")
    if forwarded_proto:
        return forwarded_proto.lower() == "https"
    return request.scheme == "https"


def _set_session_cookies(
    response: web.Response,
    request: web.Request,
    *,
    refresh_token: str | None,
) -> None:
    """Set the HttpOnly refresh cookie onto an outgoing response.

    #1369: the HA access token is NEVER written to a cookie. A JS-readable
    ``beatify_access`` cookie would let any XSS on a /beatify page exfiltrate
    a token that authorizes the whole HA REST + WebSocket API. The access
    token is instead returned only in the refresh endpoint's JSON body, where
    the frontend (ha-auth.js) holds it in a module-scoped variable for the
    page's lifetime and re-bootstraps it from this HttpOnly refresh cookie on
    every page load. The callback view sets only the refresh cookie; the
    frontend's first ``GET /beatify/auth/refresh`` then mints the access token.
    """
    secure = _is_secure_origin(request)
    # Defensive: wipe any legacy JS-readable access cookie an upgraded client
    # still carries, so a real HA token can't linger in document.cookie.
    response.del_cookie(_ACCESS_COOKIE, path="/beatify")
    if refresh_token is not None:
        response.set_cookie(
            _REFRESH_COOKIE,
            refresh_token,
            path="/beatify",
            max_age=_REFRESH_COOKIE_MAX_AGE,
            samesite="Lax",
            secure=secure,
            httponly=True,  # JS cannot read; only ever sent to refresh view
        )


def _clear_session_cookies(response: web.Response) -> None:
    """Wipe both cookies — call on refresh failure or explicit logout."""
    response.del_cookie(_ACCESS_COOKIE, path="/beatify")
    response.del_cookie(_REFRESH_COOKIE, path="/beatify")


async def _exchange_with_ha(
    hass: HomeAssistant, body: str, *, host: str
) -> tuple[int, dict | None, str]:
    """POST the urlencoded body to HA's loopback /auth/token.

    ``host`` is the host[:port] the browser used, i.e. the netloc of the
    ``client_id`` in ``body``. It goes out as the ``Host`` header (#3512):
    HA's IndieAuth check only accepts a client_id on a non-private IP
    (Tailscale 100.64/10, IPv6 GUA, public LAN ranges) when it equals the
    netloc the token request was made to. Over loopback that netloc would be
    ``127.0.0.1:<port>``, so every such exchange failed with "Invalid client
    id" and the admin page looped on the login screen. The header only
    restores what the browser itself sent; the code stays bound to its
    client_id, so HA's validation is unchanged.

    Returns ``(status, parsed_json_or_None, raw_text)``. ``parsed_json``
    is None when HA returned non-JSON (HTTP error pages, mostly), which
    callers should treat as an exchange failure.
    """
    session = async_get_clientsession(hass)
    try:
        async with session.post(
            _loopback_url(hass),
            data=body,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Host": host,
            },
            timeout=ClientTimeout(total=10),
            **_ssl_kwargs(hass),
        ) as resp:
            text = await resp.text()
            try:
                parsed = json.loads(text)
            except ValueError:
                parsed = None
            return resp.status, parsed, text
    except (ClientError, asyncio.TimeoutError) as err:
        _LOGGER.error("Loopback /auth/token call failed: %s", err)
        return 502, None, str(err)


# #4264: both auth views are unauthenticated and relay to HA's /auth/token
# over loopback, where HA attributes every failed attempt to 127.0.0.1 (and,
# with ``http.login_attempts_threshold`` set, can ban loopback for every
# Beatify login). So obviously bogus input is rejected here without a relay,
# and each relayed call is counted against the caller's remote address.
#
# HA mints authorization codes as ``uuid4().hex`` (32 hex chars) and refresh
# tokens as ``token_hex(64)`` (128 hex chars). The checks below are much
# looser than that (URL-safe characters, generous length caps) so a future HA
# format change cannot lock anyone out; they only stop junk and oversized
# values from reaching HA.
_AUTH_CODE_MAX_LEN = 256
_REFRESH_TOKEN_MAX_LEN = 512
_AUTH_TOKEN_CHARS = frozenset(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~"
)


def _is_plausible_auth_token(value: str, *, max_len: int) -> bool:
    """True if ``value`` could be an HA auth code / refresh token."""
    return 0 < len(value) <= max_len and all(c in _AUTH_TOKEN_CHARS for c in value)


def _rate_limit_key(request: web.Request) -> str:
    """Bucket key for the auth views: the remote address the request came from.

    Behind Nabu Casa or a reverse proxy every client shares this address,
    which is why the limits on the auth views are sized for a whole household
    behind one address rather than for a single browser.
    """
    return request.remote or "unknown"


class BeatifyAuthCallbackView(RateLimitMixin, HomeAssistantView):
    """OAuth ``redirect_uri`` target — server-side code exchange.

    Replaces the rc11–rc14 frontend POST exchange path. The browser
    arrives here via ``/auth/authorize``'s redirect, hands us ``?code=``
    and ``?state=``; we exchange the code over loopback HTTP and set
    the two session cookies before redirecting to /beatify/admin (with
    state echoed so the frontend can CSRF-validate against its
    sessionStorage entry on the next load).

    Failures redirect to /beatify/admin?auth_error=<reason> so the
    frontend can surface a clean message instead of a silent loop.
    """

    url = "/beatify/auth/callback"
    name = "beatify:auth_callback"
    requires_auth = False  # this *is* the auth entry point

    # #4264: a real sign-in hits this view once (the redirect back from
    # /auth/authorize). 20 relayed exchanges per minute per remote address
    # leaves room for several HA users signing in at once through one Nabu
    # Casa / proxy address, and still stops a script from hammering HA's
    # token endpoint from loopback.
    RATE_LIMIT_REQUESTS = 20
    RATE_LIMIT_WINDOW = 60  # seconds

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the callback view."""
        self.hass = hass
        self._init_rate_limits()

    def _redirect_to_admin(
        self,
        request: web.Request,
        *,
        state: str | None = None,
        error: str | None = None,
    ) -> web.Response:
        """Build the post-exchange redirect back to the admin page."""
        params: list[tuple[str, str]] = []
        if state:
            params.append(("auth_state", state))
        if error:
            params.append(("auth_error", error))
        suffix = ("?" + urlencode(params)) if params else ""
        return web.HTTPFound(f"/beatify/admin{suffix}")

    async def get(self, request: web.Request) -> web.Response:
        """Handle the OAuth code redirect from HA."""
        code = request.query.get("code")
        state = request.query.get("state", "")
        if not code:
            return self._redirect_to_admin(request, error="missing_code")
        if not _is_plausible_auth_token(code, max_len=_AUTH_CODE_MAX_LEN):
            # #4264: junk never reaches HA's /auth/token.
            return self._redirect_to_admin(request, error="invalid_code")

        # #4264: counted only once the request would be relayed, so a bare
        # or malformed hit cannot use up a shared address's budget.
        client_key = _rate_limit_key(request)
        if not self._check_rate_limit(client_key):
            _LOGGER.warning("Auth callback rate limit hit for %s", client_key)
            return web.Response(
                status=429,
                text="Too many sign-in attempts. Please wait a minute and try again.",
                headers={
                    "Retry-After": str(self._retry_after(client_key)),
                    "Cache-Control": "no-store",
                },
            )

        origin = _origin_from_request(request)
        # rc18: ha-auth.js's redirect_uri is /beatify/auth/callback again
        # (rc15 architecture restored — the rc16 detour was unnecessary
        # once the rc17 launcher started opening Beatify in external
        # Safari via target="_blank", so HA Companion's interception of
        # /auth/authorize is no longer a concern). client_id and
        # redirect_uri MUST match what ha-auth.js sent to /auth/authorize
        # per RFC 6749 §4.1.3.
        body = urlencode(
            {
                "grant_type": "authorization_code",
                "code": code,
                "client_id": f"{origin}/beatify/",
                "redirect_uri": f"{origin}/beatify/auth/callback",
            }
        )

        status, parsed, raw = await _exchange_with_ha(
            self.hass, body, host=_host_from_request(request)
        )
        if status != 200 or not parsed or not parsed.get("access_token"):
            _LOGGER.warning(
                "OAuth code exchange failed (status=%s body=%s)", status, raw[:200]
            )
            return self._redirect_to_admin(request, error="exchange_failed")

        response = self._redirect_to_admin(request, state=state)
        # #1369: only the HttpOnly refresh cookie is set here. The frontend
        # mints its in-memory access token via GET /beatify/auth/refresh on
        # the post-callback page load.
        _set_session_cookies(
            response,
            request,
            refresh_token=parsed.get("refresh_token"),
        )
        return response


class BeatifyAuthRefreshView(RateLimitMixin, HomeAssistantView):
    """Silent refresh endpoint — keeps the frontend off ``/auth/token``.

    Reads the HttpOnly ``beatify_refresh`` cookie, posts the refresh
    grant to HA over loopback, and returns JSON with the fresh access
    token so ha-auth.js can populate its in-memory cache (#1369: the
    access token is never written to a cookie). On refresh failure both
    cookies are wiped — the
    frontend then redirects to ``/auth/authorize`` for a full re-login.
    """

    url = "/beatify/auth/refresh"
    name = "beatify:auth_refresh"
    requires_auth = False

    # #4264: a signed-in page calls this once on load and again when its
    # access token is about to expire (~30 min); ha-auth.js coalesces
    # concurrent calls. Requests without a refresh cookie (every guest on
    # player.html) are answered locally and never counted. 60 relayed
    # refreshes per minute per remote address covers a host with admin, TV
    # and phone pages open behind one Nabu Casa / proxy address, reloading
    # freely, while still capping a loop of bogus cookies.
    RATE_LIMIT_REQUESTS = 60
    RATE_LIMIT_WINDOW = 60  # seconds

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the refresh view."""
        self.hass = hass
        self._init_rate_limits()

    async def get(self, request: web.Request) -> web.Response:
        """Refresh the access token using the HttpOnly refresh cookie."""
        refresh_token = request.cookies.get(_REFRESH_COOKIE)
        if not refresh_token:
            response = web.json_response({"error": "no_refresh_token"}, status=401)
            _clear_session_cookies(response)
            return response
        if not _is_plausible_auth_token(refresh_token, max_len=_REFRESH_TOKEN_MAX_LEN):
            # #4264: a cookie HA could never have issued is cleared locally
            # instead of being relayed to /auth/token.
            response = web.json_response({"error": "invalid_refresh_token"}, status=401)
            _clear_session_cookies(response)
            return response

        # #4264: counted only once the request would be relayed. The cookie
        # is kept on a 429; the session is still valid, just throttled.
        client_key = _rate_limit_key(request)
        if not self._check_rate_limit(client_key):
            _LOGGER.warning("Auth refresh rate limit hit for %s", client_key)
            response = _json_error("Too many requests", 429, code="RATE_LIMITED")
            response.headers["Retry-After"] = str(self._retry_after(client_key))
            response.headers["Cache-Control"] = "no-store"
            return response

        origin = _origin_from_request(request)
        body = urlencode(
            {
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": f"{origin}/beatify/",
            }
        )
        status, parsed, raw = await _exchange_with_ha(
            self.hass, body, host=_host_from_request(request)
        )
        if status != 200 or not parsed or not parsed.get("access_token"):
            _LOGGER.info("Refresh failed (status=%s) — clearing session", status)
            response = web.json_response(
                {"error": "refresh_failed", "ha_status": status}, status=401
            )
            _clear_session_cookies(response)
            return response

        # #1369: the fresh access token is returned ONLY in the JSON body —
        # the frontend caches it in memory, never in a cookie.
        response = web.json_response(
            {
                "access_token": parsed["access_token"],
                "expires_in": parsed.get("expires_in", 1800),
            },
            headers={"Cache-Control": "no-store"},
        )
        _set_session_cookies(
            response,
            request,
            # #1932: roll the refresh cookie. HA's refresh-token grant does not
            # mint a new refresh_token, so this re-issues the SAME value the
            # request arrived with — the point is the fresh Max-Age. Without it
            # the cookie expired 30 days after the first login however active
            # the user was, and the next page load fell all the way back to the
            # /auth/authorize round trip.
            refresh_token=refresh_token,
        )
        return response


class SwJsView(HomeAssistantView):
    """Serve sw.js from /beatify/sw.js so the SW can claim /beatify/ scope (#780).

    The file on disk lives under www/ and is also reachable via /beatify/static/sw.js,
    but browsers limit a service worker's max scope to its own path. Registering
    /beatify/static/sw.js can only control /beatify/static/..., which defeats the
    purpose. Serving the same bytes at /beatify/sw.js lets the wider /beatify/
    scope register cleanly without needing a Service-Worker-Allowed header dance.
    """

    url = "/beatify/sw.js"
    name = "beatify:sw"
    requires_auth = False  # Must load unauthenticated on first admin/player visit

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the sw.js view."""
        self.hass = hass

    async def get(self, request: web.Request) -> web.Response:  # noqa: ARG002
        """Serve the service worker script."""
        sw_path = Path(__file__).parent.parent / "www" / "sw.js"
        try:
            content = await self.hass.async_add_executor_job(_read_file, sw_path)
        except OSError:
            _LOGGER.error("Service worker script not found: %s", sw_path)
            return web.Response(text="Service worker not found", status=500)
        # Must be served as JS. No-cache so CACHE_VERSION bumps propagate without
        # waiting for HTTP cache to expire on the SW bootstrap itself. Tokens
        # ({{ASSET_VER}}) are substituted at serve time (#1266).
        return web.Response(
            text=await async_apply_cache_tokens(self.hass, content),
            content_type="application/javascript",
            headers=_NO_CACHE_HEADERS,
        )


# ---------------------------------------------------------------------------
# API views (kept here -- lightweight and closely tied to core status)
# ---------------------------------------------------------------------------


class StatusView(RateLimitMixin, HomeAssistantView):
    """API endpoint for admin page status.

    ``requires_auth`` is False so the Companion path keeps working (#1131);
    the check runs in the handler instead. A caller that passes
    :func:`is_authorized_http` (the admin screen, the wizard and the playlist
    hub all send the HA token through ``BeatifyAuth.fetch``) gets the full
    payload. Anyone else gets :func:`build_public_status_response`, is held to
    ``RATE_LIMIT_REQUESTS`` per minute, and is served from a short cache.
    """

    url = "/beatify/api/status"
    name = "beatify:api:status"
    requires_auth = False

    RATE_LIMIT_REQUESTS = 30
    RATE_LIMIT_WINDOW = 60  # seconds
    PUBLIC_CACHE_TTL = 5.0  # seconds

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the status view."""
        self.hass = hass
        self._init_rate_limits()
        self._public_cache: dict | None = None
        self._public_cache_at: float = 0.0

    async def _public_status(self) -> dict:
        """Return the reduced payload, rebuilt at most every few seconds."""
        now = monotonic()
        if (
            self._public_cache is not None
            and now - self._public_cache_at < self.PUBLIC_CACHE_TTL
        ):
            return self._public_cache
        playlists = await async_discover_playlists(self.hass)
        saved_setup = await self.hass.async_add_executor_job(read_setup, self.hass)
        self._public_cache = build_public_status_response(
            version=_get_version(self.hass),
            playlists=playlists,
            saved_setup=saved_setup,
        )
        self._public_cache_at = now
        return self._public_cache

    async def get(self, request: web.Request) -> web.Response:
        """Return current status as JSON."""
        if not is_authorized_http(request, self.hass):
            # The bucket is keyed on the remote address (request.remote), so
            # every client behind one reverse proxy or a local forwarder
            # (e.g. 127.0.0.1) shares a single bucket. Authorized calls are
            # not limited at all.
            client_ip = request.remote or "unknown"
            if not self._check_rate_limit(client_ip):
                response = _json_error("Too many requests", 429, code="RATE_LIMITED")
                response.headers["Retry-After"] = str(self._retry_after(client_ip))
                return response
            return web.json_response(await self._public_status())

        # Fetch media players fresh (not cached) - Story 8-2.
        # #1704: the player list and the native→MA twin remap (#1627: lets the
        # admin frontend heal a stale saved selection pointing at a now-hidden
        # native twin) come from a SINGLE entity-registry walk instead of two
        # back-to-back walks (async_get_media_players +
        # async_get_native_twin_remap), via the #1739 combined helper.
        (
            media_players,
            media_player_twin_remap,
        ) = await async_get_media_players_with_remap(self.hass)
        # The two browser targets (TV screen, this phone) ride the same list,
        # so the admin and the wizard select and save them like a speaker.
        media_players = [
            *media_players,
            *browser_target_players(registry_from_hass(self.hass)),
        ]

        # Discover playlists (#1704: memoised — reuses the parsed corpus unless a
        # file changed on disk; the heavy json.loads/validate/count now runs in
        # the executor, not on the event loop, on every /api/status request).
        # #2716: the result is no longer written back to hass.data[DOMAIN].
        # Nothing read that copy — it was rewritten on every request and then
        # ignored, including by build_status_response below, which takes the
        # list as a parameter.
        playlists = await async_discover_playlists(self.hass)

        # #1663: server-side "setup complete" flag + saved picks so a configured
        # instance stays configured on a new device/browser. Disk read offloaded
        # to the executor (blocking I/O off the event loop).
        saved_setup = await self.hass.async_add_executor_job(read_setup, self.hass)

        # #3537: which speakers Step 1 shows on its own. Duplicates of a Music
        # Assistant player are left off, the admin's own choice wins over that,
        # and the saved speaker is always on the short list.
        media_players = await async_shortlist_players(
            self.hass, media_players, saved_setup
        )

        # Only authorized callers reach this point, so the admin screen gets
        # the round's answers (#2332) along with the rest of the payload.
        status = build_status_response(
            self.hass,
            version=_get_version(self.hass),
            media_players=media_players,
            playlists=playlists,
            media_player_twin_remap=media_player_twin_remap,
            saved_setup=saved_setup,
        )

        return web.json_response(status)


async def async_shortlist_players(
    hass: HomeAssistant,
    media_players: list[dict],
    saved_setup: dict | None,
) -> list[dict]:
    """Add the Step 1 short-list fields to the status player list (#3537)."""
    try:
        overrides = await async_load_speaker_visibility(hass)
    except Exception:  # noqa: BLE001 - a broken store must not break status
        _LOGGER.warning("Failed to load the speaker visibility settings")
        overrides = {}
    duplicates = {
        p["entity_id"]: p["duplicate_of"]
        for p in media_players
        if isinstance(p.get("duplicate_of"), str)
    }
    pinned = [saved_setup.get("last_player")] if isinstance(saved_setup, dict) else []
    return apply_shortlist(media_players, duplicates, overrides, pinned)


class SpeakerVisibilityView(HomeAssistantView):
    """The admin's choice of speakers Step 1 shows on its own (#3537).

    GET returns ``{"shown": [...], "hidden": [...]}``; POST replaces it. Both
    sit behind the same admin auth as every other host setting
    (:func:`is_authorized_http`, which also admits the Companion app). Guests
    never write it: ``/api/status`` only reads it.
    """

    url = "/beatify/api/speaker-visibility"
    name = "beatify:api:speaker-visibility"
    requires_auth = False  # auth handled in-handler so Companion path works (#1131)

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the view."""
        self.hass = hass

    async def get(self, request: web.Request) -> web.Response:
        """Return the stored choice."""
        if not is_authorized_http(request, self.hass):
            return _json_error("Unauthorized", 401, code="UNAUTHORIZED")
        stored = await async_load_speaker_visibility(self.hass)
        return web.json_response(sanitize_overrides(stored))

    async def post(self, request: web.Request) -> web.Response:
        """Replace the stored choice with the posted one."""
        if not is_authorized_http(request, self.hass):
            return _json_error("Unauthorized", 401, code="UNAUTHORIZED")
        try:
            body = await request.json()
        except (json.JSONDecodeError, ValueError):
            return _json_error("Invalid JSON", 400, code="INVALID_REQUEST")
        if not isinstance(body, dict):
            return _json_error(
                "Invalid speaker visibility payload", 400, code="INVALID_REQUEST"
            )
        overrides = sanitize_overrides(body)
        await async_save_speaker_visibility(self.hass, overrides)
        return web.json_response({"ok": True, **overrides})


class BrowserTargetsView(HomeAssistantView):
    """Whether a TV page is open to play the 30-second previews.

    The wizard and the admin poll this while the "TV screen" row says it is
    not connected, so the row turns to "connected" the moment the TV page is
    opened — without re-reading the whole ``/api/status``. Unauthenticated
    like that endpoint: it says "a TV page is open", nothing else.
    """

    url = "/beatify/api/browser-targets"
    name = "beatify:api:browser-targets"
    requires_auth = False

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the view."""
        self.hass = hass

    async def get(self, request: web.Request) -> web.Response:  # noqa: ARG002
        """Return ``{"tv": bool, "phone": bool}``."""
        registry = registry_from_hass(self.hass)
        status = registry.status() if registry is not None else {}
        return web.json_response(
            {"tv": bool(status.get("tv")), "phone": bool(status.get("phone"))}
        )


class CapabilitiesView(HomeAssistantView):
    """Advertise which HA capabilities Beatify can light up in the wizard."""

    url = "/beatify/api/capabilities"
    name = "beatify:api:capabilities"
    # requires_auth=False + in-handler check so HA Android Companion (which
    # can't reliably attach a Bearer token, see companion_auth.py) is still
    # served while desktop browsers without a valid token are still rejected.
    requires_auth = False

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the capabilities view."""
        self.hass = hass

    async def get(self, request: web.Request) -> web.Response:
        """Return flags the wizard's Step 4 uses to gate toggles."""
        if not is_authorized_http(request, self.hass):
            return _json_error("Unauthorized", 401, code="UNAUTHORIZED")
        light_count = len(self.hass.states.async_all("light"))
        tts_services = self.hass.services.async_services().get("tts", {})
        return web.json_response(
            {
                "has_lights": light_count > 0,
                "light_count": light_count,
                "has_tts": bool(tts_services),
                "tts_service_count": len(tts_services),
            }
        )


class SetupView(HomeAssistantView):
    """Persist the host's "setup complete" blob server-side (#1663).

    The first-run wizard stores the host's picks in ``localStorage`` only, so a
    configured instance looks unconfigured on a new device. The admin frontend
    POSTs its setup blob here after the wizard finishes / a game starts; the
    blob is stored verbatim and surfaced back via ``/beatify/api/status``
    (``setup_complete`` + ``saved_setup``) so any device can re-hydrate it.
    """

    url = "/beatify/api/setup"
    name = "beatify:api:setup"
    # requires_auth=False + in-handler check, matching CapabilitiesView so the
    # HA Companion app (which can't reliably attach a Bearer token) still works.
    requires_auth = False

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the setup view."""
        self.hass = hass

    async def post(self, request: web.Request) -> web.Response:
        """Persist the setup blob sent by the admin frontend."""
        if not is_authorized_http(request, self.hass):
            return _json_error("Unauthorized", 401, code="UNAUTHORIZED")
        try:
            body = await request.json()
        except (json.JSONDecodeError, ValueError):
            return _json_error("Invalid JSON", 400, code="INVALID_REQUEST")
        if not isinstance(body, dict):
            return _json_error("Invalid setup payload", 400, code="INVALID_REQUEST")

        # Store only the two keys the frontend re-hydrates. Everything is opaque
        # to the server — it never parses the client-side settings schema.
        blob = {
            "last_player": body.get("last_player"),
            "game_settings": body.get("game_settings"),
        }
        try:
            await self.hass.async_add_executor_job(write_setup, self.hass, blob)
        except OSError:
            return _json_error(
                "Failed to persist setup", 500, code="SETUP_WRITE_FAILED"
            )
        return web.json_response({"ok": True})


class LightsView(HomeAssistantView):
    """API endpoint for available light entities (#331)."""

    url = "/beatify/api/lights"
    name = "beatify:api:lights"
    requires_auth = False  # auth handled in-handler so Companion path works (#1131)

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the lights view."""
        self.hass = hass

    async def get(self, request: web.Request) -> web.Response:
        """Return available light entities with capabilities."""
        if not is_authorized_http(request, self.hass):
            return _json_error("Unauthorized", 401, code="UNAUTHORIZED")
        lights = []
        for state in self.hass.states.async_all("light"):
            # Hide unreachable lights — an "unavailable" entity can't be
            # controlled by anyone, so listing it only invites dead selections
            # that silently do nothing during the game.
            if state.state == "unavailable":
                continue
            color_modes = state.attributes.get("supported_color_modes", [])
            if any(m in color_modes for m in ("rgb", "rgbw", "rgbww", "hs", "xy")):
                capability = "rgb"
            elif "color_temp" in color_modes:
                capability = "ct"
            elif "brightness" in color_modes:
                capability = "dim"
            else:
                capability = "onoff"

            lights.append(
                {
                    "entity_id": state.entity_id,
                    "friendly_name": state.attributes.get(
                        "friendly_name", state.entity_id
                    ),
                    "state": state.state,
                    "capability": capability,
                    "supported_color_modes": color_modes,
                }
            )

        return web.json_response({"lights": lights})


class TtsEntitiesView(HomeAssistantView):
    """API endpoint for available TTS entities (#1073).

    Backs the dropdown picker that replaced the legacy free-text
    ``tts.*`` entity_id field in the admin TTS panel and the setup
    wizard's voice-announcements card. Listing real entities removes
    the typo class that was the most common TTS setup failure.
    """

    url = "/beatify/api/tts-entities"
    name = "beatify:api:tts-entities"
    requires_auth = False  # auth handled in-handler so Companion path works (#1131)

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the TTS entities view."""
        self.hass = hass

    async def get(self, request: web.Request) -> web.Response:
        """Return registered TTS entities sorted by friendly name."""
        if not is_authorized_http(request, self.hass):
            return _json_error("Unauthorized", 401, code="UNAUTHORIZED")
        entities = [
            {
                "entity_id": state.entity_id,
                "friendly_name": state.attributes.get("friendly_name", state.entity_id),
            }
            for state in self.hass.states.async_all("tts")
        ]
        entities.sort(key=lambda e: e["friendly_name"].lower())
        return web.json_response({"entities": entities})


# Error bodies for the album-art proxy, so the shared fetch can report a
# status to every waiting client and each one renders the same page (#2709).
_ALBUM_ART_ERRORS: dict[int, str] = {
    403: "forbidden",
    413: "image too large",
    415: "not an image",
    502: "upstream fetch failed",
}


class AlbumArtView(HomeAssistantView):
    """Same-origin proxy for media-player album art (#933).

    Music Assistant exposes ``entity_picture`` as an absolute URL on the MA
    server's LAN address (e.g. ``http://192.168.x.x:8095/imageproxy?...``). A
    player who joined via the nabu.casa remote URL is on a public origin, so
    the browser's Private Network Access policy blocks the LAN request and
    album art never loads. This view re-fetches the image server-side — HA can
    reach the LAN — and re-serves it same-origin under ``/beatify/api/albumart``.
    """

    url = "/beatify/api/albumart"
    name = "beatify:api:albumart"
    requires_auth = False  # player browsers are unauthenticated

    # Cap the re-served image so a hostile/huge upstream can't exhaust memory.
    _MAX_BYTES = 5 * 1024 * 1024

    # How long a fetched cover stays servable from memory (#2709). Everyone in
    # the room asks for the same cover within one round, so this only has to
    # outlive a round; the next round brings a different signed URL anyway.
    _CACHE_TTL = 300.0

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the album-art proxy view."""
        self.hass = hass
        # Single-entry cache (#2709): only the current round's cover is ever
        # asked for, so a second entry would be dead weight and a second copy
        # of up to 5 MB. A new cover evicts the old one.
        self._cached_url: str | None = None
        self._cached_body: bytes = b""
        self._cached_type: str = ""
        self._cached_at: float = 0.0
        # In-flight fetches, keyed by signed URL. Twenty phones asking at the
        # same instant join the one fetch already running instead of starting
        # twenty of their own.
        self._inflight: dict[str, asyncio.Task] = {}

    async def get(self, request: web.Request) -> web.Response:
        """Fetch the upstream image and re-serve it same-origin (#933, hardened #1356).

        The endpoint is unauthenticated (player browsers have no token), so it
        must not be usable as a server-side request forge. Defences:

        * **HMAC signature** — only URLs the integration itself produced (via
          ``proxy_album_art``) carry a valid ``sig``; everything else is 403.
          This is the primary SSRF guard.
        * **Host allow-list** — loopback, link-local (incl. the
          ``169.254.169.254`` cloud-metadata endpoint), multicast and reserved
          ranges are refused. RFC1918 private addresses stay allowed because
          that is exactly where the Music Assistant LAN server lives (#933).
        * **No redirects**, a **read-size cap** and an **``image/*``
          content-type check** so the proxy can only ever return a bounded image.

        Everyone in the room wants the same picture at the same moment, so the
        fetch is shared (#2709): a server-side single-entry cache keyed by the
        signed URL, plus in-flight coalescing so twenty phones asking at once
        become one upstream request. ``Cache-Control`` alone helped only a
        browser that had already seen the image — useless in round one of a
        party where every phone is new.
        """
        raw_url = request.query.get("url", "")
        signature = request.query.get("sig", "")
        if not raw_url.startswith(("http://", "https://")):
            return web.Response(status=400, text="invalid url")
        if not album_art_signature_is_valid(raw_url, signature):
            _LOGGER.warning("Album-art proxy rejected an unsigned/forged URL")
            return web.Response(status=403, text="forbidden")

        # Only past the signature gate — the cache must never be a way to read
        # bytes without presenting a signature the integration itself issued.
        cached = self._cache_get(raw_url)
        if cached is not None:
            return self._image_response(*cached)

        task = self._inflight.get(raw_url)
        if task is None:
            task = asyncio.create_task(self._fetch(raw_url))
            self._inflight[raw_url] = task
            task.add_done_callback(lambda _t: self._inflight.pop(raw_url, None))

        # shield(): a guest closing their browser cancels their handler, and
        # that must not cancel the fetch the other twenty are waiting on.
        try:
            status, body, content_type = await asyncio.shield(task)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 — a failed share is still just a 502
            _LOGGER.warning("Album-art proxy fetch failed")
            return web.Response(status=502, text="upstream fetch failed")

        if status != 200:
            return web.Response(status=status, text=_ALBUM_ART_ERRORS[status])
        return self._image_response(body, content_type)

    def _cache_get(self, raw_url: str) -> tuple[bytes, str] | None:
        """Return the cached image for ``raw_url`` while it is still fresh."""
        if self._cached_url != raw_url or not self._cached_body:
            return None
        if monotonic() - self._cached_at > self._CACHE_TTL:
            return None
        return self._cached_body, self._cached_type

    def _cache_put(self, raw_url: str, body: bytes, content_type: str) -> None:
        """Store one image, evicting whatever the previous round left behind."""
        self._cached_url = raw_url
        self._cached_body = body
        self._cached_type = content_type
        self._cached_at = monotonic()

    @staticmethod
    def _image_response(body: bytes, content_type: str) -> web.Response:
        """Re-serve an image same-origin."""
        return web.Response(
            body=body,
            content_type=content_type,
            headers={"Cache-Control": "public, max-age=86400"},
        )

    async def _fetch(self, raw_url: str) -> tuple[int, bytes, str]:
        """Fetch one image upstream, for every client waiting on it (#2709).

        Returns ``(status, body, content_type)``; on anything but 200 the body
        is empty and the caller turns the status into the matching error page.
        Only a successful fetch is cached — a transient 502 must not stick
        around for the rest of the TTL.
        """
        host = urlsplit(raw_url).hostname
        if not host or not await self._host_is_allowed(host):
            _LOGGER.warning("Album-art proxy refused a disallowed host")
            return 403, b"", ""

        session = async_get_clientsession(self.hass)
        try:
            async with session.get(
                raw_url,
                timeout=ClientTimeout(total=10),
                allow_redirects=False,
            ) as resp:
                if resp.status != 200:
                    return 502, b"", ""
                content_type = resp.headers.get("Content-Type", "")
                if not content_type.startswith("image/"):
                    return 415, b"", ""
                declared = resp.headers.get("Content-Length")
                if declared is not None and declared.isdigit():
                    if int(declared) > self._MAX_BYTES:
                        return 413, b"", ""
                body = bytearray()
                async for chunk in resp.content.iter_chunked(65536):
                    body += chunk
                    if len(body) > self._MAX_BYTES:
                        return 413, b"", ""
        except (ClientError, asyncio.TimeoutError):
            _LOGGER.warning("Album-art proxy fetch failed")
            return 502, b"", ""

        image = bytes(body)
        self._cache_put(raw_url, image, content_type)
        return 200, image, content_type

    async def _host_is_allowed(self, host: str) -> bool:
        """Reject hosts that resolve to loopback/link-local/reserved ranges (#1356)."""
        try:
            infos = await self.hass.async_add_executor_job(
                socket.getaddrinfo, host, None
            )
        except OSError:
            return False
        for info in infos:
            addr = info[4][0]
            try:
                ip = ip_address(addr.split("%")[0])
            except ValueError:
                return False
            if (
                ip.is_loopback
                or ip.is_link_local
                or ip.is_multicast
                or ip.is_unspecified
                or ip.is_reserved
            ):
                return False
        return True


class PreviewLightsView(HomeAssistantView):
    """Trigger a party lights preview for selected entities (#408)."""

    url = "/beatify/api/preview-lights"
    name = "beatify:api:preview-lights"
    requires_auth = False  # auth handled in-handler so Companion path works (#1131)

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize view."""
        self.hass = hass

    async def post(self, request: web.Request) -> web.Response:
        """Run a ~5s party lights preview on the given entity_ids."""
        if not is_authorized_http(request, self.hass):
            return _json_error("Unauthorized", 401, code="UNAUTHORIZED")
        try:
            body = await request.json()
        except (ValueError, UnicodeDecodeError):
            return web.json_response({"error": "Invalid JSON"}, status=400)

        entity_ids = body.get("entity_ids", [])
        if not entity_ids:
            return web.json_response({"error": "No entity_ids provided"}, status=400)

        game_state = self.hass.data.get(DOMAIN, {}).get("game")
        if game_state and game_state.phase in (GamePhase.PLAYING, GamePhase.REVEAL):
            return web.json_response(
                {"error": "Cannot preview during active game"}, status=409
            )

        intensity = body.get("intensity", "party")

        try:
            preview = PartyLightsService(self.hass)
            await preview.start(entity_ids, intensity)
            await preview.celebrate()
            await preview.stop()
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Party lights preview failed")
            return web.json_response({"error": "Preview failed"}, status=500)

        return web.json_response({"ok": True})


class TtsTestView(RateLimitMixin, HomeAssistantView):
    """Send a test TTS announcement to verify setup."""

    url = "/beatify/api/tts-test"
    name = "beatify:api:tts-test"
    requires_auth = False  # auth handled in-handler so Companion path works (#1131)

    MAX_TTS_MESSAGE_LENGTH = 500

    RATE_LIMIT_REQUESTS = 5
    RATE_LIMIT_WINDOW = 60  # seconds

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize view."""
        self.hass = hass
        self._init_rate_limits()

    async def post(self, request: web.Request) -> web.Response:
        """Speak a test message via TTS.

        Modern HA ``tts.speak`` requires both a TTS provider entity and a
        media player to route through (#793). Caller passes both:
        ``entity_id`` (the TTS entity) and ``media_player_entity_id``.
        """
        if not is_authorized_http(request, self.hass):
            return _json_error("Unauthorized", 401, code="UNAUTHORIZED")
        client_ip = request.remote or "unknown"
        if not self._check_rate_limit(client_ip):
            return _json_error("Too many requests", 429, code="RATE_LIMITED")
        try:
            body = await request.json()
        except (ValueError, UnicodeDecodeError):
            return web.json_response({"error": "Invalid JSON"}, status=400)

        entity_id = body.get("entity_id", "")
        media_player_entity_id = body.get("media_player_entity_id", "")
        message = body.get("message", "")[: self.MAX_TTS_MESSAGE_LENGTH]
        if not entity_id or not message:
            return web.json_response(
                {"error": "entity_id and message required"}, status=400
            )
        if not media_player_entity_id:
            return web.json_response(
                {
                    "error": (
                        "media_player_entity_id required — TTS needs a speaker "
                        "to route through. Pick a media player in the wizard "
                        "first, then test TTS."
                    )
                },
                status=400,
            )

        tts_state = self.hass.states.get(entity_id)
        if not tts_state or tts_state.domain != "tts":
            return web.json_response(
                {
                    "error": (
                        f"{entity_id!r} is not a TTS entity. Expected "
                        "something like 'tts.google_translate_say' or "
                        "'tts.google_gemini_tts'."
                    )
                },
                status=400,
            )
        if is_browser_target(media_player_entity_id):
            # The TV screen / this phone: the announcement goes to that page
            # as an audio URL, the way it would during a game.
            announcer = BrowserTtsService(
                self.hass,
                tts_entity_id=entity_id,
                target_entity_id=media_player_entity_id,
                clients=registry_from_hass(self.hass),
            )
            await announcer.speak(message)
            return web.json_response({"ok": True})
        mp_state = self.hass.states.get(media_player_entity_id)
        if not mp_state or mp_state.domain != "media_player":
            return web.json_response(
                {"error": f"{media_player_entity_id!r} is not a media player"},
                status=400,
            )

        try:
            await self.hass.services.async_call(
                "tts",
                "speak",
                {
                    "entity_id": entity_id,
                    "media_player_entity_id": media_player_entity_id,
                    "message": message,
                },
                blocking=False,
            )
        except Exception:  # noqa: BLE001
            _LOGGER.exception(
                "TTS test failed (tts=%s, media_player=%s)",
                entity_id,
                media_player_entity_id,
            )
            return web.json_response({"error": "TTS call failed"}, status=500)

        return web.json_response({"ok": True})
