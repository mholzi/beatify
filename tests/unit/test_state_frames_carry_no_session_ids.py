"""Outbound state frames never carry a player's ``session_id``.

``session_id`` is server-issued and handed only to its own player in the
``join_ack``. Every frame that goes to more than one socket — the ``state``
broadcast (admin, TV and player variants) and ``/beatify/api/status`` — must
leave it out, in every phase. The test walks each payload recursively, keys
included, so a new field that echoes the id fails here no matter where it sits.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest

from custom_components.beatify.const import DOMAIN
from custom_components.beatify.game.state import GamePhase
from custom_components.beatify.server.serializers import (
    build_state_message,
    build_status_response,
    redact_state_for_player,
    state_for_host_player,
)
from tests.conftest import make_game_state, make_songs


def _ws() -> MagicMock:
    ws = MagicMock()
    ws.closed = False
    return ws


def _game_with_players():
    gs = make_game_state()
    gs.create_game(
        playlists=["test.json"],
        songs=make_songs(3),
        media_player="media_player.test",
        base_url="http://localhost:8123",
    )
    for name in ("Host", "Alice", "Bob"):
        gs.add_player(name, _ws())
    gs.set_admin("Host")
    gs.current_song = {
        "year": 1984,
        "title": "Song",
        "artist": "Artist",
        "album_art": "/art.png",
    }
    session_ids = {p.session_id for p in gs.players.values()}
    assert len(session_ids) == 3
    return gs, session_ids


def _walk(value: Any):
    """Yield every key and leaf value inside ``value``."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from _walk(v)
    elif isinstance(value, (list, tuple, set)):
        for v in value:
            yield from _walk(v)
    else:
        yield value


def _assert_no_session_id(payload: Any, session_ids: set[str], where: str) -> None:
    leaked = [v for v in _walk(payload) if isinstance(v, str) and v in session_ids]
    assert not leaked, f"{where} carries a session_id"


PHASES = [GamePhase.LOBBY, GamePhase.PLAYING, GamePhase.REVEAL, GamePhase.END]


@pytest.mark.parametrize("phase", PHASES, ids=lambda p: p.value)
def test_state_broadcast_variants_carry_no_session_id(phase):
    gs, session_ids = _game_with_players()
    gs.phase = phase

    message = build_state_message(gs)
    assert message is not None
    assert message.get("players"), "the frame should list the players"

    player_copy = redact_state_for_player(message)
    host_copy = state_for_host_player(message, player_copy)

    _assert_no_session_id(message, session_ids, f"admin state ({phase.value})")
    _assert_no_session_id(player_copy, session_ids, f"player state ({phase.value})")
    _assert_no_session_id(host_copy, session_ids, f"host state ({phase.value})")


@pytest.mark.parametrize("phase", PHASES, ids=lambda p: p.value)
@pytest.mark.parametrize("redact", [True, False], ids=["anon", "host"])
def test_status_endpoint_carries_no_session_id(phase, redact):
    gs, session_ids = _game_with_players()
    gs.phase = phase
    hass = MagicMock()
    hass.data = {DOMAIN: {"game": gs}}
    hass.config_entries.async_entries.return_value = []

    status = build_status_response(
        hass,
        version="0.0.0-test",
        media_players=[],
        playlists=[],
        redact_answers=redact,
    )

    assert status["active_game"] is not None
    _assert_no_session_id(status, session_ids, f"/api/status ({phase.value})")


def test_player_rows_and_leaderboard_carry_no_session_id():
    gs, session_ids = _game_with_players()
    rows = gs.get_players_state() + gs.get_reveal_players_state()
    gs.phase = GamePhase.END
    message = build_state_message(gs) or {}
    rows += list(message.get("leaderboard") or [])
    assert rows
    for row in rows:
        _assert_no_session_id(row, session_ids, f"row {row.get('name')!r}")
