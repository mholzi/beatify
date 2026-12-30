"""WebSocket handler for Beatify game connections."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from typing import TYPE_CHECKING

from aiohttp import WSCloseCode, WSMsgType, web

from custom_components.beatify.const import (
    ADMIN_DISCONNECT_PAUSE_REASON,
    BROWSER_PREVIEW_SECONDS,
    ERR_GAME_NOT_STARTED,
    ERR_INTERNAL,
    ERR_INVALID_ACTION,
    ERR_UNAUTHORIZED,
    LOBBY_DISCONNECT_GRACE_PERIOD,
    MAX_GUESS_LEN,
    MAX_PLAYERS,
)
from custom_components.beatify.events import fire_round_revealed, round_revealed_key
from custom_components.beatify.server.companion_auth import extract_request_meta
from custom_components.beatify.server.serializers import (
    REDACTED_PLACEHOLDER,
    build_state_message,
    get_game_state,
    host_player_sockets,
    redact_state_for_player,
    state_for_host_player,
)
from custom_components.beatify.server.ws_handlers import (
    _is_ha_authenticated,
    handle_admin,
    handle_admin_connect,
    handle_artist_guess,
    handle_get_state,
    handle_get_sabotage_targets,
    handle_get_steal_targets,
    handle_join,
    handle_leave,
    handle_rejoin,
    handle_movie_guess,
    handle_ping,
    handle_player_onboarded,
    handle_reaction,
    handle_reconnect,
    handle_report_data,
    handle_round_timeout,
    handle_sabotage,
    handle_steal,
    handle_submit,
    handle_title_artist_guess,
    handle_title_artist_override,
    handle_title_artist_race_guess,
    handle_title_artist_vote,
)
from custom_components.beatify.services.playback import BrowserClientRegistry
from custom_components.beatify.services.playback.browser import ROLES as BROWSER_ROLES
from custom_components.beatify.wire_debug import get_wire_logger

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from custom_components.beatify.analytics import AnalyticsStorage

_LOGGER = logging.getLogger(__name__)
# #1866: per-request / per-frame traffic goes to the opt-in wire logger so
# `custom_components.beatify: debug` stays usable (it used to cost 50-500x on
# the HTTP path). See custom_components/beatify/wire_debug.py.
_WIRE_LOGGER = get_wire_logger()

# Free-text guess fields that must be length-capped at the ingest boundary
# (#1581). aiohttp accepts WS frames up to 4 MB; an unbounded guess would feed a
# multi-megabyte string into the O(n*m) Levenshtein DP and freeze the HA event
# loop. Truncating here — before the message is dispatched, classified, stored,
# or re-broadcast — keeps any oversized payload from flowing through the backend.
_GUESS_TEXT_FIELDS = ("title", "artist", "movie")

# #4265: fields every handler reads as a string (``.strip()``, a dict lookup,
# ``in frozenset``). A frame that carries one of them as a number, list or
# object used to raise inside the handler and be logged with a full traceback
# per frame, so one client could fill ``home-assistant.log``. They are checked
# once, at the same ingest boundary as the #1581 length cap. ``null`` counts as
# absent: every handler already treats a missing field.
_STRING_FIELDS = (
    "type",
    "action",
    "role",
    "name",
    "title",
    "artist",
    "movie",
    "target",
    "player_name",
    "session_id",
    "emoji",
)


def _invalid_frame_reason(parsed: object) -> str | None:
    """Why ``parsed`` cannot be dispatched, or None when it can (#4265).

    Drops string fields sent as ``null`` from the frame so the handlers see
    them as missing.
    """
    if not isinstance(parsed, dict):
        return f"frame is {type(parsed).__name__}, not an object"
    for field in _STRING_FIELDS:
        if field not in parsed:
            continue
        value = parsed[field]
        if value is None:
            del parsed[field]
        elif not isinstance(value, str):
            return f"field {field!r} is {type(value).__name__}, not a string"
    return None


# Clock for the frame budget; a module attribute so tests can step it.
_clock = time.monotonic


class _FrameBudget:
    """Per-socket token bucket for incoming frames (#4265).

    Normal play is far below the rate: a guess, a reaction, a heartbeat ping
    every few seconds, a host tapping buttons. The burst covers a page that
    sends its opening frames together and a reconnect that replays a few.

    A frame over budget is dropped. A socket that keeps sending over budget is
    abusive: ``abusive`` turns true after ``ABUSE_DROPS`` drops without the
    bucket ever filling up again (filling up takes a pause of a few seconds,
    so a real client that once tapped too fast starts over).
    """

    RATE = 20.0  # frames per second, refill
    BURST = 40.0  # bucket size
    ABUSE_DROPS = 60

    def __init__(self, now: float) -> None:
        self._tokens = self.BURST
        self._last = now
        self.drops = 0

    def take(self, now: float) -> bool:
        """Spend one token; False when the frame is over budget."""
        self._tokens = min(self.BURST, self._tokens + (now - self._last) * self.RATE)
        self._last = now
        if self._tokens >= self.BURST:
            self.drops = 0
        if self._tokens >= 1.0:
            self._tokens -= 1.0
            return True
        self.drops += 1
        return False

    @property
    def abusive(self) -> bool:
        """True once the socket has kept sending over budget."""
        return self.drops >= self.ABUSE_DROPS


# #3562: admin actions that start a round and therefore wait on the speaker.
_ROUND_START_ACTIONS = frozenset(
    {"start_game", "next_round", "skip_song", "confirm_intro_splash", "resume_game"}
)


def _is_round_start_action(parsed: object) -> bool:
    """True for an admin message whose handler can wait on a speaker (#3562)."""
    return (
        isinstance(parsed, dict)
        and parsed.get("type") == "admin"
        and parsed.get("action") in _ROUND_START_ACTIONS
    )


class BeatifyWebSocketHandler:
    """Handle WebSocket connections for Beatify."""

    # Ping interval in seconds (must be less than proxy timeout, typically 60s)
    # aiohttp's heartbeat sends ping frames automatically
    HEARTBEAT_INTERVAL = 30
    RATE_LIMIT_CONNECTIONS = 10
    # #3940: through Nabu Casa or a reverse proxy every guest can arrive from
    # the same address, so 10 per address turned the 11th phone away. A
    # proxied upgrade gets room for a full party — every player plus the TV
    # and admin pages — each connecting and reconnecting once per window.
    # Still a fixed cap: a direct client that fakes a forwarding header gets
    # this bound, not an open door.
    RATE_LIMIT_CONNECTIONS_PROXIED = 2 * (MAX_PLAYERS + 5)
    RATE_LIMIT_WINDOW = 60  # seconds
    # #3938: longest a single broadcast send may take. A phone that lost Wi-Fi
    # mid-send stops reading; without a bound its send held broadcast() — and
    # the caller's socket reader, e.g. the host's taps — for up to ~45 s.
    SEND_TIMEOUT = 3.0  # seconds

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        browser_clients: BrowserClientRegistry,
    ) -> None:
        """
        Initialize handler.

        Args:
            hass: Home Assistant instance
            browser_clients: the pages that play audio when a browser is the
                speaker. The TV page and the admin page register here. Required:
                it must be the same registry the playback strategies and views
                read (``hass.data[DOMAIN]["browser_clients"]``), so a private
                fallback can never swallow registrations.

        """
        self.hass = hass
        self.browser_clients = browser_clients
        self.connections: set[web.WebSocketResponse] = set()
        # Issue #477 / #2638: the admin spectator socket (a host watching
        # without being a player). This handler opens it, redacts for it and
        # drops it on disconnect, so it lives here rather than on GameState —
        # an aiohttp socket is not game logic. GameState calls back into
        # clear_admin_socket on teardown (see register_reset_callback).
        # #3081: every authenticated spectator socket is tracked, not just the
        # latest one. A second admin page (another tab or device) used to
        # overwrite a single slot, and when it closed the slot went to None —
        # leaving the still-open first admin page answered with NOT_ADMIN on
        # every action. Insertion-ordered (dict keys), newest last.
        self._admin_sockets: dict[web.WebSocketResponse, None] = {}
        self._admin_disconnect_task: asyncio.Task | None = None
        # #3562: handler tasks that must outlive their socket (round starts).
        self._dispatch_tasks: set[asyncio.Task] = set()
        # #3938: background closes of sockets whose send timed out.
        self._close_tasks: set[asyncio.Task] = set()
        # #3562: round-start dispatches run one after another. Only they take
        # it; every other message is dispatched without it.
        self._round_start_dispatch_lock = asyncio.Lock()
        self._analytics: AnalyticsStorage | None = None
        # #1702: game_ids whose terminal end sequence (finalize_game +
        # record_game + advance_to_end) has already been claimed. An admin has
        # two admin-capable sockets (participant WS + spectator admin_ws); on
        # the final round both can pass the REVEAL/last_round checks. The claim
        # (see _claim_game_end) makes the end run exactly once per game.
        self._recorded_game_ids: set[str] = set()
        # #3306: the last (game_id, round) a ``beatify_round_revealed`` event
        # went out for. A reveal is broadcast more than once (the title/artist
        # vote window closing, a resume back into REVEAL); the event is not.
        self._round_revealed_fired: tuple[str, int] | None = None
        # Debouncing for concurrent player joins (Issue #41)
        self._broadcast_debounce_task: asyncio.Task | None = None
        self._broadcast_debounce_delay = 0.05  # 50ms
        self._connection_rate_limits: dict[str, list[float]] = {}
        self._last_rate_sweep: float = 0.0
        self._message_handlers = {
            "join": handle_join,
            "submit": handle_submit,
            "admin": handle_admin,
            "admin_connect": handle_admin_connect,
            "reconnect": handle_reconnect,
            "leave": handle_leave,
            "rejoin": handle_rejoin,  # #2746
            "get_state": handle_get_state,
            "get_steal_targets": handle_get_steal_targets,
            "steal": handle_steal,
            "get_sabotage_targets": handle_get_sabotage_targets,  # #1665
            "sabotage": handle_sabotage,  # #1665
            "reaction": handle_reaction,
            "artist_guess": handle_artist_guess,
            "movie_guess": handle_movie_guess,
            "title_artist_vote": handle_title_artist_vote,
            "title_artist_override": handle_title_artist_override,
            "title_artist_guess": handle_title_artist_guess,
            "title_artist_race_guess": handle_title_artist_race_guess,  # #3557
            "player_onboarded": handle_player_onboarded,
            "report_data": handle_report_data,
            "round_timeout": handle_round_timeout,
        }

    def clear_admin_socket(self) -> None:
        """Forget the admin spectator socket (#477 / #2638).

        Wired into ``GameState.register_reset_callback`` at the composition
        root, so a game teardown (``end_game``) or rebuild (``rematch_game``)
        drops the reference exactly where ``_reset_game_internals`` used to
        null ``GameState._admin_ws``. The connection itself stays open — this
        is a de-reference, not a close.
        """
        self._admin_sockets.clear()

    def add_admin_socket(self, ws: web.WebSocketResponse) -> None:
        """Register an authenticated admin spectator socket (#3081).

        Re-adding a socket moves it to the newest position.
        """
        self._admin_sockets.pop(ws, None)
        self._admin_sockets[ws] = None

    def remove_admin_socket(self, ws: web.WebSocketResponse) -> bool:
        """Forget one admin spectator socket; return whether it was tracked."""
        if ws in self._admin_sockets:
            del self._admin_sockets[ws]
            return True
        return False

    def is_admin_socket(self, ws: web.WebSocketResponse | None) -> bool:
        """Return whether ``ws`` is a registered admin spectator socket."""
        return ws is not None and ws in self._admin_sockets

    @property
    def admin_sockets(self) -> list[web.WebSocketResponse]:
        """All registered admin spectator sockets, oldest first (#3081)."""
        return list(self._admin_sockets)

    @property
    def admin_ws(self) -> web.WebSocketResponse | None:
        """The most recently registered admin spectator socket, or None.

        Kept for callers that need one spectator socket; authorization and
        redaction must use :meth:`is_admin_socket`, which accepts all of them.
        """
        if not self._admin_sockets:
            return None
        return next(reversed(self._admin_sockets))

    @admin_ws.setter
    def admin_ws(self, ws: web.WebSocketResponse | None) -> None:
        """Assigning a socket registers it; assigning None forgets them all."""
        if ws is None:
            self._admin_sockets.clear()
        else:
            self.add_admin_socket(ws)

    def set_analytics(self, analytics: AnalyticsStorage) -> None:
        """
        Set analytics storage for error recording (Story 19.1).

        Args:
            analytics: AnalyticsStorage instance

        """
        self._analytics = analytics

    def _record_error(self, error_type: str, message: str) -> None:
        """
        Record error event to analytics (Story 19.1 AC: #2).

        Args:
            error_type: Error type constant
            message: Human-readable error message

        """
        if self._analytics:
            self._analytics.record_error(error_type, message)

    def _claim_game_end(self, game_id: str | None) -> bool:
        """Claim the one-shot game-end for ``game_id`` (#1702).

        Returns ``True`` exactly once per game — for the first terminal path to
        reach the game-end (either admin socket or the unattended REVEAL
        auto-advance, #1753) — and ``False`` for any concurrent or repeat
        caller, so ``record_game`` (double stats) and ``advance_to_end`` (double
        podium TTS) run at most once per game. The check + insert has no
        ``await`` between them, so two callers in the same tick can't both win.
        ``rematch_game`` / ``create_game`` mint a fresh ``game_id``, so a later
        game is claimable again.

        #1754: only one game is ever active per handler, so the claim set is
        pruned to just the current ``game_id`` on each successful claim — it can
        never grow unbounded across a long-lived handler's many games.
        """
        if game_id is None or game_id in self._recorded_game_ids:
            return False
        # Bound the set: drop any stale predecessor id, keep only this claim.
        self._recorded_game_ids = {game_id}
        return True

    def _release_game_end(self, game_id: str | None) -> None:
        """Release a claimed game-end so the terminal sequence can be retried (#1754).

        ``finalize_and_end`` claims BEFORE its side effects (``record_game``
        storage I/O + ``advance_to_end``). If either raises, the claim would
        otherwise be burned: every retry hits "already claimed" and returns
        without advancing, stranding the game in REVEAL/PAUSED. Discarding the
        id on failure lets the next tap re-run the end sequence.
        """
        if game_id is not None:
            self._recorded_game_ids.discard(game_id)

    # ------------------------------------------------------------------
    # Rate limiting
    # ------------------------------------------------------------------

    def _check_connection_rate_limit(self, ip: str, *, proxied: bool = False) -> bool:
        """Check if IP is within WebSocket connection rate limit.

        ``proxied`` (#3940) is the upgrade's proxy/cloud verdict
        (``is_proxied_request``): ``ip`` may then stand for a whole party, so
        the higher ``RATE_LIMIT_CONNECTIONS_PROXIED`` applies.
        """
        now = time.time()
        cutoff = now - self.RATE_LIMIT_WINDOW
        if now - self._last_rate_sweep > 300:
            self._connection_rate_limits = {
                k: [t for t in v if t > cutoff]
                for k, v in self._connection_rate_limits.items()
                if any(t > cutoff for t in v)
            }
            self._last_rate_sweep = now
        times = [t for t in self._connection_rate_limits.get(ip, []) if t > cutoff]
        self._connection_rate_limits[ip] = times
        limit = (
            self.RATE_LIMIT_CONNECTIONS_PROXIED
            if proxied
            else self.RATE_LIMIT_CONNECTIONS
        )
        if len(times) >= limit:
            return False
        times.append(now)
        return True

    # ------------------------------------------------------------------
    # Connection lifecycle
    # ------------------------------------------------------------------

    async def handle(self, request: web.Request) -> web.StreamResponse:
        """
        Handle WebSocket connection.

        Args:
            request: aiohttp request

        Returns:
            WebSocket response

        """
        # Stash the request's UA + remote so ws_handlers._is_ha_authenticated
        # can re-evaluate the HA Android Companion trust signature on the
        # admin_connect message. Scoped per-connection (#1131). #3202: the
        # proxy/cloud verdict is taken here, while the request still exists,
        # and travels in the meta so the WS path shares the HTTP decision.
        # #3940: the same verdict picks the per-address connection limit.
        request_meta = extract_request_meta(request, self.hass)
        client_ip = request.remote or "unknown"
        if not self._check_connection_rate_limit(
            client_ip, proxied=bool(request_meta.get("proxied"))
        ):
            return web.Response(status=429, text="Too many connections")

        # heartbeat parameter enables automatic ping/pong to prevent proxy timeouts
        ws = web.WebSocketResponse(heartbeat=self.HEARTBEAT_INTERVAL)
        ws.beatify_request_meta = request_meta
        ua_at_upgrade = ws.beatify_request_meta["ua"]
        await ws.prepare(request)

        self.connections.add(ws)
        # #1662: demoted to DEBUG — fires on every WS upgrade and floods INFO logs.
        _WIRE_LOGGER.debug(
            "[WS-Debug] upgrade path=%s remote=%s ua=%r total=%d",
            request.path,
            request.remote,
            (ua_at_upgrade[:200] if isinstance(ua_at_upgrade, str) else ua_at_upgrade),
            len(self.connections),
        )

        # #4265: per-socket frame budget, and one WARNING per socket for frames
        # it refuses; later ones go to DEBUG so a client cannot flood the log.
        budget = _FrameBudget(_clock())
        warned: set[str] = set()

        def _warn_once(kind: str, fmt: str, *args: object) -> None:
            if kind in warned:
                _LOGGER.debug(fmt, *args)
            else:
                warned.add(kind)
                _LOGGER.warning(fmt, *args)

        try:
            async for msg in ws:
                if msg.type in (WSMsgType.TEXT, WSMsgType.BINARY) and not budget.take(
                    _clock()
                ):
                    if budget.abusive:
                        _LOGGER.warning(
                            "Closing WebSocket from %s: kept sending over %d "
                            "frames/s (%d frames dropped)",
                            client_ip,
                            int(budget.RATE),
                            budget.drops,
                        )
                        await ws.close(
                            code=WSCloseCode.POLICY_VIOLATION,
                            message=b"Too many messages",
                        )
                        break
                    _warn_once(
                        "rate",
                        "WebSocket from %s sends faster than %d frames/s; "
                        "dropping frames over budget",
                        client_ip,
                        int(budget.RATE),
                    )
                    continue
                if msg.type == WSMsgType.TEXT:
                    # #2336: parsing and dispatch used to share one `except`,
                    # and every handler failure was logged as "Failed to parse
                    # WebSocket message". That does not merely under-describe
                    # the error — it points at the wrong party. Anyone reading
                    # the log concludes the client sent malformed JSON and
                    # looks there.
                    #
                    # The case that made it visible: `finalize_and_end`
                    # re-raises on purpose (#1754) so the game-end claim is
                    # released and a retry can re-run the terminal sequence.
                    # The design works — but the admin got no frame back, so
                    # "End game" read as a dead button with a misleading log
                    # line beside it.
                    try:
                        parsed = msg.json()
                    except (ValueError, TypeError) as err:
                        _warn_once(
                            "parse", "Failed to parse WebSocket message: %s", err
                        )
                        continue

                    # #4265: refuse what no handler can read before anything
                    # inspects it (``_is_round_start_action`` included).
                    reason = _invalid_frame_reason(parsed)
                    if reason is not None:
                        _warn_once(
                            "invalid",
                            "Rejected WebSocket message from %s: %s",
                            client_ip,
                            reason,
                        )
                        with contextlib.suppress(Exception):
                            await ws.send_json(
                                {
                                    "type": "error",
                                    "code": ERR_INVALID_ACTION,
                                    "message": "Invalid message",
                                }
                            )
                        continue

                    _WIRE_LOGGER.debug(
                        "[WS-Debug] recv type=%s keys=%s",
                        parsed.get("type") if isinstance(parsed, dict) else "?",
                        list(parsed.keys()) if isinstance(parsed, dict) else None,
                    )
                    if _is_round_start_action(parsed):
                        # #3562: a round start can run for the whole playback
                        # budget. Awaited here it parked this reader, so the
                        # socket stopped answering pings, the client dropped
                        # it, and Home Assistant cancelled the handler -- and
                        # the round start with it, mid-await and without a log
                        # line. It runs as its own task instead; the reader
                        # goes back to serving the socket.
                        self._spawn_dispatch(ws, parsed)
                    else:
                        await self._dispatch_message(ws, parsed)
                elif msg.type == WSMsgType.ERROR:
                    err_msg = str(ws.exception())
                    _LOGGER.error("WebSocket error: %s", err_msg)
                    # Record WebSocket error to analytics (Story 19.1 AC: #2)
                    from custom_components.beatify.analytics import (  # noqa: PLC0415
                        ERROR_WEBSOCKET_DISCONNECT,
                    )

                    self._record_error(ERROR_WEBSOCKET_DISCONNECT, err_msg)
                else:
                    _WIRE_LOGGER.debug(
                        "[WS-Debug] non-text msg type=%s",
                        msg.type,
                    )

        finally:
            self.connections.discard(ws)
            await self._handle_disconnect(ws)
            _WIRE_LOGGER.debug(
                "[WS-Debug] disconnect path=%s remote=%s total=%d ws_closed=%s close_code=%s",
                request.path,
                request.remote,
                len(self.connections),
                ws.closed,
                ws.close_code,
            )

        return ws

    # ------------------------------------------------------------------
    # Message dispatch
    # ------------------------------------------------------------------

    def _spawn_dispatch(self, ws: web.WebSocketResponse, parsed: dict) -> None:
        """Run one message's handler as a task that outlives the connection (#3562).

        The task is retained here (asyncio's loop keeps only weak references)
        and drops itself when done. It is deliberately not tied to ``ws``: the
        round start it carries must reach PLAYING, a skip or a pause even when
        the host's socket drops while it runs.
        """
        task = asyncio.create_task(self._serialized_dispatch(ws, parsed))
        self._dispatch_tasks.add(task)
        task.add_done_callback(self._dispatch_tasks.discard)

    async def _serialized_dispatch(
        self, ws: web.WebSocketResponse, parsed: dict
    ) -> None:
        """Dispatch a round-start message strictly after the previous one (#3562).

        Awaited inline these were serialized per socket; as tasks a double tap
        or a second admin socket would race. The later one now waits, then
        meets the usual guards (#3340 stale next_round, phase checks). The lock
        is released when the holder ends, and every start ends within its hard
        deadline (budget + grace), so it cannot outlive a hung start.
        """
        async with self._round_start_dispatch_lock:
            await self._dispatch_message(ws, parsed)

    async def _dispatch_message(self, ws: web.WebSocketResponse, parsed: dict) -> None:
        """Dispatch one parsed message and answer a handler failure with an error frame."""
        try:
            await self._handle_message(ws, parsed)
        except Exception:
            # exception(), not warning(): without the traceback the
            # only way to find the raising handler is to guess.
            _LOGGER.exception(
                "WebSocket handler failed for message type %s",
                parsed.get("type") if isinstance(parsed, dict) else "?",
            )
            # Tell the sender. A dead button should look dead —
            # the #1754 retry only helps someone who knows to try
            # again. Sending must not itself kill the connection,
            # so its own failure is swallowed deliberately.
            try:
                await ws.send_json(
                    {
                        "type": "error",
                        "code": ERR_INTERNAL,
                        "message": "Something went wrong. Try again.",
                    }
                )
            except Exception:  # noqa: BLE001
                _LOGGER.debug("Could not deliver error frame")

    async def _handle_message(self, ws: web.WebSocketResponse, data: dict) -> None:
        """
        Handle incoming WebSocket message.

        Args:
            ws: WebSocket connection
            data: Parsed message data

        """
        msg_type = data.get("type")

        # Truncate free-text guesses at the ingest boundary (#1581), before the
        # message is dispatched to a handler, classified, stored, or rebroadcast.
        for field in _GUESS_TEXT_FIELDS:
            value = data.get(field)
            if isinstance(value, str) and len(value) > MAX_GUESS_LEN:
                data[field] = value[:MAX_GUESS_LEN]

        game_state = get_game_state(self.hass)

        # Heartbeat ping: answer before the active-game guard so the client
        # heartbeat keeps working between games and on the end screen (#967).
        if msg_type == "ping":
            await handle_ping(self, ws, data, game_state)
            return

        # A page that plays audio for a browser target registers before any
        # game exists: the wizard shows "TV screen · connected" from it.
        if msg_type == "playback_register":
            await self._handle_playback_register(ws, data)
            return
        if msg_type == "playback_report":
            self.browser_clients.handle_report(ws, data)
            return

        if not game_state or not game_state.game_id:
            await ws.send_json(
                {
                    "type": "error",
                    "code": ERR_GAME_NOT_STARTED,
                    "message": "No active game",
                }
            )
            return

        handler = self._message_handlers.get(msg_type)
        if handler:
            await handler(self, ws, data, game_state)
        else:
            _LOGGER.warning("Unknown message type: %s", msg_type)

    # ------------------------------------------------------------------
    # Browser playback (play without a speaker)
    # ------------------------------------------------------------------

    async def _handle_playback_register(
        self, ws: web.WebSocketResponse, data: dict
    ) -> None:
        """Let a page play audio for the TV-screen or this-phone target.

        ``tv`` is the TV page, which connects without a login like every
        spectator screen. ``phone`` is the host's own admin page, so it needs
        the host's login — the same proof ``admin_connect`` asks for.
        ``claim`` is sent after the host tapped "Sound on" on that page: it
        takes the role from any other page, which is then told to stop.

        #3939: the TV page has no login, so from here a guest's browser console
        looks exactly like a TV. An unauthenticated ``tv`` claim may take a
        free role, keep its own, or replace a page that is gone (a TV that
        reconnected) — that is every step of the real TV flow. Taking the role
        away from another *live* page needs the host's login, the same proof
        the ``phone`` role and ``admin_connect`` ask for; without it the claim
        counts as a plain registration and the page stands by; the reply then
        carries ``held_elsewhere`` so the page can say so (#4278).
        """
        role = data.get("role")
        if role not in BROWSER_ROLES:
            return
        claim = bool(data.get("claim"))
        refused = False
        if (
            role == "tv"
            and claim
            and self.browser_clients.connected(role)
            and not self.browser_clients.holds(role, ws)
            and not (self.is_admin_socket(ws) or _is_ha_authenticated(self, data, ws))
        ):
            _LOGGER.warning(
                "Browser playback: refused a TV claim without the host's login; "
                "the TV page that plays keeps the role"
            )
            claim = False
            refused = True
        if role == "phone" and not (
            self.is_admin_socket(ws) or _is_ha_authenticated(self, data, ws)
        ):
            await ws.send_json(
                {
                    "type": "error",
                    "code": ERR_UNAUTHORIZED,
                    "message": "Home Assistant login required",
                    "message_key": "HA_LOGIN_REQUIRED",
                }
            )
            return
        displaced = self.browser_clients.register(role, ws, claim=claim)
        if displaced is not None:
            with contextlib.suppress(Exception):
                await displaced.send_json({"type": "playback_released", "role": role})
        _LOGGER.info(
            "Browser playback: %s page %s",
            role,
            "registered" if self.browser_clients.holds(role, ws) else "standing by",
        )
        reply = {
            "type": "playback_registered",
            "role": role,
            "active": self.browser_clients.holds(role, ws),
        }
        if refused:
            # #4278: lets the page say why, instead of asking for a tap again.
            reply["held_elsewhere"] = True
        await ws.send_json(reply)
        if claim and self.browser_clients.holds(role, ws):
            await self._start_running_clip_on(role)

    async def _start_running_clip_on(self, role: str) -> None:
        """Hand the running round's clip to a page that just took the role.

        The host may tap "Sound on" after the round has started (#3527): the
        clip was sent while no page played, so the page only has the silent
        unlock sound. Send the clip again, from where the round is now.
        """
        from custom_components.beatify.game.state import (  # noqa: PLC0415
            GamePhase,
        )

        game_state = get_game_state(self.hass)
        if game_state is None or game_state.phase is not GamePhase.PLAYING:
            return
        if game_state.browser_playback != role:
            return
        service = getattr(game_state, "_media_player_service", None)
        url_of = getattr(service, "running_clip_url", None)
        url = url_of() if callable(url_of) else None
        if not url:
            return
        started = game_state.round_start_time
        elapsed = game_state.current_time() - started if started else 0.0
        if elapsed >= BROWSER_PREVIEW_SECONDS:
            return  # the clip is over; the next round starts it normally
        await self.browser_clients.send_play(role, url, position=max(0.0, elapsed))

    # ------------------------------------------------------------------
    # Broadcasting
    # ------------------------------------------------------------------

    async def broadcast(self, message: dict) -> None:
        """
        Broadcast message to all connected clients in parallel (Issue #41).

        Uses asyncio.gather() for parallel sends instead of sequential awaits.
        Issue #550: Also ensures admin spectator WS receives the broadcast
        even if it somehow dropped out of self.connections.

        Args:
            message: Message to broadcast

        """
        # Collect all target WebSockets
        targets = set(self.connections)

        # Issue #550: Ensure admin spectator WS is included
        game_state = get_game_state(self.hass)
        # #3081: every admin spectator socket, not just the newest one.
        admin_sockets = set(self._admin_sockets) if game_state else set()
        targets.update(admin_sockets)

        if not targets:
            return

        # #1366: the broadcast payload carries the round's answers (admin_song
        # year; song.artist/title in title_artist_mode) for the spectator admin
        # / TV. Sent unfiltered, any player could read them off the WebSocket
        # before guessing. Redact per-recipient: only the spectator admin WS
        # gets the answers; every player connection gets a redacted copy.
        player_message = self._redact_for_player(message, game_state)

        # #1711: there are at most two payload variants per broadcast (the
        # admin/spectator copy and the redacted player copy). Serialize each to a
        # JSON string ONCE here instead of letting aiohttp's ws.send_json run
        # json.dumps per connection on the event loop. When no redaction applied
        # (_redact_for_player returns the same object), both variants are one
        # string, so we dump only once.
        player_json = json.dumps(player_message)
        admin_json = player_json if player_message is message else json.dumps(message)

        # #3303: a third variant for the host who plays on their phone — the
        # redacted player copy plus the encore keys, never the admin copy (it
        # carries the answer). Only built when the frame carries those keys.
        host_sockets: set = set()
        host_json = player_json
        if message.get("type") == "state":
            host_message = state_for_host_player(message, player_message)
            if host_message is not player_message:
                host_sockets = host_player_sockets(game_state)
                if host_sockets:
                    host_json = json.dumps(host_message)

        # Build list of send tasks for all open connections
        tasks = []
        for ws in list(targets):
            if not ws.closed:
                if ws in admin_sockets:
                    payload = admin_json
                elif ws in host_sockets:
                    payload = host_json
                else:
                    payload = player_json
                tasks.append(self._safe_send(ws, payload))

        # Execute all sends in parallel
        if tasks:
            await asyncio.gather(*tasks)

    @staticmethod
    def _redact_for_player(message: dict, game_state) -> dict:  # noqa: ANN001
        """Return the player-safe variant of an answer-bearing broadcast (#1366).

        Returns ``message`` unchanged for payloads that carry no answers.
        ``metadata_update`` frames (sent mid-PLAYING when song metadata lands)
        have no ``phase`` / ``title_artist_mode`` of their own, so the
        title_artist context is taken from ``game_state``.
        """
        msg_type = message.get("type")
        if msg_type == "state":
            return redact_state_for_player(message)
        if msg_type == "metadata_update" and game_state is not None:
            from custom_components.beatify.game.state import (  # noqa: PLC0415
                GamePhase,
            )

            playing_with_song = game_state.phase == GamePhase.PLAYING and isinstance(
                message.get("song"), dict
            )
            if game_state.title_artist_mode and playing_with_song:
                song = dict(message["song"])
                song["artist"] = REDACTED_PLACEHOLDER
                song["title"] = REDACTED_PLACEHOLDER
                return {**message, "song": song}
            # #2550: an active artist challenge makes song.artist the answer
            # here too. The title is not part of that challenge and stays.
            if (
                playing_with_song
                and getattr(game_state, "artist_challenge_enabled", False)
                and getattr(game_state, "artist_challenge", None) is not None
            ):
                song = dict(message["song"])
                song["artist"] = REDACTED_PLACEHOLDER
                return {**message, "song": song}
        return message

    async def _safe_send(self, ws: web.WebSocketResponse, message: str) -> None:
        """
        Send a pre-serialized JSON string to a single WebSocket, catching errors.

        #1711: takes an already-``json.dumps``-ed string and uses ``send_str`` so
        the same payload isn't re-serialized once per connection.

        Args:
            ws: WebSocket connection
            message: JSON string to send

        """
        try:
            # #3938: bounded, so one stalled client cannot hold the broadcast.
            await asyncio.wait_for(ws.send_str(message), timeout=self.SEND_TIMEOUT)
        except TimeoutError:
            _LOGGER.warning(
                "WebSocket send stalled for %.0fs; dropping the connection",
                self.SEND_TIMEOUT,
            )
            self._drop_stalled_socket(ws)
        except ConnectionError as err:
            # #4170: a socket that is closing is a normal disconnect.
            _LOGGER.debug("Failed to send to WebSocket: %s", err)
        except RuntimeError as err:
            _LOGGER.warning("Failed to send to WebSocket: %s", err)

    def _drop_stalled_socket(self, ws: web.WebSocketResponse) -> None:
        """Stop sending to a socket whose send timed out and close it (#3938).

        The socket leaves ``connections`` at once, so the next broadcast skips
        it. The close runs as its own task, bounded like the send: a client
        that stopped reading would stall the close frame too, and a timed-out
        close makes aiohttp drop the transport. The socket's reader then ends
        and ``handle`` runs the normal disconnect path (grace period, rejoin).
        """
        self.connections.discard(ws)

        async def _close() -> None:
            with contextlib.suppress(Exception):
                await asyncio.wait_for(
                    ws.close(code=WSCloseCode.GOING_AWAY), timeout=self.SEND_TIMEOUT
                )

        task = asyncio.create_task(_close())
        self._close_tasks.add(task)
        task.add_done_callback(self._close_tasks.discard)

    async def debounced_broadcast_state(self) -> None:
        """
        Broadcast state with debouncing for concurrent events (Issue #41).

        Batches rapid state changes (like multiple players joining)
        into a single broadcast after a short delay. This prevents
        N broadcasts when N players join within the debounce window.

        """
        # Cancel any pending broadcast — Issue #421: don't await cancelled task
        if self._broadcast_debounce_task and not self._broadcast_debounce_task.done():
            self._broadcast_debounce_task.cancel()

        async def delayed_broadcast() -> None:
            await asyncio.sleep(self._broadcast_debounce_delay)
            await self.broadcast_state()

        self._broadcast_debounce_task = asyncio.create_task(delayed_broadcast())

    async def broadcast_state(self) -> None:
        """Broadcast current game state to all connected players."""
        # #1763: an immediate broadcast supersedes any pending debounced one —
        # cancel it so a queued in-round progress frame can't land a redundant
        # (or momentarily stale) broadcast right after a phase-transition frame.
        # Guard against cancelling the debounce task from inside its own run
        # (delayed_broadcast calls this method).
        task = self._broadcast_debounce_task
        if task and not task.done() and task is not asyncio.current_task():
            task.cancel()

        game_state = get_game_state(self.hass)
        if not game_state:
            _LOGGER.warning("broadcast_state: No game state found in hass.data")
            return

        state_msg = build_state_message(game_state)
        if state_msg:
            _LOGGER.debug(
                "broadcast_state: phase=%s, connections=%d",
                state_msg.get("phase"),
                len(self.connections),
            )
            await self.broadcast(state_msg)
        else:
            _LOGGER.debug(
                "broadcast_state: get_state() returned None (game not initialized yet)"
            )

    async def broadcast_round_end(self) -> None:
        """Round-end callback: broadcast, then tell HA a round was revealed (#3306).

        Wired as ``GameState.set_round_end_callback``. Every way into REVEAL
        (timer, early reveal, admin Next, void) ends in this callback, so it is
        the one place that sees each reveal. The event goes out only *after*
        the broadcast — the room learns the answer first, the bus second — and
        only when the game actually sits in REVEAL: the same callback also
        carries the auto-advance into the next PLAYING round, which must not be
        announced as a reveal.
        """
        try:
            await self.broadcast_state()
        finally:
            game_state = get_game_state(self.hass)
            key = round_revealed_key(game_state) if game_state else None
            if (
                game_state is not None
                and key is not None
                and key != self._round_revealed_fired
            ):
                self._round_revealed_fired = key
                fire_round_revealed(self.hass, game_state)

    async def broadcast_metadata_update(self, metadata: dict) -> None:
        """
        Broadcast song metadata update to all connected players (Issue #42).

        This is called when metadata becomes available after round start,
        allowing clients to update album art/artist/title with animation.

        Args:
            metadata: Dict with artist, title, album_art

        """
        _LOGGER.debug(
            "broadcast_metadata_update: %s - %s",
            metadata.get("artist"),
            metadata.get("title"),
        )
        await self.broadcast({"type": "metadata_update", "song": metadata})

        # #4168: an early reveal can beat the album art. `metadata_update` only
        # refreshes the playing views, so a REVEAL needs a fresh state frame or
        # every screen keeps the placeholder cover.
        from custom_components.beatify.game.state import GamePhase  # noqa: PLC0415

        game_state = get_game_state(self.hass)
        if game_state is not None and game_state.phase == GamePhase.REVEAL:
            await self.broadcast_state()

    async def broadcast_song_start_notice(self, message_type: str) -> None:
        """Tell the room a round 2+ song start is slow or failed (#3604).

        Wired as ``GameState.set_song_start_notice_callback``. The message is
        ``song_starting`` (no confirmed playback after a few seconds) or
        ``song_start_failed`` (the song was skipped, the next one is tried).
        The TV and the phones show a small hint on the REVEAL view and drop it
        with the next non-REVEAL state.
        """
        await self.broadcast({"type": message_type})

    # ------------------------------------------------------------------
    # Disconnect handling
    # ------------------------------------------------------------------

    async def _handle_disconnect(self, ws: web.WebSocketResponse) -> None:
        """
        Handle WebSocket disconnection with grace period.

        Args:
            ws: Disconnected WebSocket

        """
        # Issue #477 / #3081: forget only the admin spectator socket that
        # disconnected — any other open admin page keeps its admin rights.
        # Before the game check, so a socket never outlives its connection.
        if self.remove_admin_socket(ws):
            _LOGGER.info("Admin spectator WebSocket disconnected")
        for role in self.browser_clients.unregister(ws):
            _LOGGER.info("Browser playback: %s page left", role)

        game_state = get_game_state(self.hass)
        if not game_state:
            return

        from custom_components.beatify.game.state import (  # noqa: PLC0415
            GamePhase,
        )

        # Find player by WebSocket (#1664 PR-2: players keyed by player_id now,
        # so resolve via the WS lookup and read the display name off the object)
        player = game_state.get_player_by_ws(ws)
        player_name = player.name if player else None
        if player is not None:
            # #2718: through set_connected so the away clock starts here — this is
            # THE disconnect path, and the duration the host reads is its output.
            player.set_connected(False)

        if not player_name or not player:
            return

        _LOGGER.info(
            "Player disconnected: %s (is_admin: %s)", player_name, player.is_admin
        )

        # #1763: route the disconnect flag through the debounce — a mass Wi-Fi
        # blip drops N players near-simultaneously and each drop previously
        # forced a full back-to-back broadcast. The debounce coalesces them into
        # one frame; a disconnect that actually completes the round still gets an
        # immediate phase-transition broadcast from trigger_early_reveal below.
        await self.debounced_broadcast_state()

        # #928: a mid-round disconnect can itself complete the round. If
        # everyone still active has already submitted, the departing player
        # was the last thing the room was waiting on — advance to REVEAL now
        # instead of stalling on "Waiting for others" until the timer.
        try:
            await game_state.trigger_early_reveal_if_complete()
        except Exception:  # noqa: BLE001
            _LOGGER.warning("Early-reveal check after disconnect failed")

        # Admin disconnect: pause game after grace period (Story 7-1)
        if player.is_admin:
            # #1703: snapshot the game identity so a grace timer that outlives
            # the game (rematch / new game / dismiss) can't pause an unrelated
            # later game.
            armed_game_id = game_state.game_id

            async def pause_after_timeout() -> None:
                await asyncio.sleep(LOBBY_DISCONNECT_GRACE_PERIOD)
                # #1703: bail if the game changed identity while we waited.
                if game_state.game_id != armed_game_id:
                    _LOGGER.debug(
                        "Admin-disconnect pause skipped — game changed (%s→%s)",
                        armed_game_id,
                        game_state.game_id,
                    )
                    return
                # Check if admin still present and disconnected (#1664 PR-2:
                # resolve by stable player_id, not by display name)
                admin = game_state.get_player_by_session_id(player.player_id)
                if admin is not None and not admin.connected:
                    # #4067: nothing runs in the lobby that a pause would
                    # protect, and the admin page cannot leave a pause taken
                    # there. Checked after the grace period, so a game started
                    # in the meantime is still paused.
                    if game_state.phase == GamePhase.LOBBY:
                        return
                    # pause_game() is async and handles media stop internally
                    if await game_state.pause_game(ADMIN_DISCONNECT_PAUSE_REASON):
                        await self.broadcast_state()
                        _LOGGER.info("Game paused due to admin disconnect")

            # #1703: cancel any still-pending disconnect-pause task before
            # overwriting the handle. Without this, a superseded task keeps
            # running and its grace timer can fire against a later game — e.g.
            # after a rematch (which preserves player records with the admin
            # marked disconnected), pausing the brand-new LOBBY.
            if self._admin_disconnect_task and not self._admin_disconnect_task.done():
                self._admin_disconnect_task.cancel()
            # Store task for cancellation on reconnect
            self._admin_disconnect_task = asyncio.create_task(pause_after_timeout())
        # Story 11.3: Regular players persist indefinitely - no removal timeout
        # Player stays in game with connected=false, session allows reconnect
        # Score and stats preserved, counts toward MAX_PLAYERS (intentional)

    # ------------------------------------------------------------------
    # Cleanup
    # ------------------------------------------------------------------

    async def cleanup_game_tasks(self) -> None:
        """
        Cancel all pending tasks related to the game (Story 7-5).

        Called when game ends to prevent dangling async tasks.

        """
        # Cancel admin disconnect task
        if self._admin_disconnect_task and not self._admin_disconnect_task.done():
            self._admin_disconnect_task.cancel()
        self._admin_disconnect_task = None

        _LOGGER.debug("Cleaned up all pending game tasks")

    async def async_close_all(self) -> None:
        """Cancel pending tasks and close every open WebSocket on unload (#1391).

        ``async_unload_entry`` previously left this handler's tasks
        (``_admin_disconnect_task``, ``_broadcast_debounce_task``) running and
        every player/admin WebSocket open, pinning the orphaned handler +
        GameState after the integration was torn down. This cancels all of them
        and sends each client a going-away close so they reconnect cleanly to a
        fresh handler after reload.
        """
        # Reuse the existing pending-task cleanup (_admin_disconnect_task),
        # then additionally cancel the debounce task that cleanup_game_tasks
        # does not cover.
        await self.cleanup_game_tasks()
        if self._broadcast_debounce_task and not self._broadcast_debounce_task.done():
            self._broadcast_debounce_task.cancel()
        self._broadcast_debounce_task = None

        # Close every open connection with a going-away code. Snapshot the set
        # first: ws.close() resolves the handle() finally-block which discards
        # from self.connections, mutating it mid-iteration otherwise.
        for ws in list(self.connections):
            if not ws.closed:
                try:
                    await ws.close(
                        code=WSCloseCode.GOING_AWAY, message=b"beatify-unload"
                    )
                except Exception:  # noqa: BLE001 — best-effort teardown
                    _LOGGER.debug(
                        "Error closing WebSocket during unload", exc_info=True
                    )
        self.connections.clear()
        # #2638: the admin spectator socket is one of the connections just
        # closed above, so drop the handler's own reference too — the owner
        # closes it AND forgets it.
        self._admin_sockets.clear()

        _LOGGER.debug("Closed all WebSocket connections on unload")
