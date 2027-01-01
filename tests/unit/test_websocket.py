"""Tests for Beatify WebSocket handler (custom_components/beatify/server/websocket.py)."""

from __future__ import annotations

from custom_components.beatify.services.playback import BrowserClientRegistry

import asyncio
import time
from unittest.mock import AsyncMock, MagicMock

from custom_components.beatify.const import (
    DOMAIN,
    ERR_ADMIN_CANNOT_LEAVE,
    ERR_ADMIN_EXISTS,
    ERR_ALREADY_SUBMITTED,
    ERR_GAME_ENDED,
    ERR_GAME_FULL,
    ERR_GAME_NOT_STARTED,
    ERR_INVALID_ACTION,
    ERR_NAME_INVALID,
    ERR_NAME_TAKEN,
    ERR_NO_ARTIST_CHALLENGE,
    ERR_NO_MOVIE_CHALLENGE,
    ERR_NOT_ADMIN,
    ERR_NOT_IN_GAME,
    ERR_ROUND_EXPIRED,
    ERR_SESSION_NOT_FOUND,
    ERR_UNAUTHORIZED,
    YEAR_MIN,
)
from custom_components.beatify.game.serializers import year_range
from custom_components.beatify.game.state import (
    ArtistChallenge,
    GamePhase,
    GameState,
    MovieChallenge,
)
from custom_components.beatify.server.websocket import BeatifyWebSocketHandler
from tests.conftest import make_game_state, make_songs


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_handler_and_game(
    **game_kwargs,
) -> tuple[BeatifyWebSocketHandler, GameState, AsyncMock]:
    """Create a handler with a real GameState and a mock WebSocket."""
    mock_hass = MagicMock()
    game_state = make_game_state()
    songs = game_kwargs.pop("songs", make_songs(5))
    game_state.create_game(
        playlists=["test.json"],
        songs=songs,
        media_player="media_player.test",
        base_url="http://localhost:8123",
        **game_kwargs,
    )
    mock_hass.data = {DOMAIN: {"game": game_state}}

    handler = BeatifyWebSocketHandler(
        mock_hass, browser_clients=BrowserClientRegistry()
    )
    # #2638: mirror the composition root — the handler owns the admin spectator
    # socket and drops it when the game is torn down or rebuilt.
    game_state.register_reset_callback(handler.clear_admin_socket)
    mock_ws = AsyncMock()
    mock_ws.send_json = AsyncMock()
    mock_ws.closed = False
    mock_ws.close = AsyncMock()

    return handler, game_state, mock_ws


def _make_ws() -> AsyncMock:
    """Create a fresh mock WebSocket."""
    ws = AsyncMock()
    ws.send_json = AsyncMock()
    ws.closed = False
    ws.close = AsyncMock()
    return ws


# ---------------------------------------------------------------------------
# No active game
# ---------------------------------------------------------------------------


class TestNoActiveGame:
    async def test_no_game_in_hass_data(self):
        mock_hass = MagicMock()
        mock_hass.data = {}
        handler = BeatifyWebSocketHandler(
            mock_hass, browser_clients=BrowserClientRegistry()
        )
        ws = _make_ws()

        await handler._handle_message(ws, {"type": "join", "name": "Alice"})

        ws.send_json.assert_awaited_once()
        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_GAME_NOT_STARTED

    async def test_game_without_game_id(self):
        mock_hass = MagicMock()
        game_state = make_game_state()
        # game_state exists but no game_id (no create_game called)
        mock_hass.data = {DOMAIN: {"game": game_state}}
        handler = BeatifyWebSocketHandler(
            mock_hass, browser_clients=BrowserClientRegistry()
        )
        ws = _make_ws()

        await handler._handle_message(ws, {"type": "submit", "year": 1990})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_GAME_NOT_STARTED


# ---------------------------------------------------------------------------
# Join
# ---------------------------------------------------------------------------


class TestJoin:
    async def test_successful_join(self):
        handler, game_state, ws = _make_handler_and_game()

        await handler._handle_message(ws, {"type": "join", "name": "Alice"})

        assert game_state.get_player("Alice") is not None
        # Should receive join_ack, then state
        calls = ws.send_json.call_args_list
        types = [c[0][0]["type"] for c in calls]
        assert "join_ack" in types
        assert "state" in types

    async def test_join_ack_contains_session_id(self):
        handler, game_state, ws = _make_handler_and_game()

        await handler._handle_message(ws, {"type": "join", "name": "Alice"})

        join_ack = next(
            c[0][0]
            for c in ws.send_json.call_args_list
            if c[0][0]["type"] == "join_ack"
        )
        assert "session_id" in join_ack
        assert "game_id" in join_ack

    async def test_name_taken(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.add_player("Alice", _make_ws())
        ws2 = _make_ws()

        await handler._handle_message(ws2, {"type": "join", "name": "Alice"})

        msg = ws2.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_NAME_TAKEN

    async def test_empty_name(self):
        handler, game_state, ws = _make_handler_and_game()

        await handler._handle_message(ws, {"type": "join", "name": ""})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_NAME_INVALID

    async def test_game_full(self):
        handler, game_state, ws = _make_handler_and_game()
        from custom_components.beatify.const import MAX_PLAYERS

        for i in range(MAX_PLAYERS):
            game_state.add_player(f"P{i}", _make_ws())

        await handler._handle_message(ws, {"type": "join", "name": "Extra"})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_GAME_FULL

    async def test_join_ended_game(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.phase = GamePhase.END

        await handler._handle_message(ws, {"type": "join", "name": "Alice"})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_GAME_ENDED

    async def test_admin_join_sets_admin(self):
        handler, game_state, ws = _make_handler_and_game()

        await handler._handle_message(
            ws,
            {"type": "join", "name": "Host", "is_admin": True, "ha_token": "t"},
        )

        assert game_state.get_player("Host") is not None
        assert game_state.get_player("Host").is_admin is True

    async def test_admin_join_without_ha_token_rejected(self):
        """#998: an is_admin claim with no HA token is rejected."""
        handler, game_state, ws = _make_handler_and_game()

        await handler._handle_message(
            ws, {"type": "join", "name": "Host", "is_admin": True}
        )

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_UNAUTHORIZED
        assert game_state.get_player("Host") is None

    async def test_second_admin_join_rejected(self):
        handler, game_state, ws = _make_handler_and_game()
        admin_ws = _make_ws()
        game_state.add_player("Host", admin_ws)
        game_state.set_admin("Host")

        ws2 = _make_ws()
        await handler._handle_message(
            ws2,
            {"type": "join", "name": "Intruder", "is_admin": True, "ha_token": "t"},
        )

        msg = ws2.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_ADMIN_EXISTS
        # Intruder should have been removed
        assert game_state.get_player("Intruder") is None

    async def test_admin_reconnect_during_pause(self):
        handler, game_state, ws = _make_handler_and_game()
        admin_ws = _make_ws()
        game_state.add_player("Host", admin_ws)
        game_state.set_admin("Host")
        game_state.add_player("Player2", _make_ws())
        # Simulate admin disconnect and game pause
        game_state.get_player("Host").connected = False
        game_state.phase = GamePhase.PAUSED
        # #2876: only an admin-disconnect pause is lifted by the host returning.
        game_state.pause_reason = "admin_disconnected"
        game_state.disconnected_admin_name = "Host"
        game_state._previous_phase = GamePhase.PLAYING
        game_state.deadline = int(game_state._now() * 1000) + 60_000

        new_ws = _make_ws()
        await handler._handle_message(
            new_ws,
            {"type": "join", "name": "Host", "is_admin": True, "ha_token": "t"},
        )

        # Game should be resumed
        assert game_state.phase == GamePhase.PLAYING

    async def test_admin_can_reclaim_during_reveal_without_pause(self):
        """#790: existing admin reclaiming during REVEAL must not be rejected.

        Levtos's symptom: admin's WS dropped silently (no pause_game fired
        because grace period hadn't expired or didn't trigger), browser
        reconnects with same name + is_admin=True. Old code hit the
        line 113 phase!=LOBBY rejection and removed the player. Now we
        recognize a same-name admin reclaim and allow it regardless of phase.
        """
        handler, game_state, ws = _make_handler_and_game()
        admin_ws = _make_ws()
        game_state.add_player("Ben", admin_ws)
        game_state.set_admin("Ben")
        # Simulate the WS drop that triggers Levtos's flow: connected=False
        # but no pause yet (grace period running or never fired).
        game_state.get_player("Ben").connected = False
        game_state.phase = GamePhase.REVEAL
        assert not game_state.disconnected_admin_name

        new_ws = _make_ws()
        await handler._handle_message(
            new_ws,
            {"type": "join", "name": "Ben", "is_admin": True, "ha_token": "t"},
        )

        # Ben should still be admin, still in players, no error sent.
        assert game_state.get_player("Ben") is not None
        assert game_state.get_player("Ben").is_admin is True
        # Phase stays REVEAL — reclaim doesn't auto-resume from REVEAL
        assert game_state.phase == GamePhase.REVEAL
        # No error was sent on the new ws
        for call in new_ws.send_json.call_args_list:
            payload = call[0][0]
            assert payload.get("type") != "error"

    async def test_new_admin_still_rejected_during_reveal(self):
        """#790: only the existing admin can reclaim during non-LOBBY phases.

        Someone else trying to claim admin must still be rejected — the
        reclaim allowance only applies when the joining name matches the
        current admin record.
        """
        handler, game_state, ws = _make_handler_and_game()
        admin_ws = _make_ws()
        game_state.add_player("Ben", admin_ws)
        game_state.set_admin("Ben")
        game_state.phase = GamePhase.REVEAL

        intruder_ws = _make_ws()
        await handler._handle_message(
            intruder_ws,
            {"type": "join", "name": "Intruder", "is_admin": True, "ha_token": "t"},
        )

        msg = intruder_ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        # Either ERR_ADMIN_EXISTS (existing admin found) or ERR_INVALID_ACTION
        # (phase check) is acceptable — both mean "no, you're not admin".
        assert msg["code"] in (ERR_ADMIN_EXISTS, ERR_INVALID_ACTION)
        assert game_state.get_player("Intruder") is None


# ---------------------------------------------------------------------------
# Submit
# ---------------------------------------------------------------------------


class TestSubmit:
    async def test_valid_submit(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.add_player("Alice", ws)
        game_state.add_player("Bob", _make_ws())
        game_state.phase = GamePhase.PLAYING
        game_state.current_song = make_songs(1)[0]
        # Set deadline far in the future
        game_state.deadline = int(game_state._now() * 1000) + 60_000
        handler.connections.add(ws)

        await handler._handle_message(ws, {"type": "submit", "year": 1985})

        assert game_state.get_player("Alice").submitted is True
        assert game_state.get_player("Alice").current_guess == 1985
        # Should receive submit_ack
        ack = next(
            c[0][0]
            for c in ws.send_json.call_args_list
            if c[0][0]["type"] == "submit_ack"
        )
        assert ack["year"] == 1985

    async def test_submit_not_in_game(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.phase = GamePhase.PLAYING

        await handler._handle_message(ws, {"type": "submit", "year": 1985})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_NOT_IN_GAME

    async def test_submit_wrong_phase(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.add_player("Alice", ws)
        game_state.phase = GamePhase.LOBBY

        await handler._handle_message(ws, {"type": "submit", "year": 1985})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_INVALID_ACTION

    async def test_submit_already_submitted(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.add_player("Alice", ws)
        game_state.phase = GamePhase.PLAYING
        game_state.deadline = int(game_state._now() * 1000) + 60_000
        game_state.get_player("Alice").submitted = True

        await handler._handle_message(ws, {"type": "submit", "year": 1985})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_ALREADY_SUBMITTED

    async def test_submit_deadline_passed(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.add_player("Alice", ws)
        game_state.phase = GamePhase.PLAYING
        # Set deadline in the past
        game_state.deadline = int(game_state._now() * 1000) - 1000

        await handler._handle_message(ws, {"type": "submit", "year": 1985})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_ROUND_EXPIRED

    async def test_submit_year_too_low(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.add_player("Alice", ws)
        game_state.phase = GamePhase.PLAYING
        game_state.deadline = int(game_state._now() * 1000) + 60_000

        await handler._handle_message(ws, {"type": "submit", "year": YEAR_MIN - 1})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_INVALID_ACTION

    async def test_submit_year_too_high(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.add_player("Alice", ws)
        game_state.phase = GamePhase.PLAYING
        game_state.deadline = int(game_state._now() * 1000) + 60_000

        too_high = year_range(game_state)["max"] + 1
        await handler._handle_message(ws, {"type": "submit", "year": too_high})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_INVALID_ACTION

    async def test_submit_non_integer_year(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.add_player("Alice", ws)
        game_state.phase = GamePhase.PLAYING
        game_state.deadline = int(game_state._now() * 1000) + 60_000

        await handler._handle_message(ws, {"type": "submit", "year": "abc"})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_INVALID_ACTION

    async def test_submit_with_bet(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.add_player("Alice", ws)
        game_state.add_player("Bob", _make_ws())
        game_state.phase = GamePhase.PLAYING
        game_state.current_song = make_songs(1)[0]
        game_state.deadline = int(game_state._now() * 1000) + 60_000
        handler.connections.add(ws)

        await handler._handle_message(ws, {"type": "submit", "year": 1985, "bet": True})

        assert game_state.get_player("Alice").bet is True


# ---------------------------------------------------------------------------
# Reconnect
# ---------------------------------------------------------------------------


class TestReconnect:
    async def test_successful_reconnect(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.add_player("Alice", ws)
        session_id = game_state.get_player("Alice").session_id
        game_state.get_player("Alice").connected = False

        new_ws = _make_ws()
        await handler._handle_message(
            new_ws, {"type": "reconnect", "session_id": session_id}
        )

        # Should receive reconnect_ack and state
        types = [c[0][0]["type"] for c in new_ws.send_json.call_args_list]
        assert "reconnect_ack" in types
        assert "state" in types
        assert game_state.get_player("Alice").connected is True
        assert game_state.get_player("Alice").ws is new_ws

    async def test_reconnect_no_session_id(self):
        handler, game_state, ws = _make_handler_and_game()

        await handler._handle_message(ws, {"type": "reconnect"})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_SESSION_NOT_FOUND

    async def test_reconnect_invalid_session_id(self):
        handler, game_state, ws = _make_handler_and_game()

        await handler._handle_message(ws, {"type": "reconnect", "session_id": "bogus"})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_SESSION_NOT_FOUND

    async def test_reconnect_ended_game(self):
        """#2947: a session reconnects on the podium and gets the END state.

        It used to be refused with GAME_ENDED, which left a guest whose tab
        reloaded during the podium without a socket, so the rematch never
        reached their phone.
        """
        handler, game_state, ws = _make_handler_and_game()
        game_state.add_player("Alice", ws)
        alice = game_state.get_player("Alice")
        session_id = alice.session_id
        alice.connected = False
        game_state.phase = GamePhase.END

        new_ws = _make_ws()
        await handler._handle_message(
            new_ws, {"type": "reconnect", "session_id": session_id}
        )

        sent = [c[0][0] for c in new_ws.send_json.call_args_list]
        assert sent[0]["type"] == "reconnect_ack"
        assert sent[0]["name"] == "Alice"
        states = [m for m in sent if m["type"] == "state"]
        assert states and states[0]["phase"] == "END"
        assert not any(m.get("code") == ERR_GAME_ENDED for m in sent)
        assert alice.connected is True
        assert alice.ws is new_ws


# ---------------------------------------------------------------------------
# Leave
# ---------------------------------------------------------------------------


class TestLeave:
    async def test_player_leave(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.add_player("Alice", ws)
        handler.connections.add(ws)

        await handler._handle_message(ws, {"type": "leave"})

        # Player should be removed
        assert game_state.get_player("Alice") is None
        # Should receive "left" message
        left_msg = next(
            c[0][0] for c in ws.send_json.call_args_list if c[0][0]["type"] == "left"
        )
        assert left_msg["type"] == "left"

    async def test_admin_cannot_leave(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.add_player("Host", ws)
        game_state.set_admin("Host")

        await handler._handle_message(ws, {"type": "leave"})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_ADMIN_CANNOT_LEAVE
        # Admin should still be in game
        assert game_state.get_player("Host") is not None

    async def test_leave_unknown_player_silent(self):
        handler, game_state, ws = _make_handler_and_game()
        # ws is not associated with any player

        await handler._handle_message(ws, {"type": "leave"})

        # Should not crash, no messages sent
        ws.send_json.assert_not_awaited()


# ---------------------------------------------------------------------------
# Steal
# ---------------------------------------------------------------------------


class TestSteal:
    async def test_steal_not_in_game(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.phase = GamePhase.PLAYING

        await handler._handle_message(ws, {"type": "steal", "target": "Bob"})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_NOT_IN_GAME

    async def test_steal_no_target(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.add_player("Alice", ws)
        game_state.phase = GamePhase.PLAYING

        await handler._handle_message(ws, {"type": "steal"})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_INVALID_ACTION

    async def test_successful_steal(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.add_player("Alice", ws)
        game_state.add_player("Bob", _make_ws())
        game_state.phase = GamePhase.PLAYING
        game_state.get_player("Alice").steal_available = True
        game_state.get_player("Bob").submitted = True
        game_state.get_player("Bob").current_guess = 1990
        handler.connections.add(ws)

        await handler._handle_message(ws, {"type": "steal", "target": "Bob"})

        ack = next(
            c[0][0]
            for c in ws.send_json.call_args_list
            if c[0][0]["type"] == "steal_ack"
        )
        assert ack["success"] is True
        assert ack["year"] == 1990


# ---------------------------------------------------------------------------
# Artist guess
# ---------------------------------------------------------------------------


class TestArtistGuess:
    async def test_artist_guess_wrong_phase(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.phase = GamePhase.REVEAL

        await handler._handle_message(
            ws, {"type": "artist_guess", "artist": "The Beatles"}
        )

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_INVALID_ACTION

    async def test_artist_guess_not_in_game(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.phase = GamePhase.PLAYING

        await handler._handle_message(
            ws, {"type": "artist_guess", "artist": "The Beatles"}
        )

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_NOT_IN_GAME

    async def test_artist_guess_no_challenge(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.add_player("Alice", ws)
        game_state.phase = GamePhase.PLAYING
        game_state.artist_challenge = None

        await handler._handle_message(
            ws, {"type": "artist_guess", "artist": "The Beatles"}
        )

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_NO_ARTIST_CHALLENGE

    async def test_artist_guess_empty_artist(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.add_player("Alice", ws)
        game_state.phase = GamePhase.PLAYING
        game_state.artist_challenge = ArtistChallenge(
            correct_artist="A", options=["A", "B"]
        )

        await handler._handle_message(ws, {"type": "artist_guess", "artist": ""})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_INVALID_ACTION

    async def test_artist_guess_success(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.add_player("Alice", ws)
        game_state.phase = GamePhase.PLAYING
        game_state.artist_challenge = ArtistChallenge(
            correct_artist="Artist 0", options=["Artist 0", "Other"]
        )
        game_state.artist_challenge_enabled = True
        handler.connections.add(ws)

        # Mock submit_artist_guess to return a controlled result
        game_state.submit_artist_guess = MagicMock(
            return_value={"correct": True, "first": True, "winner": "Alice"}
        )

        await handler._handle_message(
            ws, {"type": "artist_guess", "artist": "Artist 0"}
        )

        ack = next(
            c[0][0]
            for c in ws.send_json.call_args_list
            if c[0][0]["type"] == "artist_guess_ack"
        )
        assert ack["correct"] is True
        assert ack["first"] is True

    async def test_artist_guess_already_guessed(self):
        """A second artist guess in the same round is rejected (#1660).

        The challenge is multiple-choice with broadcast options, so without a
        one-guess-per-player guard a player could brute-force the bonus. The
        guard must short-circuit before scoring.
        """
        handler, game_state, ws = _make_handler_and_game()
        game_state.add_player("Alice", ws)
        game_state.phase = GamePhase.PLAYING
        game_state.artist_challenge = ArtistChallenge(
            correct_artist="A", options=["A", "B"]
        )
        player = game_state.get_player_by_ws(ws)
        player.has_artist_guess = True
        game_state.submit_artist_guess = MagicMock()

        await handler._handle_message(ws, {"type": "artist_guess", "artist": "B"})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_INVALID_ACTION
        game_state.submit_artist_guess.assert_not_called()


# ---------------------------------------------------------------------------
# Movie guess
# ---------------------------------------------------------------------------


class TestMovieGuess:
    async def test_movie_guess_wrong_phase(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.phase = GamePhase.REVEAL

        await handler._handle_message(ws, {"type": "movie_guess", "movie": "Grease"})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_INVALID_ACTION

    async def test_movie_guess_not_in_game(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.phase = GamePhase.PLAYING

        await handler._handle_message(ws, {"type": "movie_guess", "movie": "Grease"})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_NOT_IN_GAME

    async def test_movie_guess_no_challenge(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.add_player("Alice", ws)
        game_state.phase = GamePhase.PLAYING
        game_state.movie_challenge = None

        await handler._handle_message(ws, {"type": "movie_guess", "movie": "Grease"})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_NO_MOVIE_CHALLENGE

    async def test_movie_guess_empty_movie(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.add_player("Alice", ws)
        game_state.phase = GamePhase.PLAYING
        game_state.movie_challenge = MovieChallenge(
            correct_movie="A", options=["A", "B"]
        )

        await handler._handle_message(ws, {"type": "movie_guess", "movie": "  "})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_INVALID_ACTION

    async def test_movie_guess_success(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.add_player("Alice", ws)
        game_state.phase = GamePhase.PLAYING
        game_state.movie_challenge = MovieChallenge(
            correct_movie="Grease", options=["Grease", "Footloose"]
        )
        handler.connections.add(ws)

        game_state.submit_movie_guess = MagicMock(
            return_value={
                "correct": True,
                "already_guessed": False,
                "rank": 1,
                "bonus": 5,
            }
        )

        await handler._handle_message(ws, {"type": "movie_guess", "movie": "Grease"})

        ack = next(
            c[0][0]
            for c in ws.send_json.call_args_list
            if c[0][0]["type"] == "movie_guess_ack"
        )
        assert ack["correct"] is True
        assert ack["rank"] == 1
        assert ack["bonus"] == 5


# ---------------------------------------------------------------------------
# Get state
# ---------------------------------------------------------------------------


class TestGetState:
    async def test_get_state_returns_state(self):
        handler, game_state, ws = _make_handler_and_game()

        await handler._handle_message(ws, {"type": "get_state"})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "state"
        assert "phase" in msg


# ---------------------------------------------------------------------------
# Unknown message type
# ---------------------------------------------------------------------------


class TestUnknownMessage:
    async def test_unknown_type_does_not_crash(self):
        handler, game_state, ws = _make_handler_and_game()

        # Should not raise
        await handler._handle_message(ws, {"type": "bogus_type"})

        # No error sent to client for unknown types (just logged)
        ws.send_json.assert_not_awaited()


# ---------------------------------------------------------------------------
# Admin connect (Issue #477)
# ---------------------------------------------------------------------------


class TestAdminConnect:
    """Tests for admin spectator WebSocket connection."""

    async def test_valid_token_stores_ws_and_sends_ack(self):
        handler, game_state, ws = _make_handler_and_game()
        handler.connections.add(ws)
        # #998: admin_connect is gated by an HA access token. The mock hass'
        # auth manager returns a truthy refresh token for any string.

        await handler._handle_message(
            ws, {"type": "admin_connect", "ha_token": "valid-ha-token"}
        )

        assert handler.admin_ws is ws
        # First call: ack, second call: state
        calls = ws.send_json.call_args_list
        assert calls[0][0][0]["type"] == "admin_connect_ack"
        assert calls[0][0][0]["game_id"] == game_state.game_id
        assert calls[1][0][0]["type"] == "state"

    async def test_invalid_token_rejected(self):
        handler, game_state, ws = _make_handler_and_game()
        # #998: HA rejects the access token — auth manager returns None.
        handler.hass.auth.async_validate_access_token = MagicMock(return_value=None)

        await handler._handle_message(
            ws, {"type": "admin_connect", "ha_token": "wrong-token"}
        )

        assert handler.admin_ws is None
        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_UNAUTHORIZED

    async def test_missing_token_rejected(self):
        handler, game_state, ws = _make_handler_and_game()

        await handler._handle_message(ws, {"type": "admin_connect"})

        assert handler.admin_ws is None
        msg = ws.send_json.call_args[0][0]
        assert msg["code"] == ERR_UNAUTHORIZED

    async def test_admin_command_from_admin_ws(self):
        """Admin spectator (not a player) can send admin commands.

        We test with set_volume since start_game requires a media player.
        The key assertion is that the command is NOT rejected with NOT_ADMIN.
        """
        handler, game_state, ws = _make_handler_and_game()
        handler.connections.add(ws)

        # #998: admin_connect is gated by an HA access token. The mock hass'
        # auth manager returns a truthy refresh token for any string.
        await handler._handle_message(
            ws, {"type": "admin_connect", "ha_token": "valid-ha-token"}
        )
        ws.send_json.reset_mock()

        # Transition to PLAYING so set_volume makes sense
        game_state.phase = GamePhase.PLAYING

        # Send admin command from spectator WS
        await handler._handle_message(
            ws, {"type": "admin", "action": "set_volume", "direction": "up"}
        )

        # Should NOT get ERR_NOT_ADMIN
        for call in ws.send_json.call_args_list:
            msg = call[0][0]
            if msg.get("type") == "error":
                assert msg["code"] != ERR_NOT_ADMIN

    async def test_non_admin_ws_rejected(self):
        """Regular WS that didn't admin_connect cannot send admin commands."""
        handler, game_state, ws = _make_handler_and_game()

        await handler._handle_message(ws, {"type": "admin", "action": "start_game"})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_NOT_ADMIN

    async def test_disconnect_clears_admin_ws(self):
        handler, game_state, ws = _make_handler_and_game()
        handler.admin_ws = ws

        await handler._handle_disconnect(ws)

        assert handler.admin_ws is None

    async def test_game_reset_clears_admin_ws(self):
        """#2638: the teardown still drops the socket — via the reset callback."""
        handler, game_state, ws = _make_handler_and_game()
        handler.admin_ws = ws

        game_state._reset_game_internals()

        assert handler.admin_ws is None


class TestBroadcastDebounceSupersede:
    """#1763: an immediate broadcast supersedes any pending debounced one."""

    async def test_immediate_broadcast_cancels_pending_debounce(self):
        # A queued in-round progress frame must not land a redundant broadcast
        # right after a phase-transition frame fires an immediate one.
        handler, game_state, ws = _make_handler_and_game()
        await handler.debounced_broadcast_state()
        pending = handler._broadcast_debounce_task
        assert pending is not None and not pending.done()

        await handler.broadcast_state()
        # Let the loop process the requested cancellation.
        await asyncio.sleep(0)

        assert pending.cancelled()

    async def test_debounced_task_completes_without_self_cancel(self):
        # The supersede-cancel in broadcast_state must guard against cancelling
        # the debounce task from inside its own run — otherwise the delayed
        # broadcast would cancel itself and never send.
        handler, game_state, ws = _make_handler_and_game()
        handler._broadcast_debounce_delay = 0
        await handler.debounced_broadcast_state()
        task = handler._broadcast_debounce_task
        await asyncio.sleep(0)  # let the delayed broadcast run
        await task
        assert task.done() and not task.cancelled()


class TestPlayerOnboarded:
    """Tests for player_onboarded WebSocket handler (v3.2.0-rc30)."""

    async def test_onboarded_field_defaults_false(self):
        """New players start with onboarded=False."""
        handler, game_state, ws = _make_handler_and_game()
        await handler._handle_message(ws, {"type": "join", "name": "Alice"})
        alice = game_state.get_player("Alice")
        assert alice is not None
        assert alice.onboarded is False

    async def test_players_state_includes_onboarded(self):
        """get_players_state() includes the onboarded flag for the host view."""
        handler, game_state, ws = _make_handler_and_game()
        await handler._handle_message(ws, {"type": "join", "name": "Alice"})
        # `.registry` attribute was renamed `_player_registry` (now private).
        # Use the public accessor on GameState which delegates to it.
        rows = game_state.get_players_state()
        assert any("onboarded" in row for row in rows)
        alice_row = next(r for r in rows if r["name"] == "Alice")
        assert alice_row["onboarded"] is False

    async def test_player_onboarded_flips_flag(self):
        """Sending player_onboarded flips the player's flag to True."""
        handler, game_state, ws = _make_handler_and_game()
        await handler._handle_message(ws, {"type": "join", "name": "Alice"})
        alice = game_state.get_player("Alice")
        assert alice.onboarded is False

        await handler._handle_message(ws, {"type": "player_onboarded"})
        assert alice.onboarded is True

    async def test_player_onboarded_idempotent(self):
        """Re-sending player_onboarded for an already-onboarded player is a no-op."""
        handler, game_state, ws = _make_handler_and_game()
        await handler._handle_message(ws, {"type": "join", "name": "Alice"})

        await handler._handle_message(ws, {"type": "player_onboarded"})
        alice = game_state.get_player("Alice")
        assert alice.onboarded is True

        # Second call should not error and should not change anything observable.
        await handler._handle_message(ws, {"type": "player_onboarded"})
        assert alice.onboarded is True

    async def test_player_onboarded_unknown_ws_noop(self):
        """Sending player_onboarded from a WS not bound to any player does not raise."""
        handler, game_state, _ = _make_handler_and_game()
        ghost_ws = _make_ws()
        # Should not raise even though no player is associated with ghost_ws.
        await handler._handle_message(ghost_ws, {"type": "player_onboarded"})

    async def test_player_onboarded_broadcasts_state(self):
        """State broadcast fires when the flag flips so the host sees LEARNING→READY."""
        handler, game_state, ws = _make_handler_and_game()
        await handler._handle_message(ws, {"type": "join", "name": "Alice"})
        handler.broadcast = AsyncMock()

        await handler._handle_message(ws, {"type": "player_onboarded"})
        assert handler.broadcast.await_count >= 1

    async def test_player_onboarded_persists_through_round_reset(self):
        """onboarded must NOT reset on per-round state reset."""
        handler, game_state, ws = _make_handler_and_game()
        await handler._handle_message(ws, {"type": "join", "name": "Alice"})
        await handler._handle_message(ws, {"type": "player_onboarded"})
        alice = game_state.get_player("Alice")
        assert alice.onboarded is True

        alice.reset_round()
        assert alice.onboarded is True, "onboarded must survive reset_round()"


class TestPlayerIdAlias:
    """#1664 PR-1: stable ``player_id`` alias exposed additively.

    ``player_id`` is a read-only alias of the already-existing ``session_id``.
    It stays a server-side key only: broadcast rows never carry it.
    """

    async def test_player_id_property_equals_session_id(self):
        """PlayerSession.player_id is a read-only alias of session_id."""
        handler, game_state, ws = _make_handler_and_game()
        await handler._handle_message(ws, {"type": "join", "name": "Alice"})
        alice = game_state.get_player("Alice")
        assert alice is not None
        assert alice.player_id == alice.session_id

    async def test_players_state_omits_player_id(self):
        """get_players_state() rows carry no internal player id."""
        handler, game_state, ws = _make_handler_and_game()
        await handler._handle_message(ws, {"type": "join", "name": "Alice"})
        rows = game_state.get_players_state()
        alice_row = next(r for r in rows if r["name"] == "Alice")
        assert "player_id" not in alice_row

    async def test_reveal_players_state_omits_player_id(self):
        """REVEAL-phase serializer rows carry no internal player id."""
        from custom_components.beatify.game.serializers import GameStateSerializer

        handler, game_state, ws = _make_handler_and_game()
        await handler._handle_message(ws, {"type": "join", "name": "Alice"})
        rows = GameStateSerializer.get_reveal_players_state(game_state)
        alice_row = next(r for r in rows if r["name"] == "Alice")
        assert "player_id" not in alice_row


# ---------------------------------------------------------------------------
# admin_next_round — recovery from PAUSED (#805)
# ---------------------------------------------------------------------------


class TestAdminNextRoundPausedRecovery:
    """#805: when start_round() pauses the game (e.g. MAX_SONG_RETRIES exhausted),
    admin_next_round must NOT force-end the game. Levtos's playthrough hit
    this path and saw the podium instead of a recoverable PAUSED state.
    """

    async def test_paused_after_start_round_failure_does_not_advance_to_end(self):
        """start_round → False with phase=PAUSED → keep paused, broadcast state."""
        from custom_components.beatify.server.ws_handlers import admin_next_round

        handler, game_state, ws = _make_handler_and_game()
        # Setup: REVEAL phase with more rounds remaining (last_round=False).
        game_state.phase = GamePhase.REVEAL
        game_state.last_round = False

        # Simulate the pause_game path inside start_round: returns False AND
        # transitions phase to PAUSED.
        async def fake_start_round():
            game_state.phase = GamePhase.PAUSED
            game_state.last_error_detail = "media player error"
            return False

        game_state.start_round = AsyncMock(side_effect=fake_start_round)
        game_state.advance_to_end = AsyncMock()
        handler.broadcast_state = AsyncMock()

        await admin_next_round(handler, ws, {"action": "next_round"}, game_state)

        # CRITICAL: must NOT have called advance_to_end — game stays paused.
        game_state.advance_to_end.assert_not_awaited()
        # State broadcast still fires so clients see phase=PAUSED.
        handler.broadcast_state.assert_awaited()
        assert game_state.phase == GamePhase.PAUSED

    async def test_natural_end_still_advances_to_end(self):
        """Regression guard: when start_round returns False without pausing
        (e.g. all songs exhausted, phase already END), the existing
        advance-to-end path must still fire.
        """
        from custom_components.beatify.server.ws_handlers import admin_next_round

        handler, game_state, ws = _make_handler_and_game()
        game_state.phase = GamePhase.REVEAL
        game_state.last_round = False

        # Simulate "out of songs" path: start_round sets phase=END internally
        # and returns False. (Code path at game/state.py:1141-1143.)
        async def fake_start_round():
            game_state.phase = GamePhase.END
            return False

        game_state.start_round = AsyncMock(side_effect=fake_start_round)
        game_state.advance_to_end = AsyncMock()
        game_state.finalize_game = MagicMock(return_value={})
        handler.broadcast_state = AsyncMock()

        await admin_next_round(handler, ws, {"action": "next_round"}, game_state)

        # advance_to_end IS called for the natural-end path.
        game_state.advance_to_end.assert_awaited_once()


# ---------------------------------------------------------------------------
# admin_resume_game — manual recovery from PAUSED (#805 follow-up)
# ---------------------------------------------------------------------------


class TestAdminResumeGame:
    """#805 follow-up: admin can resume from PAUSED via the recovery UI."""

    async def test_resume_from_paused_calls_resume_game(self):
        """Happy path: PAUSED + resume_game returns True → broadcast new state."""
        from custom_components.beatify.server.ws_handlers import admin_resume_game

        handler, game_state, ws = _make_handler_and_game()
        game_state.phase = GamePhase.PAUSED
        game_state.resume_game = AsyncMock(return_value=True)
        handler.broadcast_state = AsyncMock()

        await admin_resume_game(handler, ws, {"action": "resume_game"}, game_state)

        game_state.resume_game.assert_awaited_once()
        handler.broadcast_state.assert_awaited()

    async def test_resume_when_not_paused_rejects(self):
        """Defensive: resume_game from non-PAUSED phase returns ERR_INVALID_ACTION."""
        from custom_components.beatify.server.ws_handlers import admin_resume_game

        handler, game_state, ws = _make_handler_and_game()
        game_state.phase = GamePhase.PLAYING
        game_state.resume_game = AsyncMock()
        handler.broadcast_state = AsyncMock()

        await admin_resume_game(handler, ws, {"action": "resume_game"}, game_state)

        # Reject with error; no resume call, no broadcast.
        game_state.resume_game.assert_not_awaited()
        handler.broadcast_state.assert_not_awaited()
        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_INVALID_ACTION

    async def test_resume_failure_sends_error(self):
        """If resume_game returns False (no _previous_phase), surface an error."""
        from custom_components.beatify.server.ws_handlers import admin_resume_game

        handler, game_state, ws = _make_handler_and_game()
        game_state.phase = GamePhase.PAUSED
        game_state.resume_game = AsyncMock(return_value=False)
        handler.broadcast_state = AsyncMock()

        await admin_resume_game(handler, ws, {"action": "resume_game"}, game_state)

        game_state.resume_game.assert_awaited_once()
        handler.broadcast_state.assert_not_awaited()
        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_INVALID_ACTION


# ---------------------------------------------------------------------------
# admin_end_game from PAUSED — required for stuck-game escape (#805)
# ---------------------------------------------------------------------------


class TestAdminEndGameFromPaused:
    async def test_end_game_allowed_from_paused(self):
        """#805: PAUSED is a valid phase for end_game (admin's escape hatch)."""
        from custom_components.beatify.server.ws_handlers import admin_end_game

        handler, game_state, ws = _make_handler_and_game()
        game_state.phase = GamePhase.PAUSED
        game_state.stop_media = AsyncMock()
        game_state.advance_to_end = AsyncMock()
        game_state.finalize_game = MagicMock(return_value={})
        handler.broadcast_state = AsyncMock()

        await admin_end_game(handler, ws, {"action": "end_game"}, game_state)

        # advance_to_end must fire — admin's End Game button worked.
        game_state.advance_to_end.assert_awaited_once()
        handler.broadcast_state.assert_awaited()
        # No error sent.
        for call in ws.send_json.call_args_list:
            assert call[0][0].get("type") != "error"

    async def test_end_game_still_blocked_from_lobby(self):
        """Regression guard: LOBBY is still rejected (game hasn't started)."""
        from custom_components.beatify.server.ws_handlers import admin_end_game

        handler, game_state, ws = _make_handler_and_game()
        game_state.phase = GamePhase.LOBBY
        game_state.advance_to_end = AsyncMock()
        handler.broadcast_state = AsyncMock()

        await admin_end_game(handler, ws, {"action": "end_game"}, game_state)

        game_state.advance_to_end.assert_not_awaited()
        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_INVALID_ACTION


# ---------------------------------------------------------------------------
# Round-timeout watchdog
# ---------------------------------------------------------------------------


class TestRoundTimeoutWatchdog:
    """#3945: a client's `round_timeout` is a state-resync request only. The
    server round timer is the sole authority that advances PLAYING -> REVEAL."""

    async def test_never_ends_round_while_server_timer_alive(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.phase = GamePhase.PLAYING
        # Past the deadline by far more than any grace window: the old
        # handler force-ended here.
        game_state.deadline = int(time.time() * 1000) - 10_000
        game_state.end_round = AsyncMock()
        handler.broadcast_state = AsyncMock()

        await handler._handle_message(ws, {"type": "round_timeout"})

        game_state.end_round.assert_not_awaited()
        assert game_state.phase == GamePhase.PLAYING

    async def test_before_deadline_does_not_end_round(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.phase = GamePhase.PLAYING
        game_state.deadline = int(time.time() * 1000) + 60_000
        game_state.end_round = AsyncMock()

        await handler._handle_message(ws, {"type": "round_timeout"})

        game_state.end_round.assert_not_awaited()

    async def test_late_message_after_reveal_is_ignored(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.phase = GamePhase.REVEAL
        game_state.deadline = int(time.time() * 1000) - 10_000
        game_state.end_round = AsyncMock()
        handler.broadcast_state = AsyncMock()

        await handler._handle_message(ws, {"type": "round_timeout"})

        game_state.end_round.assert_not_awaited()
        assert game_state.phase == GamePhase.REVEAL

    async def test_answers_with_state_resync_to_requester_only(self):
        handler, game_state, ws = _make_handler_and_game()
        game_state.phase = GamePhase.PLAYING
        game_state.deadline = int(time.time() * 1000) - 10_000
        game_state.end_round = AsyncMock()
        handler.broadcast_state = AsyncMock()
        ws.send_json = AsyncMock()

        await handler._handle_message(ws, {"type": "round_timeout"})

        ws.send_json.assert_awaited()
        assert ws.send_json.await_args.args[0]["type"] == "state"
        handler.broadcast_state.assert_not_awaited()


# ---------------------------------------------------------------------------
# Heartbeat
# ---------------------------------------------------------------------------


class TestHeartbeat:
    """A client `ping` is answered with `pong` so the client can detect a
    half-open socket and reconnect — even between games."""

    async def test_ping_replies_pong(self):
        handler, game_state, ws = _make_handler_and_game()

        await handler._handle_message(ws, {"type": "ping"})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "pong"

    async def test_ping_answered_with_no_active_game(self):
        # The active-game guard must NOT swallow a ping — the heartbeat has
        # to keep working on the end screen and between games.
        mock_hass = MagicMock()
        mock_hass.data = {}
        handler = BeatifyWebSocketHandler(
            mock_hass, browser_clients=BrowserClientRegistry()
        )
        ws = _make_ws()

        await handler._handle_message(ws, {"type": "ping"})

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "pong"


class TestTitleArtistGuess:
    """WS handler for title/artist guess submission (#1180, Phase 3)."""

    def _playing_game(self):
        handler, game_state, ws = _make_handler_and_game(title_artist_mode=True)
        game_state.add_player("Alice", ws)
        game_state.add_player("Bob", _make_ws())
        game_state.phase = GamePhase.PLAYING
        game_state.current_song = {"title": "Imagine", "artist": "John Lennon"}
        game_state._challenge_manager.init_round(game_state.current_song)
        handler.connections.add(ws)
        return handler, game_state, ws

    async def test_valid_guess_acks_with_statuses(self):
        handler, game_state, ws = self._playing_game()

        await handler._handle_message(
            ws,
            {"type": "title_artist_guess", "title": "Imagine", "artist": "John Lennon"},
        )

        ack = next(
            c[0][0]
            for c in ws.send_json.call_args_list
            if c[0][0]["type"] == "title_artist_guess_ack"
        )
        assert ack["title_status"] == "exact"
        assert ack["artist_status"] == "exact"
        assert game_state.get_player("Alice").has_title_artist_guess is True

    async def test_empty_fields_allowed_as_skipped(self):
        handler, game_state, ws = self._playing_game()

        await handler._handle_message(
            ws, {"type": "title_artist_guess", "title": "", "artist": ""}
        )

        ack = next(
            c[0][0]
            for c in ws.send_json.call_args_list
            if c[0][0]["type"] == "title_artist_guess_ack"
        )
        assert ack["title_status"] == "skipped"
        assert ack["artist_status"] == "skipped"

    async def test_wrong_phase_rejected(self):
        handler, game_state, ws = self._playing_game()
        game_state.phase = GamePhase.REVEAL

        await handler._handle_message(
            ws, {"type": "title_artist_guess", "title": "X", "artist": "Y"}
        )

        msg = ws.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_INVALID_ACTION

    async def test_not_in_game_rejected(self):
        handler, game_state, _ws = self._playing_game()
        stranger = _make_ws()

        await handler._handle_message(
            stranger, {"type": "title_artist_guess", "title": "X", "artist": "Y"}
        )

        msg = stranger.send_json.call_args[0][0]
        assert msg["type"] == "error"
        assert msg["code"] == ERR_NOT_IN_GAME
