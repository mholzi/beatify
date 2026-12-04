"""Tests for the title/artist guess WS handler (#1180).

Regression guard: the handler must mark the player as *submitted* (not just
set ``has_title_artist_guess``) so the scoring path (which gates on
``player.submitted``) banks the title+artist points and early-reveal can fire.
These drive the real ``handle_title_artist_guess`` and never set
``submitted`` by hand — the handler must do it.
"""

from __future__ import annotations

from custom_components.beatify.services.playback import BrowserClientRegistry

from unittest.mock import AsyncMock, MagicMock

from custom_components.beatify.const import (
    ARTIST_POINTS,
    DOMAIN,
    ERR_FROZEN,
    ERR_ROUND_EXPIRED,
    MAX_GUESS_LEN,
    TITLE_POINTS,
)
from custom_components.beatify.game.state import GamePhase
from tests.conftest import make_game_state, make_songs

from custom_components.beatify.server.websocket import (  # isort: skip
    BeatifyWebSocketHandler,
)


def _ta_songs(n: int = 3) -> list[dict]:
    songs = make_songs(n)
    for i, s in enumerate(songs):
        s["title"] = f"Real Title {i}"
        s["artist"] = f"Real Artist {i}"
    return songs


def _stub_media_service() -> MagicMock:
    svc = MagicMock()
    svc.is_available.return_value = True
    svc.play_song = AsyncMock(return_value=True)
    svc.verify_responsive = AsyncMock(return_value=(True, None))
    return svc


def _make_handler_game():
    mock_hass = MagicMock()
    gs = make_game_state()
    gs.create_game(
        playlists=["t.json"],
        songs=_ta_songs(3),
        media_player="media_player.x",
        base_url="http://h",
        title_artist_mode=True,
    )
    # After create_game, which nulls _media_player_service for a fresh game (#1526).
    gs._media_player_service = _stub_media_service()
    gs.platform = "music_assistant"  # skip the verify_responsive branch
    mock_hass.data = {DOMAIN: {"game": gs}}
    handler = BeatifyWebSocketHandler(
        mock_hass, browser_clients=BrowserClientRegistry()
    )
    handler.broadcast_state = AsyncMock()
    handler.broadcast = AsyncMock()
    handler.debounced_broadcast_state = AsyncMock()
    return handler, gs


def _ws() -> AsyncMock:
    ws = AsyncMock()
    ws.send_json = AsyncMock()
    ws.closed = False
    ws.close = AsyncMock()
    return ws


class TestTitleArtistGuessMarksSubmitted:
    async def test_exact_guess_marks_submitted_and_scores_full_points(self):
        """A correct title+artist guess via the real handler must:

        - set ``player.submitted is True`` (handler responsibility, not test),
        - set ``player.has_title_artist_guess is True``,
        - make ``check_all_guesses_complete()`` true once the only player has
          guessed (early-reveal precondition), and
        - bank the full title+artist points (NOT 0) when the round is scored
          via the same entry point the game uses (``_score_all_players``).
        """
        handler, gs = _make_handler_game()
        ws = _ws()
        gs.add_player("Alice", ws)
        gs.get_player("Alice").connected = True
        await gs.start_round()
        assert gs.phase == GamePhase.PLAYING

        truth_title = gs.current_song["title"]
        truth_artist = gs.current_song["artist"]

        # Drive the real handler with an exact-correct title + artist.
        await handler._handle_message(
            ws,
            {
                "type": "title_artist_guess",
                "title": truth_title,
                "artist": truth_artist,
            },
        )

        player = gs.get_player("Alice")
        assert player.has_title_artist_guess is True
        # The bug: the handler never set these, so scoring + early reveal break.
        assert player.submitted is True
        assert player.submission_time is not None

        # Early-reveal precondition: the only active player has guessed.
        assert gs.check_all_guesses_complete() is True
        assert gs.all_submitted() is True

        # Score the round via the same loop the game uses.
        gs._score_all_players(None, list(gs.players.values()))
        assert player.round_score == TITLE_POINTS + ARTIST_POINTS
        assert player.round_score != 0

        gs._cancel_auto_advance()

    async def test_two_players_complete_triggers_all_submitted(self):
        """Early reveal needs *every* active player marked submitted."""
        handler, gs = _make_handler_game()
        alice_ws, bob_ws = _ws(), _ws()
        gs.add_player("Alice", alice_ws)
        gs.add_player("Bob", bob_ws)
        for p in gs.players.values():
            p.connected = True
        await gs.start_round()

        truth_title = gs.current_song["title"]
        truth_artist = gs.current_song["artist"]

        await handler._handle_message(
            alice_ws,
            {
                "type": "title_artist_guess",
                "title": truth_title,
                "artist": truth_artist,
            },
        )
        # Only one of two players has guessed yet.
        assert gs.check_all_guesses_complete() is False

        await handler._handle_message(
            bob_ws,
            {
                "type": "title_artist_guess",
                "title": truth_title,
                "artist": truth_artist,
            },
        )
        assert gs.get_player("Alice").submitted is True
        assert gs.get_player("Bob").submitted is True
        assert gs.check_all_guesses_complete() is True

        gs._cancel_auto_advance()


class TestGuessTruncatedAtIngest:
    """#1581: oversized guesses must be capped at the WS ingest boundary,
    before _handle_message dispatches to any guess handler — so a multi-MB
    string never flows through classification / storage / rebroadcast.
    """

    async def test_oversized_title_artist_truncated_before_dispatch(self):
        handler, gs = _make_handler_game()
        ws = _ws()
        gs.add_player("Alice", ws)
        gs.get_player("Alice").connected = True
        await gs.start_round()

        # Capture what the dispatched handler actually receives.
        received: dict = {}

        async def _spy(_handler, _ws, data, _gs):
            received["title"] = data["title"]
            received["artist"] = data["artist"]

        handler._message_handlers["title_artist_guess"] = _spy

        await handler._handle_message(
            ws,
            {
                "type": "title_artist_guess",
                "title": "x" * (MAX_GUESS_LEN + 5000),
                "artist": "y" * (MAX_GUESS_LEN + 5000),
            },
        )

        # The handler saw the already-truncated values — capping happened at ingest.
        assert len(received["title"]) == MAX_GUESS_LEN
        assert len(received["artist"]) == MAX_GUESS_LEN

        gs._cancel_auto_advance()

    async def test_at_cap_guess_passed_through_unchanged(self):
        handler, gs = _make_handler_game()
        ws = _ws()
        gs.add_player("Alice", ws)
        gs.get_player("Alice").connected = True
        await gs.start_round()

        exact = "z" * MAX_GUESS_LEN
        data = {"type": "title_artist_guess", "title": exact, "artist": "short"}
        await handler._handle_message(ws, data)

        # A guess exactly at the cap (and a short one) are left untouched.
        assert data["title"] == exact
        assert data["artist"] == "short"

        gs._cancel_auto_advance()


class TestTitleArtistOneAttemptPerRound:
    """#2498: one title/artist attempt per player per round.

    The handler answers each attempt with its classification, so without a
    guard a player can probe the answer and have the converged guess scored as
    a first try. Mirrors the artist-challenge guard from #1660.
    """

    async def test_second_guess_is_rejected_and_does_not_overwrite(self):
        handler, gs = _make_handler_game()
        ws = _ws()
        gs.add_player("Alice", ws)
        gs.get_player("Alice").connected = True
        await gs.start_round()
        assert gs.phase == GamePhase.PLAYING

        truth_title = gs.current_song["title"]
        truth_artist = gs.current_song["artist"]

        # First attempt: deliberately wrong, so a successful overwrite would be
        # visible as a score change rather than a no-op.
        await handler._handle_message(
            ws,
            {"type": "title_artist_guess", "title": "nope", "artist": "nope"},
        )
        player = gs.get_player("Alice")
        assert player.has_title_artist_guess is True
        first_time = player.submission_time

        ws.send_json.reset_mock()

        # Second attempt: the correct answer. Must be refused.
        await handler._handle_message(
            ws,
            {
                "type": "title_artist_guess",
                "title": truth_title,
                "artist": truth_artist,
            },
        )

        sent = [c.args[0] for c in ws.send_json.call_args_list]
        assert any(m.get("type") == "error" for m in sent), sent
        # No acknowledgement, so no classification leaks back for attempt two.
        assert not any(m.get("type") == "title_artist_guess_ack" for m in sent), sent

        # The stored guess is still the first one, and the speed bonus does not
        # get a later timestamp handed to it.
        stored = gs.title_artist_challenge.guesses["Alice"]
        assert stored["title"] == "nope"
        assert stored["artist"] == "nope"
        assert player.submission_time == first_time

    async def test_flag_is_cleared_between_rounds(self):
        """The lock is per round — round two must accept a guess again."""
        handler, gs = _make_handler_game()
        ws = _ws()
        gs.add_player("Alice", ws)
        gs.get_player("Alice").connected = True
        await gs.start_round()

        await handler._handle_message(
            ws,
            {"type": "title_artist_guess", "title": "a", "artist": "b"},
        )
        assert gs.get_player("Alice").has_title_artist_guess is True

        await gs.end_round()
        await gs.start_round()

        assert gs.get_player("Alice").has_title_artist_guess is False
        ws.send_json.reset_mock()
        await handler._handle_message(
            ws,
            {"type": "title_artist_guess", "title": "c", "artist": "d"},
        )
        sent = [c.args[0] for c in ws.send_json.call_args_list]
        assert any(m.get("type") == "title_artist_guess_ack" for m in sent), sent


class TestSabotageEnforcedInTitleArtist:
    """#3713: freeze and timer-cut hold in Title & Artist, not just year guesses."""

    async def _playing(self):
        handler, gs = _make_handler_game()
        ws = _ws()
        gs.add_player("Alice", ws)
        gs.get_player("Alice").connected = True
        await gs.start_round()
        assert gs.phase == GamePhase.PLAYING
        return handler, gs, ws

    @staticmethod
    def _guess(gs):
        return {
            "type": "title_artist_guess",
            "title": gs.current_song["title"],
            "artist": gs.current_song["artist"],
        }

    async def test_freeze_rejects_guess(self):
        handler, gs, ws = await self._playing()
        alice = gs.get_player("Alice")
        alice.sabotage_freeze_until = gs.current_time() + 60

        await handler._handle_message(ws, self._guess(gs))

        assert ws.send_json.call_args.args[0]["code"] == ERR_FROZEN
        assert alice.has_title_artist_guess is False
        assert alice.submitted is False
        gs._cancel_auto_advance()

    async def test_expired_freeze_accepts_guess(self):
        handler, gs, ws = await self._playing()
        alice = gs.get_player("Alice")
        alice.sabotage_freeze_until = gs.current_time() - 1

        await handler._handle_message(ws, self._guess(gs))

        assert alice.has_title_artist_guess is True
        gs._cancel_auto_advance()

    async def test_timer_cut_rejects_guess_after_personal_deadline(self):
        handler, gs, ws = await self._playing()
        alice = gs.get_player("Alice")
        # Personal deadline already behind us, shared deadline still ahead.
        alice.sabotage_deadline_cut_ms = int(
            (gs.deadline - gs.current_time() * 1000) + 1000
        )

        await handler._handle_message(ws, self._guess(gs))

        assert ws.send_json.call_args.args[0]["code"] == ERR_ROUND_EXPIRED
        assert alice.has_title_artist_guess is False
        gs._cancel_auto_advance()

    async def test_race_guess_is_frozen_too(self):
        handler, gs, ws = await self._playing()
        gs.title_artist_race_mode = True
        alice = gs.get_player("Alice")
        alice.sabotage_freeze_until = gs.current_time() + 60

        await handler._handle_message(
            ws,
            {
                "type": "title_artist_race_guess",
                "title": gs.current_song["title"],
                "artist": "",
            },
        )

        assert ws.send_json.call_args.args[0]["code"] == ERR_FROZEN
        gs._cancel_auto_advance()
