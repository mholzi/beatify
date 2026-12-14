"""Stealing in Title & Artist mode copies the target's whole answer (#3881).

``use_steal`` used to copy ``target.current_guess`` — a year. In Title & Artist
nobody has one, so every steal failed with TARGET_NOT_SUBMITTED while the steal
button was still on the phone. Variant 1 of the design: the steal copies the
title and the artist; year mode stays as it was; a Live-Race round has no
one-shot answer to copy, so it offers no steal.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

from custom_components.beatify.const import (
    DOMAIN,
    ERR_CANNOT_STEAL_SELF,
    ERR_INVALID_ACTION,
    ERR_TARGET_NOT_SUBMITTED,
    TITLE_POINTS,
)
from custom_components.beatify.game.state import GamePhase
from custom_components.beatify.services.playback import BrowserClientRegistry
from tests.conftest import make_game_state, make_songs

from custom_components.beatify.server.websocket import (  # isort: skip
    BeatifyWebSocketHandler,
)


def _ws() -> AsyncMock:
    ws = AsyncMock()
    ws.send_json = AsyncMock()
    ws.closed = False
    ws.close = AsyncMock()
    return ws


async def _game(*, race: bool = False):
    songs = make_songs(3)
    for i, s in enumerate(songs):
        s["title"] = f"Real Title {i}"
        s["artist"] = f"Real Artist {i}"
    mock_hass = MagicMock()
    gs = make_game_state()
    gs.create_game(
        playlists=["t.json"],
        songs=songs,
        media_player="media_player.x",
        base_url="http://h",
        title_artist_mode=True,
        title_artist_race_mode=race,
    )
    svc = MagicMock()
    svc.is_available.return_value = True
    svc.play_song = AsyncMock(return_value=True)
    svc.verify_responsive = AsyncMock(return_value=(True, None))
    gs._media_player_service = svc
    gs.platform = "music_assistant"
    mock_hass.data = {DOMAIN: {"game": gs}}
    handler = BeatifyWebSocketHandler(
        mock_hass, browser_clients=BrowserClientRegistry()
    )
    handler.broadcast_state = AsyncMock()
    handler.broadcast = AsyncMock()
    handler.debounced_broadcast_state = AsyncMock()

    ws_a, ws_b, ws_c = _ws(), _ws(), _ws()
    for name, ws in (("Alice", ws_a), ("Bob", ws_b), ("Cara", ws_c)):
        gs.add_player(name, ws)
        gs.get_player(name).connected = True
    await gs.start_round()
    assert gs.phase == GamePhase.PLAYING
    gs.get_player("Alice").steal_available = True
    return handler, gs, ws_a, ws_b


async def _bob_guesses(handler, ws_b, title: str, artist: str) -> None:
    await handler._handle_message(
        ws_b, {"type": "title_artist_guess", "title": title, "artist": artist}
    )


def _ack(ws: AsyncMock) -> dict:
    return ws.send_json.call_args.args[0]


class TestStealCopiesTitleAndArtist:
    async def test_ack_carries_the_stolen_answer(self):
        handler, gs, ws_a, ws_b = await _game()
        await _bob_guesses(handler, ws_b, gs.current_song["title"], "Wrong Artist")

        await handler._handle_message(ws_a, {"type": "steal", "target": "Bob"})

        ack = _ack(ws_a)
        assert ack["type"] == "steal_ack"
        assert ack["success"] is True
        assert ack["target"] == "Bob"
        assert ack["title"] == gs.current_song["title"]
        assert ack["artist"] == "Wrong Artist"
        assert ack["year"] is None
        gs._cancel_auto_advance()

    async def test_stealer_is_submitted_with_the_targets_guess(self):
        handler, gs, ws_a, ws_b = await _game()
        await _bob_guesses(handler, ws_b, "Some Title", "Some Artist")

        await handler._handle_message(ws_a, {"type": "steal", "target": "Bob"})

        alice = gs.get_player("Alice")
        assert alice.submitted is True
        assert alice.has_title_artist_guess is True
        guesses = gs.title_artist_challenge.guesses
        assert guesses["Alice"]["title"] == "Some Title"
        assert guesses["Alice"]["artist"] == "Some Artist"
        assert guesses["Alice"]["title_status"] == guesses["Bob"]["title_status"]
        assert guesses["Alice"]["artist_status"] == guesses["Bob"]["artist_status"]
        assert alice.steal_available is False
        assert alice.stole_from == "Bob"
        assert gs.get_player("Bob").was_stolen_by == ["Alice"]
        gs._cancel_auto_advance()

    async def test_the_copy_scores_like_the_original(self):
        handler, gs, ws_a, ws_b = await _game()
        await _bob_guesses(
            handler, ws_b, gs.current_song["title"], gs.current_song["artist"]
        )
        await handler._handle_message(ws_a, {"type": "steal", "target": "Bob"})

        alice, bob = gs.get_player("Alice"), gs.get_player("Bob")
        ch = gs.title_artist_challenge
        assert gs._challenge_manager.title_artist_points("Alice") == (
            gs._challenge_manager.title_artist_points("Bob")
        )
        assert gs._challenge_manager.title_artist_points("Alice")[0] == TITLE_POINTS
        assert ch.guesses["Alice"]["title"] == ch.guesses["Bob"]["title"]
        assert alice.submitted and bob.submitted
        gs._cancel_auto_advance()

    async def test_target_with_only_one_field_is_stealable(self):
        handler, gs, ws_a, ws_b = await _game()
        await _bob_guesses(handler, ws_b, "Only Title", "")

        await handler._handle_message(ws_a, {"type": "steal", "target": "Bob"})

        ack = _ack(ws_a)
        assert ack["success"] is True
        assert ack["title"] == "Only Title"
        assert ack["artist"] == ""
        gs._cancel_auto_advance()


class TestNothingToSteal:
    async def test_target_who_has_not_submitted(self):
        handler, gs, ws_a, _ws_b = await _game()

        await handler._handle_message(ws_a, {"type": "steal", "target": "Bob"})

        assert _ack(ws_a)["code"] == ERR_TARGET_NOT_SUBMITTED
        assert gs.get_player("Alice").steal_available is True
        gs._cancel_auto_advance()

    async def test_target_who_submitted_two_empty_fields(self):
        handler, gs, ws_a, ws_b = await _game()
        await _bob_guesses(handler, ws_b, "", "")

        await handler._handle_message(ws_a, {"type": "steal", "target": "Bob"})

        assert _ack(ws_a)["code"] == ERR_TARGET_NOT_SUBMITTED
        assert gs.get_player("Alice").steal_available is True
        assert gs.get_player("Alice").submitted is False
        gs._cancel_auto_advance()

    async def test_cannot_steal_from_yourself(self):
        handler, gs, ws_a, _ws_b = await _game()
        await handler._handle_message(ws_a, {"type": "steal", "target": "Alice"})
        assert _ack(ws_a)["code"] == ERR_CANNOT_STEAL_SELF
        gs._cancel_auto_advance()


class TestStealTargets:
    async def test_only_players_with_a_stealable_answer_are_listed(self):
        handler, gs, ws_a, ws_b = await _game()
        # Bob typed something, Cara submitted two empty fields.
        await _bob_guesses(handler, ws_b, "Title", "Artist")
        cara_ws = gs.get_player("Cara").ws
        await handler._handle_message(
            cara_ws, {"type": "title_artist_guess", "title": "", "artist": ""}
        )

        assert gs.get_steal_targets("Alice") == ["Bob"]
        gs._cancel_auto_advance()


class TestLiveRace:
    async def test_race_round_offers_no_steal(self):
        handler, gs, ws_a, ws_b = await _game(race=True)
        await handler._handle_message(
            ws_b, {"type": "title_artist_race_guess", "title": "x", "artist": "y"}
        )
        assert gs.get_steal_targets("Alice") == []

        await handler._handle_message(ws_a, {"type": "steal", "target": "Bob"})

        assert _ack(ws_a)["code"] in (ERR_INVALID_ACTION, ERR_TARGET_NOT_SUBMITTED)
        assert gs.get_player("Alice").steal_available is True
        assert gs.get_player("Alice").submitted is False
        gs._cancel_auto_advance()


class TestYearModeUnchanged:
    async def test_year_steal_still_copies_the_year(self):
        songs = make_songs(3)
        gs = make_game_state()
        gs.create_game(
            playlists=["t.json"],
            songs=songs,
            media_player="media_player.x",
            base_url="http://h",
        )
        gs.add_player("Alice", _ws())
        gs.add_player("Bob", _ws())
        gs.get_player("Bob").current_guess = 1984
        gs.get_player("Bob").submitted = True
        gs.get_player("Alice").steal_available = True
        gs.phase = GamePhase.PLAYING

        result = gs.use_steal("Alice", "Bob")

        assert result["success"] is True
        assert result["year"] == 1984
        assert result.get("title") is None
        assert gs.get_player("Alice").current_guess == 1984
