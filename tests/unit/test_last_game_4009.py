"""Who won last time (#4009).

Every finished game was stored with winner, score, playlist and date, but no
screen showed it. The TV lobby now gets one line about the last party game
(``last_game`` in the LOBBY payload) and the analytics page lists the last ten
games from ``/beatify/api/stats``. These tests pin what the lobby field carries
(and what it must not), when it is absent, and the playlist display name both
readers share.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.beatify.const import DOMAIN
from custom_components.beatify.game.serializers import GameStateSerializer
from custom_components.beatify.game.state import GamePhase
from custom_components.beatify.server.stats_views import StatsView
from custom_components.beatify.server.ws_handlers import admin_rematch_game
from custom_components.beatify.services.game_history import (
    LAST_GAME_MAX_AGE_DAYS,
    async_build_last_game,
    pick_last_game,
    playlist_display_name,
)
from tests.conftest import make_game_state, make_songs
from tests.unit.test_websocket import _make_handler_and_game

NOW = datetime(2026, 12, 21, 18, 0, tzinfo=timezone.utc)
NAMES = {"80er-hits": "80s Hits", "eurovision-winners": "Eurovision Winners"}


def _game(days_ago: float = 3, **over) -> dict:
    entry = {
        "id": "abcd1234",
        "date": (NOW - timedelta(days=days_ago)).isoformat(),
        "playlist": "80er-hits",
        "rounds": 10,
        "player_count": 6,
        "winner": "Lisa",
        "winner_score": 142,
        "avg_score_per_round": 12.4,
        "total_points": 600,
    }
    entry.update(over)
    return entry


# ---------------------------------------------------------------------------
# The lobby field
# ---------------------------------------------------------------------------


class TestPickLastGame:
    def test_carries_only_the_display_data(self):
        last = pick_last_game([_game()], NAMES, now=NOW)
        assert last == {
            "winners": ["Lisa"],
            "score": 142,
            "playlist": "80s Hits",
            "date": (NOW - timedelta(days=3)).isoformat(),
        }

    def test_absent_without_any_game(self):
        assert pick_last_game([], NAMES, now=NOW) is None

    def test_absent_when_older_than_the_limit(self):
        assert (
            pick_last_game([_game(days_ago=LAST_GAME_MAX_AGE_DAYS + 1)], NAMES, now=NOW)
            is None
        )
        assert pick_last_game([_game(days_ago=29)], NAMES, now=NOW) is not None

    def test_solo_games_are_skipped_for_the_last_party_game(self):
        history = [
            _game(days_ago=1, solo=True, player_count=1, winner="Max"),
            _game(days_ago=4, winner="Tom", winner_score=118),
        ]
        last = pick_last_game(history, NAMES, now=NOW)
        assert last is not None
        assert last["winners"] == ["Tom"]
        assert last["score"] == 118

    def test_only_solo_games_say_nothing(self):
        history = [_game(solo=True, player_count=1)]
        assert pick_last_game(history, NAMES, now=NOW) is None

    def test_the_age_limit_applies_to_the_party_game_behind_a_solo_game(self):
        history = [
            _game(days_ago=1, solo=True, player_count=1),
            _game(days_ago=LAST_GAME_MAX_AGE_DAYS + 5),
        ]
        assert pick_last_game(history, NAMES, now=NOW) is None

    def test_a_tie_names_both(self):
        last = pick_last_game(
            [_game(winner="Mia, Tom", winner_score=96)], NAMES, now=NOW
        )
        assert last is not None
        assert last["winners"] == ["Mia", "Tom"]

    def test_no_winner_says_nothing(self):
        assert pick_last_game([_game(winner="Unknown")], NAMES, now=NOW) is None

    @pytest.mark.parametrize("winner", ["Mia, Tom", "Lisa"])
    def test_a_game_without_points_says_nothing(self, winner):
        history = [_game(winner=winner, winner_score=0), _game(days_ago=5)]
        assert pick_last_game(history, NAMES, now=NOW) is None

    def test_library_game_has_no_playlist_part(self):
        last = pick_last_game([_game(playlist="unknown")], NAMES, now=NOW)
        assert last is not None
        assert last["playlist"] is None


class TestPlaylistDisplayName:
    def test_uses_the_playlists_own_name(self):
        assert playlist_display_name("80er-hits", NAMES) == "80s Hits"

    def test_prettifies_the_file_name_of_a_deleted_playlist(self):
        assert playlist_display_name("my-old-mix", NAMES) == "My Old Mix"

    def test_unknown_and_empty_have_none(self):
        assert playlist_display_name("unknown", NAMES) is None
        assert playlist_display_name("", NAMES) is None
        assert playlist_display_name(None, NAMES) is None


class TestLobbyPayload:
    def _gs(self):
        gs = make_game_state()
        gs.create_game(
            playlists=["test.json"],
            songs=make_songs(5),
            media_player="media_player.test",
            base_url="http://localhost:8123",
        )
        return gs

    def test_present_in_the_lobby(self):
        gs = self._gs()
        gs.last_game = pick_last_game([_game()], NAMES, now=NOW)
        state = GameStateSerializer.serialize(gs)
        assert state["last_game"]["winners"] == ["Lisa"]
        assert set(state["last_game"]) == {"winners", "score", "playlist", "date"}

    def test_absent_when_there_is_nothing_to_say(self):
        gs = self._gs()
        gs.last_game = None
        assert "last_game" not in GameStateSerializer.serialize(gs)

    def test_only_the_lobby_carries_it(self):
        gs = self._gs()
        gs.last_game = pick_last_game([_game()], NAMES, now=NOW)
        for phase in (GamePhase.PLAYING, GamePhase.REVEAL, GamePhase.END):
            gs.phase = phase
            state = GameStateSerializer.serialize(gs)
            assert state is not None
            assert "last_game" not in state, phase


# ---------------------------------------------------------------------------
# Building it from the stats service, and the two lobby openings
# ---------------------------------------------------------------------------


def _hass_with_history(history: list[dict]) -> MagicMock:
    hass = MagicMock()
    stats = SimpleNamespace(get_history=AsyncMock(return_value=history))
    hass.data = {DOMAIN: {"stats": stats}}
    return hass


def _discovery(names: dict[str, str]):
    metas = [
        {"path": f"/config/beatify/playlists/{k}.json", "name": v}
        for k, v in names.items()
    ]
    return patch(
        "custom_components.beatify.game.playlist.async_discover_playlists_detailed",
        AsyncMock(return_value=(metas, {})),
    )


def _recent(days_ago: float = 2, **over) -> dict:
    entry = _game(**over)
    entry["date"] = (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat()
    return entry


async def test_build_resolves_the_playlist_display_name():
    hass = _hass_with_history([_recent()])
    with _discovery(NAMES):
        last = await async_build_last_game(hass)
    assert last is not None
    assert last["playlist"] == "80s Hits"


async def test_build_without_stats_is_none():
    hass = MagicMock()
    hass.data = {DOMAIN: {}}
    assert await async_build_last_game(hass) is None


async def test_rematch_lobby_names_the_game_that_just_ended():
    handler, game_state, ws = _make_handler_and_game()
    handler.hass.data.setdefault(DOMAIN, {})["stats"] = SimpleNamespace(
        get_history=AsyncMock(return_value=[_recent(days_ago=0, winner="Mia, Tom")])
    )
    game_state.phase = GamePhase.END
    handler.cleanup_game_tasks = AsyncMock()
    game_state.announce_rematch = AsyncMock()
    handler.broadcast = AsyncMock()
    handler.broadcast_state = AsyncMock()

    with _discovery(NAMES):
        await admin_rematch_game(handler, ws, {"action": "rematch_game"}, game_state)

    assert game_state.phase == GamePhase.LOBBY
    assert game_state.last_game is not None
    assert game_state.last_game["winners"] == ["Mia", "Tom"]
    assert (
        GameStateSerializer.serialize(game_state)["last_game"]["playlist"] == "80s Hits"
    )


# ---------------------------------------------------------------------------
# /beatify/api/stats: still admin-only, now with display names
# ---------------------------------------------------------------------------


async def test_stats_history_carries_the_playlist_display_name():
    hass = MagicMock()
    stats = SimpleNamespace(
        get_summary=AsyncMock(return_value={"games_played": 2}),
        get_history=AsyncMock(
            return_value=[
                _game(),
                _game(playlist="unknown"),
                _game(playlist="gone-list"),
            ]
        ),
    )
    hass.data = {DOMAIN: {"stats": stats}}
    with _discovery(NAMES):
        resp = await StatsView(hass).get({"hass_user": SimpleNamespace(is_admin=True)})
    body = json.loads(resp.body)
    assert [g["playlist_name"] for g in body["history"]] == [
        "80s Hits",
        None,
        "Gone List",
    ]


async def test_stats_still_refuses_non_admins():
    hass = MagicMock()
    hass.data = {DOMAIN: {"stats": MagicMock()}}
    resp = await StatsView(hass).get({"hass_user": SimpleNamespace(is_admin=False)})
    assert resp.status == 403
