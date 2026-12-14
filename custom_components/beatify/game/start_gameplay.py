"""The surface-independent half of starting a game (#2929).

Two surfaces start a game: the admin websocket (``server/ws_handlers/admin.py``)
and the REST endpoint (``StartGameplayView`` in ``server/game_views.py``). Every
rule about *starting* one therefore had to be written twice, and the two copies
had drifted apart:

* only the REST path enforced the sudden-death floor, so the same game started
  over the websocket ran with sudden death active below the minimum;
* only the websocket path announced ``game_starting``, so a REST start left the
  TV and the player phones on the lobby view for the ~10-15 s the speaker needs.

Which rules applied depended on which surface pressed the button, which is not a
decision anyone made. The surface a host actually uses is the websocket, so the
gap fell on the common path and the REST-driven live test never saw it.

Error *rendering* stays with the surfaces on purpose: one writes JSON down a
socket, the other returns an HTTP response with its own status codes. What lives
here is the decisions, not their presentation — a refusal comes back as a
machine-readable reason and each surface says it in its own words.
"""

from __future__ import annotations

import asyncio
import functools
import logging
from typing import TYPE_CHECKING, Any

from custom_components.beatify.const import (
    ERR_GAME_NOT_STARTED,
    ERR_MEDIA_PLAYER_UNAVAILABLE,
    ERR_NO_SONGS_REMAINING,
    MIN_PLAYERS,
    SUDDEN_DEATH_MIN_PLAYERS,
)

if TYPE_CHECKING:
    from custom_components.beatify.game.state import GameState

_LOGGER = logging.getLogger(__name__)

#: The game is not in LOBBY — somebody already started it.
REFUSE_ALREADY_STARTED = "already_started"
#: Fewer than ``MIN_PLAYERS`` connected players (#2497, #3491).
REFUSE_NOT_ENOUGH_PLAYERS = "not_enough_players"


def refusal_to_start(game_state: GameState) -> str | None:
    """Why this game may not start, or ``None`` when it may.

    #2497 put the minimum-player floor at the two places a *user* starts a game
    rather than inside ``start_round()``, which runs for every round. Keeping
    the floor here keeps that intent and removes the second copy.
    """
    from custom_components.beatify.game.state import GamePhase

    if game_state.phase != GamePhase.LOBBY:
        return REFUSE_ALREADY_STARTED
    # #3491: only *connected* players count. With a floor of one, a single
    # closed tab (a ghost still in the registry) would otherwise be enough to
    # start a game nobody is playing.
    if sum(1 for p in game_state.players.values() if p.connected) < MIN_PLAYERS:
        return REFUSE_NOT_ENOUGH_PLAYERS
    return None


def apply_sudden_death_floor(game_state: GameState) -> str | None:
    """Turn sudden death off below its floor; return a warning if it did.

    Issue #827: players join the LOBBY *after* ``create_game`` clears sessions,
    so the floor can only be enforced at the LOBBY -> PLAYING transition. The
    wizard also disables the toggle client-side; this is the server-side
    backstop for direct API callers.

    Auto-disable rather than refuse, so the host is not stuck with a game that
    will not start. #2699: the comparison and the message read the same
    constant, so raising the floor in ``const.py`` cannot leave this text
    promising the old number.
    """
    if not game_state.sudden_death_mode:
        return None
    connected = sum(1 for p in game_state.players.values() if p.connected)
    if connected >= SUDDEN_DEATH_MIN_PLAYERS:
        return None
    game_state.set_sudden_death(False)
    return (
        f"Sudden Death needs at least {SUDDEN_DEATH_MIN_PLAYERS} "
        "players — starting without it."
    )


async def begin_gameplay(
    game_state: GameState, ws_handler: Any | None
) -> tuple[bool, str | None]:
    """Run the LOBBY -> PLAYING transition. Returns ``(success, warning)``.

    Callers are expected to have checked :func:`refusal_to_start` first — this
    does not repeat it, because each surface has to answer a refusal in its own
    format and would have to branch anyway.

    #1287: ``start_round()`` blocks for ~10-15 s while Music Assistant connects
    the speaker and round 1 is prepared, and only then is PLAYING broadcast.
    ``game_starting`` is fired first so phones and the TV switch to the vinyl
    loader immediately instead of sitting on the lobby view.
    """
    warning = apply_sudden_death_floor(game_state)
    if ws_handler is not None:
        await ws_handler.broadcast({"type": "game_starting"})
    # #3328: the first round runs in its own task, shielded from the caller.
    # Home Assistant cancels an HTTP handler whose client hangs up
    # (``handler_cancellation=True``), and a client that gives up before the
    # first-play budget (33 s) — the live test's 30 s timeout, a proxy, a phone
    # that locks — used to take the start down with it: the CancelledError
    # unwound through the playback wait without a log line, the failure path
    # never ran, and the game sat in LOBBY for good. The start now always
    # finishes, and its outcome reaches the room by broadcast instead.
    start = asyncio.ensure_future(game_state.start_round())
    try:
        success = await asyncio.shield(start)
    except asyncio.CancelledError:
        _LOGGER.warning(
            "Start request went away while round 1 was starting — finishing "
            "the start anyway and announcing the result to the room (#3328)"
        )
        start.add_done_callback(functools.partial(_announce_detached_start, ws_handler))
        raise
    return success, warning


def start_epoch(game_state: GameState) -> int:
    """The game's identity counter, read before :func:`begin_gameplay` (#3890)."""
    return game_state._game_epoch


def start_superseded(game_state: GameState, epoch: int) -> bool:
    """True when the game was ended or reset while its start was pending (#3890).

    ``start_round()`` aborts quietly when ``end_game``/``rematch`` bumps the
    epoch (#3877) and reports that as a bare ``False`` — the same as a real
    failure. The host ended the game on purpose, so the caller answers it as a
    non-error instead of "Failed to start game".
    """
    return game_state._game_epoch != epoch


#: Broadcasts scheduled for a start whose caller went away; kept so the loop's
#: weak reference cannot drop them before they run.
_DETACHED_BROADCASTS: set[asyncio.Future[Any]] = set()


def _announce_detached_start(ws_handler: Any | None, start: asyncio.Future) -> None:
    """Tell the room how a start ended after its caller stopped waiting (#3328).

    Without a caller there is nobody to answer, so the result goes out the way
    every other phase change does: a state broadcast, which puts a failed
    start's ``media_player_error`` pause banner in front of the host.
    """
    if start.cancelled():
        return
    err = start.exception()
    if err is not None:
        _LOGGER.error("Detached game start failed: %s (#3328)", err)
    if ws_handler is None:
        return
    task = asyncio.ensure_future(ws_handler.broadcast_state())
    _DETACHED_BROADCASTS.add(task)
    task.add_done_callback(_DETACHED_BROADCASTS.discard)


def start_failure(game_state: GameState) -> dict[str, Any]:
    """Why :func:`begin_gameplay` failed, as ``code``/``message``/``message_key``.

    #3264: ``start_round()`` returns a bare ``False``, and the reason is left
    behind in the game state — PAUSED with a ``pause_reason`` when the speaker
    or the provider could not play, END when the song pool ran dry. The
    websocket path read that state; the REST path ignored it and called every
    failure "no songs", so a host whose speaker failed was told to fix a
    playlist that had 112 playable songs. Both surfaces now read the reason
    here. Extra keys (``detail``, ``reason``) are the ``{placeholders}`` of the
    message and travel at the top level of the error body.
    """
    from custom_components.beatify.game.state import GamePhase

    if game_state.phase == GamePhase.PAUSED:
        pause_reason = game_state.pause_reason
        if pause_reason == "media_player_error":
            error_detail = game_state.last_error_detail
            if error_detail:
                return {
                    "code": ERR_MEDIA_PLAYER_UNAVAILABLE,
                    "message": f"Media player error: {error_detail}",
                    "message_key": "MEDIA_PLAYER_ERROR",
                    "detail": error_detail,
                }
            return {
                "code": ERR_MEDIA_PLAYER_UNAVAILABLE,
                "message": "Media player not responding - check speaker connection",
                "message_key": "MEDIA_PLAYER_NOT_RESPONDING",
            }
        if pause_reason == "no_songs_available":
            return {
                "code": ERR_GAME_NOT_STARTED,
                "message": "No playable songs for selected provider",
                "message_key": "NO_SONGS_FOR_PROVIDER",
            }
        return {
            "code": ERR_GAME_NOT_STARTED,
            "message": f"Game paused: {pause_reason}",
            "message_key": "GAME_PAUSED",
            "reason": pause_reason,
        }
    if game_state.phase == GamePhase.END:
        return {
            "code": ERR_NO_SONGS_REMAINING,
            "message": "No songs available in playlist",
            "message_key": "NO_SONGS_IN_PLAYLIST",
        }
    return {
        "code": ERR_GAME_NOT_STARTED,
        "message": "Failed to start game",
        "message_key": "START_FAILED",
    }
