"""Per-message limits and input validation on the WebSocket (#4265).

The only limit used to be connections per address. Once connected, a socket
could send any number of frames, and a frame of the wrong shape (``[]``,
``{"type": "join", "name": 1}``) raised inside a handler and was logged with a
full traceback, once per frame.

These tests drive the real ``handle`` loop with a fake socket that yields a
scripted list of frames and records what goes back.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp import WSCloseCode, WSMsgType

from custom_components.beatify.const import DOMAIN, ERR_INVALID_ACTION, MAX_PLAYERS
from custom_components.beatify.server import websocket as ws_module
from custom_components.beatify.server.websocket import (
    BeatifyWebSocketHandler,
    _FrameBudget,
    _invalid_frame_reason,
)
from custom_components.beatify.services.playback import BrowserClientRegistry
from tests.conftest import make_game_state, make_songs


class _FakeWS:
    """Yields scripted frames; each frame may first advance the fake clock."""

    def __init__(self, msgs, clock=None, step: float = 0.0):
        self._msgs = list(msgs)
        self._clock = clock
        self._step = step
        self.sent: list[dict] = []
        self.closed = False
        self.close_code = None
        self.close_calls: list[dict] = []
        self.delivered = 0
        self.beatify_request_meta: dict = {}

    def __aiter__(self):
        async def gen():
            for m in self._msgs:
                if self.closed:
                    return
                if self._clock is not None:
                    self._clock.now += self._step
                self.delivered += 1
                yield m

        return gen()

    async def prepare(self, _request):
        return None

    async def send_json(self, payload):
        self.sent.append(payload)

    async def close(self, *, code=None, message=b""):
        self.closed = True
        self.close_code = code
        self.close_calls.append({"code": code, "message": message})
        return True

    def exception(self):
        return None


class _Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def _text(payload):
    m = MagicMock()
    m.type = WSMsgType.TEXT
    m.json.return_value = payload
    return m


def _request(remote="127.0.0.1"):
    r = MagicMock()
    r.remote = remote
    r.path = "/beatify/ws"
    r.headers = {"User-Agent": "pytest"}
    return r


async def _run(handler, ws, clock=None):
    with (
        patch(
            "custom_components.beatify.server.websocket.web.WebSocketResponse",
            return_value=ws,
        ),
        patch.object(ws_module, "_clock", clock or _Clock()),
    ):
        await handler.handle(_request())


def _recording_handler():
    """A handler whose dispatch only records what reached it."""
    h = BeatifyWebSocketHandler(MagicMock(), browser_clients=BrowserClientRegistry())
    seen: list[dict] = []

    async def record(_ws, data):
        seen.append(data)

    h._handle_message = record
    return h, seen


def _game_handler():
    hass = MagicMock()
    gs = make_game_state()
    gs.create_game(
        playlists=["t.json"],
        songs=make_songs(3),
        media_player="media_player.x",
        base_url="http://h",
    )
    hass.data = {DOMAIN: {"game": gs}}
    h = BeatifyWebSocketHandler(hass, browser_clients=BrowserClientRegistry())
    h.broadcast_state = AsyncMock()
    h.broadcast = AsyncMock()
    h.debounced_broadcast_state = AsyncMock()
    return h, gs


# ---------------------------------------------------------------------------
# Validation at the dispatch boundary
# ---------------------------------------------------------------------------


class TestFrameShape:
    @pytest.mark.parametrize("payload", [[], "x", 1, None, True, [{"type": "join"}]])
    def test_non_object_frames_are_invalid(self, payload):
        assert _invalid_frame_reason(payload) is not None

    @pytest.mark.parametrize(
        "field",
        [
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
        ],
    )
    @pytest.mark.parametrize("bad", [1, 1.5, [], {}, True])
    def test_non_string_fields_are_invalid(self, field, bad):
        assert _invalid_frame_reason({"type": "join", field: bad}) is not None

    def test_null_string_field_counts_as_absent(self):
        frame = {"type": "reconnect", "session_id": None}
        assert _invalid_frame_reason(frame) is None
        assert "session_id" not in frame

    def test_real_client_frames_pass(self):
        # The shapes the shipped JS sends (player-core.js, player-game.js,
        # admin.js); none may be refused.
        for frame in (
            {"type": "join", "name": "Alice"},
            {"type": "join", "name": "Host", "is_admin": True, "ha_token": "t"},
            {"type": "reconnect", "session_id": "abc"},
            {"type": "submit", "year": 1985, "bet": True},
            {"type": "artist_guess", "artist": "U96"},
            {"type": "movie_guess", "movie": "Das Boot"},
            {"type": "title_artist_guess", "title": "Das Boot", "artist": "U96"},
            {"type": "steal", "target": "Bob"},
            {"type": "reaction", "emoji": "🔥"},
            {"type": "admin", "action": "kick_player", "player_name": "Bob"},
            {"type": "admin", "action": "set_volume", "direction": "up"},
            {"type": "playback_register", "role": "tv", "claim": True},
            {"type": "ping"},
        ):
            assert _invalid_frame_reason(dict(frame)) is None, frame


class TestRejectedAtTheBoundary:
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "payload",
        [
            [],
            "x",
            {"type": "join", "name": 1},
            {"type": "artist_guess", "artist": ["a"]},
            {"type": "movie_guess", "movie": {"x": 1}},
            {"type": "steal", "target": 7},
            {"type": ["admin"]},
            {"type": "admin", "action": ["start_game"]},
        ],
    )
    async def test_never_reaches_a_handler(self, payload):
        h, seen = _recording_handler()
        ws = _FakeWS([_text(payload)])
        await _run(h, ws)
        assert seen == []
        assert ws.sent == [
            {"type": "error", "code": ERR_INVALID_ACTION, "message": "Invalid message"}
        ]
        assert not ws.closed

    @pytest.mark.asyncio
    async def test_one_warning_and_no_traceback_for_many_bad_frames(self, caplog):
        h, _ = _recording_handler()
        ws = _FakeWS([_text({"type": "join", "name": 1})] * 10)
        with caplog.at_level("DEBUG", logger=ws_module.__name__):
            await _run(h, ws)
        warnings = [
            r
            for r in caplog.records
            if r.levelname == "WARNING" and "Rejected" in r.getMessage()
        ]
        assert len(warnings) == 1
        assert not any(r.exc_info for r in caplog.records)
        assert not any(r.levelname == "ERROR" for r in caplog.records)

    @pytest.mark.asyncio
    async def test_join_with_numeric_name_on_a_real_game(self, caplog):
        # The finding: lifecycle.py ``data.get("name", "").strip()`` raised and
        # _dispatch_message logged the traceback.
        h, gs = _game_handler()
        ws = _FakeWS([_text({"type": "join", "name": 1})])
        with caplog.at_level("WARNING"):
            await _run(h, ws)
        assert gs.players == {}
        assert not any(r.exc_info for r in caplog.records)

    @pytest.mark.asyncio
    async def test_valid_frame_after_a_bad_one_still_dispatches(self):
        h, seen = _recording_handler()
        ws = _FakeWS([_text([]), _text({"type": "ping"})])
        await _run(h, ws)
        assert seen == [{"type": "ping"}]

    @pytest.mark.asyncio
    async def test_join_still_needs_no_game_id(self):
        # The JS join frame is {type, name} (+ is_admin/ha_token); the
        # boundary must not start requiring anything else.
        h, gs = _game_handler()
        ws = _FakeWS([_text({"type": "join", "name": "Alice"})])
        await _run(h, ws)
        assert [p.name for p in gs.players.values()] == ["Alice"]


# ---------------------------------------------------------------------------
# Token bucket
# ---------------------------------------------------------------------------


class TestFrameBudget:
    def test_burst_is_accepted_then_frames_drop(self):
        b = _FrameBudget(0.0)
        assert all(b.take(0.0) for _ in range(int(b.BURST)))
        assert not b.take(0.0)

    def test_refills_at_rate(self):
        b = _FrameBudget(0.0)
        for _ in range(int(b.BURST)):
            b.take(0.0)
        assert b.take(1.0 / b.RATE)

    def test_sustained_rate_at_the_limit_never_drops(self):
        b = _FrameBudget(0.0)
        t = 0.0
        for _ in range(2000):
            t += 1.0 / b.RATE
            assert b.take(t)

    def test_drops_forgiven_after_a_pause(self):
        b = _FrameBudget(0.0)
        for _ in range(int(b.BURST) + 10):
            b.take(0.0)
        assert b.drops == 10
        b.take(10.0)  # long pause: bucket full again
        assert b.drops == 0
        assert not b.abusive


class TestSocketBudget:
    @pytest.mark.asyncio
    async def test_flood_is_closed_with_policy_violation(self, caplog):
        h, seen = _recording_handler()
        frames = [_text({"type": "get_state"})] * 1000
        ws = _FakeWS(frames)  # clock does not move: an instant flood
        with caplog.at_level("WARNING", logger=ws_module.__name__):
            await _run(h, ws)
        assert ws.closed
        assert ws.close_code == WSCloseCode.POLICY_VIOLATION
        assert len(seen) == int(_FrameBudget.BURST)
        assert ws.delivered == int(_FrameBudget.BURST) + _FrameBudget.ABUSE_DROPS
        # One "dropping" warning and one "closing" warning, not one per frame.
        warnings = [
            r
            for r in caplog.records
            if r.levelname == "WARNING" and "frames/s" in r.getMessage()
        ]
        assert len(warnings) == 2

    @pytest.mark.asyncio
    async def test_sustained_flood_just_over_the_rate_is_closed(self):
        h, seen = _recording_handler()
        clock = _Clock()
        # 25 frames/s for 30 s against a 20/s budget.
        ws = _FakeWS([_text({"type": "get_state"})] * 750, clock=clock, step=1 / 25)
        await _run(h, ws, clock)
        assert ws.closed
        assert ws.close_code == WSCloseCode.POLICY_VIOLATION

    @pytest.mark.asyncio
    async def test_short_burst_over_budget_drops_but_keeps_the_socket(self):
        h, seen = _recording_handler()
        n = int(_FrameBudget.BURST) + 10
        ws = _FakeWS([_text({"type": "ping"})] * n)
        await _run(h, ws)
        assert not ws.closed
        assert len(seen) == int(_FrameBudget.BURST)

    @pytest.mark.asyncio
    async def test_bad_frames_count_against_the_budget(self):
        h, _ = _recording_handler()
        ws = _FakeWS([_text([])] * 1000)
        await _run(h, ws)
        assert ws.closed
        assert ws.close_code == WSCloseCode.POLICY_VIOLATION


# ---------------------------------------------------------------------------
# Normal play is unaffected
# ---------------------------------------------------------------------------


class TestNormalPlay:
    @pytest.mark.asyncio
    async def test_fast_guessing_for_a_whole_round(self):
        # A race guesser typing and submitting ten times a second, plus a
        # ping every 5 s, for two minutes: nothing dropped, nothing closed.
        h, seen = _recording_handler()
        clock = _Clock()
        frames = []
        for i in range(1200):
            if i % 50 == 0:
                frames.append(_text({"type": "ping"}))
            frames.append(
                _text(
                    {
                        "type": "title_artist_race_guess",
                        "title": f"t{i}",
                        "artist": "a",
                    }
                )
            )
        ws = _FakeWS(frames, clock=clock, step=0.1)
        await _run(h, ws, clock)
        assert not ws.closed
        assert len(seen) == len(frames)

    @pytest.mark.asyncio
    async def test_opening_burst_of_a_page_is_accepted(self):
        # A page opening sends its first frames together, without gaps:
        # register, join/reconnect, get_state, onboarded, ping, ...
        h, seen = _recording_handler()
        opening = [
            {"type": "playback_register", "role": "tv"},
            {"type": "reconnect", "session_id": "s"},
            {"type": "get_state"},
            {"type": "player_onboarded"},
            {"type": "ping"},
        ] * 4
        ws = _FakeWS([_text(dict(f)) for f in opening])
        await _run(h, ws)
        assert not ws.closed
        assert len(seen) == len(opening)

    @pytest.mark.asyncio
    async def test_reconnect_storm_each_socket_has_its_own_budget(self):
        # A whole party reconnecting at once (Wi-Fi blip): every socket sends
        # its opening frames in the same instant. Budgets are per socket, so
        # none of them is dropped or closed.
        h, seen = _recording_handler()
        clock = _Clock()
        h.RATE_LIMIT_CONNECTIONS = 10_000  # this test is about frames
        sockets = []
        for i in range(MAX_PLAYERS + 2):  # players + TV + admin
            ws = _FakeWS(
                [
                    _text({"type": "reconnect", "session_id": f"s{i}"}),
                    _text({"type": "get_state"}),
                    _text({"type": "ping"}),
                ]
            )
            await _run(h, ws, clock)
            sockets.append(ws)
        assert not any(ws.closed for ws in sockets)
        assert len(seen) == 3 * len(sockets)

    @pytest.mark.asyncio
    async def test_host_tapping_fast_is_accepted(self):
        # Volume taps as fast as a thumb goes (~8/s) for ten seconds.
        h, seen = _recording_handler()
        clock = _Clock()
        frames = [
            _text({"type": "admin", "action": "set_volume", "direction": "up"})
        ] * 80
        ws = _FakeWS(frames, clock=clock, step=0.125)
        await _run(h, ws, clock)
        assert not ws.closed
        assert len(seen) == 80
