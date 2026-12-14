"""#3904 — server-relative remaining time for the REVEAL auto-advance countdown.

The REVEAL countdown used to compare the server's wall-clock
``reveal_started_at`` with the device's ``Date.now()``, so a phone or TV with a
skewed clock drew a countdown that jumped, ended early or never ran. The
serializer now also sends ``reveal_remaining_ms`` (mirroring
``seconds_remaining`` from #1662), clamped at zero, while keeping
``reveal_started_at`` unchanged for older clients.
"""

from __future__ import annotations

from unittest.mock import MagicMock

from custom_components.beatify.game.state import GamePhase
from custom_components.beatify.server.serializers import (
    build_state_message,
    redact_state_for_player,
)
from tests.conftest import make_game_state, make_songs


def _game_in_reveal(
    *,
    advance: int = 10,
    started_at: int | None = 1_000_000,
    now: float = 1003.0,
    engaged: bool = True,
):
    clock = [1000.0]
    gs = make_game_state(time_fn=lambda: clock[0])
    gs.create_game(
        playlists=["test.json"],
        songs=make_songs(3),
        media_player="media_player.test",
        base_url="http://localhost:8123",
    )
    gs.current_song = {
        "title": "Hey Jude",
        "artist": "The Beatles",
        "year": 1968,
        "album_art": "/art.png",
        "fun_fact": "Written for Julian Lennon.",
    }
    gs.phase = GamePhase.REVEAL
    gs.reveal_auto_advance = advance
    gs.reveal_started_at = started_at
    gs.round_had_engagement = MagicMock(return_value=engaged)
    clock[0] = now
    return gs


def test_reveal_remaining_ms_counts_down_from_the_server_clock() -> None:
    state = _game_in_reveal(advance=10, started_at=1_000_000, now=1003.0).get_state()

    assert state["reveal_auto_advance"] == 10
    # Back-compat: the absolute stamp is still sent unchanged for older clients.
    assert state["reveal_started_at"] == 1_000_000
    assert state["reveal_remaining_ms"] == 7_000


def test_reveal_remaining_ms_clamps_at_zero_when_the_deadline_passed() -> None:
    state = _game_in_reveal(advance=10, started_at=1_000_000, now=1025.0).get_state()

    assert state["reveal_remaining_ms"] == 0


def test_reveal_remaining_ms_omitted_when_auto_advance_is_off() -> None:
    state = _game_in_reveal(advance=0, started_at=1_000_000, now=1003.0).get_state()

    assert state["reveal_auto_advance"] == 0
    assert state["reveal_started_at"] == 1_000_000
    assert "reveal_remaining_ms" not in state


def test_reveal_remaining_ms_omitted_without_a_reveal_start_stamp() -> None:
    state = _game_in_reveal(advance=10, started_at=None, now=1003.0).get_state()

    assert "reveal_started_at" not in state
    assert "reveal_remaining_ms" not in state


def test_reveal_remaining_ms_omitted_outside_reveal() -> None:
    gs = _game_in_reveal(advance=10, started_at=1_000_000, now=1003.0)
    gs.phase = GamePhase.LOBBY

    state = gs.get_state()

    assert "reveal_started_at" not in state
    assert "reveal_remaining_ms" not in state


def test_idle_halt_payload_still_carries_the_reveal_timing_fields() -> None:
    state = _game_in_reveal(
        advance=10, started_at=1_000_000, now=1002.0, engaged=False
    ).get_state()

    assert state["idle_halt"] is True
    assert state["reveal_auto_advance"] == 10
    assert state["reveal_started_at"] == 1_000_000
    assert state["reveal_remaining_ms"] == 8_000


def test_reveal_remaining_ms_reaches_player_sockets() -> None:
    gs = _game_in_reveal(advance=10, started_at=1_000_000, now=1003.0)

    message = build_state_message(gs)
    player_view = redact_state_for_player(message)

    assert message is not None
    assert player_view["reveal_remaining_ms"] == 7_000
    assert player_view["reveal_started_at"] == 1_000_000
