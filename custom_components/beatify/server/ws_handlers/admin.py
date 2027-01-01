"""Admin / host control WebSocket handlers (#1588 split).

Admin spectator connect, the admin action dispatch table, and every admin
sub-handler (start/next/stop/volume/seek/end/resume/dismiss/rematch/language/
intro-splash/party-lights/kick). Extracted verbatim from the former monolithic
``ws_handlers`` module — behavior is unchanged.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from aiohttp import web

from custom_components.beatify.const import (
    DIFFICULTY_SCORING,
    ERR_GAME_NOT_STARTED,
    ERR_INVALID_ACTION,
    ERR_NO_PLAYABLE_SONGS,
    ERR_NOT_ADMIN,
    ERR_PLAYER_REMOVED,
    ERR_UNAUTHORIZED,
    HOST_PAUSE_REASON,
    HOST_PAUSE_REASONS,
    MAX_REMATCH_PLAYLISTS,
    MIN_PLAYERS,
    ROUND_DURATION_SONG,
    ROUND_TIMER_OPTIONS,
    STALE_NEXT_ROUND_WINDOW_SECONDS,
    VOID_ROUND_REASONS,
)
from custom_components.beatify.game.playlist import async_load_songs_from_paths
from custom_components.beatify.game.start_gameplay import (
    REFUSE_ALREADY_STARTED,
    begin_gameplay,
    refusal_to_start,
    start_epoch,
    start_failure,
    start_superseded,
)
from custom_components.beatify.game.state import (
    SKIP_SONG_NO_SONGS,
    SKIP_SONG_NOT_PLAYING,
    GamePhase,
    GameState,
)
from custom_components.beatify.game.state_setup import NoPlayableSongsError
from custom_components.beatify.server.serializers import build_state_message
from custom_components.beatify.services.game_history import async_refresh_last_game
from custom_components.beatify.server.ws_handlers._helpers import (
    _is_ha_authenticated,
    finalize_and_end,
)

if TYPE_CHECKING:
    from custom_components.beatify.server.websocket import BeatifyWebSocketHandler

_LOGGER = logging.getLogger(__name__)


async def handle_admin_connect(
    handler: BeatifyWebSocketHandler,
    ws: web.WebSocketResponse,
    data: dict,
    game_state: GameState,
) -> None:
    """Handle admin spectator connection (Issue #477).

    #998: gated by Home Assistant login — the message must carry a valid HA
    access token (``ha_token``). The former per-game ``admin_token`` check is
    retired; that token was embedded into the admin page for any visitor.
    """
    if not _is_ha_authenticated(handler, data, ws):
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_UNAUTHORIZED,
                "message": "Home Assistant login required",
                "message_key": "HA_LOGIN_REQUIRED",
            }
        )
        return

    # #3081: register alongside any admin page already open — never evict it.
    handler.add_admin_socket(ws)
    _LOGGER.info("Admin spectator connected via WebSocket")

    await ws.send_json({"type": "admin_connect_ack", "game_id": game_state.game_id})
    state_msg = build_state_message(game_state)
    if state_msg:
        await ws.send_json(state_msg)


async def handle_admin(
    handler: BeatifyWebSocketHandler,
    ws: web.WebSocketResponse,
    data: dict,
    game_state: GameState,
) -> None:
    """Handle admin action messages — dispatches to admin sub-handlers."""
    action = data.get("action")

    is_admin_ws = handler.is_admin_socket(ws)

    sender = None
    for player in list(game_state.players.values()):
        if player.ws == ws:
            sender = player
            break

    if not (is_admin_ws or (sender and sender.is_admin)):
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_NOT_ADMIN,
                "message": "Only admin can perform this action",
                "message_key": "ONLY_ADMIN",
            }
        )
        return

    admin_handlers = {
        "start_game": admin_start_game,
        "next_round": admin_next_round,
        "void_round": admin_void_round,  # #2646
        "skip_song": admin_skip_song,  # #3261
        "extend_rounds": admin_extend_rounds,  # #2503
        "reinstate_player": admin_reinstate_player,  # #2746
        "stop_song": admin_stop_song,
        "set_volume": admin_set_volume,
        "end_game": admin_end_game,
        "pause_game": admin_pause_game,
        "resume_game": admin_resume_game,
        "dismiss_game": admin_dismiss_game,
        "rematch_game": admin_rematch_game,
        "confirm_intro_splash": admin_confirm_intro_splash,
        "set_party_lights": admin_set_party_lights,
        "kick_player": admin_kick_player,
        "set_round_settings": admin_set_round_settings,  # #2586
    }
    sub_handler = admin_handlers.get(action)
    if sub_handler:
        await sub_handler(handler, ws, data, game_state)
    else:
        _LOGGER.warning("Unknown admin action: %s", action)


async def admin_start_game(
    handler: BeatifyWebSocketHandler,
    ws: web.WebSocketResponse,
    data: dict,
    game_state: GameState,
) -> None:
    """Handle admin start_game action."""
    # #2929: the phase check, the minimum-player floor and the sudden-death
    # floor are decisions about *starting a game*, not about this surface, so
    # they live in game/start_gameplay.py and the REST endpoint asks the same
    # questions. Only the wording of a refusal stays here — a socket answers
    # differently than an HTTP response.
    refusal = refusal_to_start(game_state)
    if refusal is not None:
        frame: dict[str, Any] = {"type": "error"}
        if refusal == REFUSE_ALREADY_STARTED:
            frame.update(
                code=ERR_INVALID_ACTION,
                message="Game already started",
                message_key="ALREADY_STARTED",
            )
        else:
            frame.update(
                code=ERR_GAME_NOT_STARTED,
                message="Need at least one connected player to start",
                message_key="NEED_PLAYERS",
                min_players=MIN_PLAYERS,
            )
        await ws.send_json(frame)
        return

    epoch = start_epoch(game_state)
    success, _warning = await begin_gameplay(game_state, handler)
    if success:
        await handler.broadcast_state()
    elif start_superseded(game_state, epoch):
        # #3890: the host ended the game during the pending start — no error.
        await handler.broadcast_state()
    else:
        # #3264: the reason (speaker/provider failure vs. empty pool) is read
        # by the same helper the REST start uses.
        await ws.send_json({"type": "error", **start_failure(game_state)})
        # #949: start_round failing pauses the game (media_player_error etc.),
        # but without broadcasting that the admin and players never leave the
        # lobby / "Starting..." view for the PAUSED recovery banner. Mirror
        # what admin_next_round already does on its paused branch.
        await handler.broadcast_state()


async def admin_reinstate_player(
    handler: BeatifyWebSocketHandler,
    ws: web.WebSocketResponse,
    data: dict,
    game_state: GameState,
) -> None:
    """Let a guest the host sat out back in (#2746).

    The gate's answer is that the guest returns from **their own phone**, so
    this is the host's second route, not the primary one — useful when the
    guest handed their phone to someone else or closed the tab. It runs the
    same :meth:`GameState.request_rejoin` and therefore inherits the same two
    rules: never mid-round, and never once Sudden Death has started cutting.
    """
    target_name = data.get("player_name", "").strip()
    if not target_name:
        return
    if not game_state.request_rejoin(target_name):
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_INVALID_ACTION,
                "message": "Cannot bring " + target_name + " back into this game",
                "message_key": "CANNOT_REINSTATE",
                "player": target_name,
            }
        )
        return
    await handler.broadcast_state()


async def admin_extend_rounds(
    handler: BeatifyWebSocketHandler,
    ws: web.WebSocketResponse,
    data: dict,
    game_state: GameState,
) -> None:
    """Handle admin extend_rounds action — five more rounds, no reset (#2503).

    The offer is open on the reveal of the second-to-last round and nowhere
    else; :meth:`GameState.encore_available` owns that rule and this handler
    only reports its verdict. Rejecting here rather than silently doing nothing
    matters because the control is a promise: a host who taps "Make it 5 more"
    and sees the counter stay at 20 / 20 has no way to tell a closed window
    from a broken button.

    The scores are untouched, which is the point of the feature and is stated
    in the control itself rather than in a dialog after the tap.
    """
    added = game_state.extend_rounds()
    if not added:
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_INVALID_ACTION,
                "message": "Rounds can only be added on the reveal before the "
                "last round, and only while songs are held in reserve",
                "message_key": "ENCORE_UNAVAILABLE",
            }
        )
        return

    _LOGGER.info("Encore: host added %d round(s) (#2503)", added)
    await handler.broadcast_state()


async def admin_void_round(
    handler: BeatifyWebSocketHandler,
    ws: web.WebSocketResponse,
    data: dict,
    game_state: GameState,
) -> None:
    """Handle admin void_round action — end the round without scoring it (#2646).

    The second exit from PLAYING. ``next_round`` maps straight to
    ``end_round()`` and always scores; this one drops the round instead, for the
    case the host cannot fix: a cover version, or silence out of Music
    Assistant. See :meth:`GameState.void_round` for what a voided round does and
    does not touch.

    Only valid while PLAYING — a round that already reached REVEAL has been
    scored and cannot be un-scored.
    """
    if game_state.phase != GamePhase.PLAYING:
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_INVALID_ACTION,
                "message": "Can only drop a round while it is playing",
                "message_key": "DROP_ROUND_PLAYING_ONLY",
            }
        )
        return

    reason = data.get("reason")
    if reason is not None and reason not in VOID_ROUND_REASONS:
        # An unknown chip is dropped rather than rejected: the reason is
        # optional decoration on an action the host already committed to, and
        # failing the whole drop over it would leave the bad song playing.
        _LOGGER.warning("Ignoring unknown void_round reason: %s", reason)
        reason = None

    await game_state.void_round(reason)
    # void_round already fired the round-end callback; broadcast once more the
    # way admin_next_round's paused branch does, so a spectator admin socket
    # that is not the round-end callback's target also sees REVEAL.
    await handler.broadcast_state()


async def admin_skip_song(
    handler: BeatifyWebSocketHandler,
    ws: web.WebSocketResponse,
    data: dict,
    game_state: GameState,
) -> None:
    """Handle admin skip_song action — same round, different song (#3261).

    The fourth choice on the "End round N" card. :meth:`GameState.skip_song`
    rolls the round back and starts it again with an unplayed song from the
    same pool: same round number, fresh timer, guesses cleared, no penalty.
    Admin rights are checked by :func:`handle_admin` like every other action.
    """
    refusal = await game_state.skip_song()
    if refusal == SKIP_SONG_NOT_PLAYING:
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_INVALID_ACTION,
                "message": "Can only swap the song while the round is playing",
                "message_key": "SKIP_SONG_PLAYING_ONLY",
            }
        )
        return
    if refusal == SKIP_SONG_NO_SONGS:
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_INVALID_ACTION,
                "message": "No unplayed songs left",
                "message_key": "NO_SONGS_LEFT_TO_SKIP",
            }
        )
        return
    if refusal is not None:
        # The new song did not start. A paused game waits for the host, as
        # in admin_next_round; a pool that ran dry ends the game the same way.
        if game_state.phase == GamePhase.END:
            await finalize_and_end(handler, game_state)
        await handler.broadcast_state()
        return

    # The event goes out first: the round number did not change, so the
    # clients cannot tell a swapped round from the old one by the state alone
    # and reset the guess they handed in on this signal.
    await handler.broadcast({"type": "song_skipped", "round": game_state.round})
    await handler.broadcast_state()


async def admin_next_round(
    handler: BeatifyWebSocketHandler,
    ws: web.WebSocketResponse,
    data: dict,
    game_state: GameState,
) -> None:
    """Handle admin next_round action."""
    if game_state.phase == GamePhase.PLAYING:
        # #3340: a next_round aimed at the previous round's REVEAL can land just
        # after the auto-advance started this round (or a host double-taps).
        # Revealing now would end a round that is only milliseconds old.
        started = game_state.round_start_time
        if started is not None:
            elapsed = game_state.current_time() - started
            if 0 <= elapsed < STALE_NEXT_ROUND_WINDOW_SECONDS:
                _LOGGER.info(
                    "Ignoring stale next_round: round %d started %.0f ms ago "
                    "(window %.1f s)",
                    game_state.round,
                    elapsed * 1000,
                    STALE_NEXT_ROUND_WINDOW_SECONDS,
                )
                return
        await game_state.end_round()
    elif game_state.phase == GamePhase.REVEAL:
        # #1180 Phase 4: finalize an open title/artist vote window (apply host
        # override + majority, rescore) before the round advances or the game
        # ends, so accepted near-misses count toward the leaderboard.
        await game_state.resolve_title_artist_if_pending()
        # #1702: a second admin-capable socket (participant WS + spectator
        # handler.admin_ws) may have advanced/ended the game while we awaited above.
        # Re-check before driving the round forward; if it already left REVEAL,
        # just re-broadcast the current state.
        if game_state.phase != GamePhase.REVEAL:
            await handler.broadcast_state()
            return
        if game_state.last_round:
            # #1702: finalize + record + advance run exactly once per game even
            # if both admin sockets reach here.
            await finalize_and_end(handler, game_state)
            await handler.broadcast_state()
        else:
            success = await game_state.start_round()
            if success:
                await handler.broadcast_state()
            elif game_state.phase == GamePhase.PAUSED:
                # #805: start_round paused the game (MAX_SONG_RETRIES exhausted
                # or media-player unavailable). Don't force-end — let the
                # admin recover. The PAUSED-phase state will be broadcast so
                # the UI shows the paused indicator instead of the podium.
                _LOGGER.info(
                    "start_round paused the game (%s); leaving paused for recovery",
                    game_state.last_error_detail or "playback error",
                )
                await handler.broadcast_state()
            else:
                await finalize_and_end(handler, game_state)
                await handler.broadcast_state()
    else:
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_INVALID_ACTION,
                "message": "Cannot advance round in current phase",
                "message_key": "CANNOT_ADVANCE",
            }
        )


async def admin_stop_song(
    handler: BeatifyWebSocketHandler,
    ws: web.WebSocketResponse,
    data: dict,
    game_state: GameState,
) -> None:
    """Handle admin stop_song action.

    #2645: also reachable *out of* a host pause. On the pause screen "Just the
    music off" sits as the fourth tile under the three pause reasons, each with
    its consequence spelled out — that juxtaposition is the whole point, since
    Stop and Pause were previously two buttons in two places and the host had
    to already know which one they meant. Picking the fourth tile out of a
    pause means the host did not want a pause at all: leave the pause and
    silence the song, so the round runs on.
    """
    if game_state.phase == GamePhase.PAUSED:
        # Only a pause the host set may be swapped for a plain stop. A pause
        # the server owns (dead speaker, empty playlist) is not a mislabelled
        # Stop, and resuming into it would just re-fail.
        if game_state.pause_reason not in HOST_PAUSE_REASONS:
            await ws.send_json(
                {
                    "type": "error",
                    "code": ERR_INVALID_ACTION,
                    "message": "No song playing",
                    "message_key": "NO_SONG_PLAYING",
                }
            )
            return
        if not await game_state.resume_game():
            await ws.send_json(
                {
                    "type": "error",
                    "code": ERR_INVALID_ACTION,
                    "message": "Resume failed — no previous phase to restore",
                    "message_key": "RESUME_FAILED",
                }
            )
            return
        _LOGGER.info("Host swapped a pause for a plain stop")
        await handler.broadcast_state()
        if game_state.phase != GamePhase.PLAYING:
            # The round's deadline elapsed while the pause stood, so the resume
            # landed in REVEAL. The pause is lifted, which was the larger half
            # of the intent; there is no round left to silence.
            return

    if game_state.phase != GamePhase.PLAYING:
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_INVALID_ACTION,
                "message": "No song playing",
                "message_key": "NO_SONG_PLAYING",
            }
        )
        return

    if game_state.song_stopped:
        return

    await game_state.stop_media()
    game_state.song_stopped = True
    _LOGGER.info("Admin stopped song in round %d", game_state.round)
    await handler.broadcast({"type": "song_stopped"})


async def admin_set_volume(
    handler: BeatifyWebSocketHandler,
    ws: web.WebSocketResponse,
    data: dict,
    game_state: GameState,
) -> None:
    """Handle admin set_volume action."""
    direction = data.get("direction")
    if direction not in ("up", "down"):
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_INVALID_ACTION,
                "message": "Invalid volume direction",
                "message_key": "INVALID_VOLUME_DIRECTION",
            }
        )
        return

    new_level = game_state.adjust_volume(direction)
    success = await game_state.set_volume_on_player(new_level)
    if not success:
        _LOGGER.warning("Failed to set volume to %.0f%%", new_level * 100)

    _LOGGER.info("Volume adjusted %s to %.0f%%", direction, new_level * 100)
    await ws.send_json(
        {
            "type": "volume_changed",
            "level": new_level,
        }
    )


async def admin_set_round_settings(
    handler: BeatifyWebSocketHandler,
    ws: web.WebSocketResponse,
    data: dict,
    game_state: GameState,
) -> None:
    """Change the timer and/or difficulty for the next round (#2586).

    REVEAL only, and not on the last reveal, which has no next round. Admin
    rights are checked by :func:`handle_admin` like every other action.
    """
    if game_state.phase != GamePhase.REVEAL or game_state.last_round:
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_INVALID_ACTION,
                "message": "Round settings can only change between two rounds",
                "message_key": "ROUND_SETTINGS_REVEAL_ONLY",
            }
        )
        return

    timer = data.get("timer")
    difficulty = data.get("difficulty")
    # ``type() is int``: True and 30.0 are not values the chips send.
    # #4299: ROUND_DURATION_SONG (0) is the "♪ Song" chip.
    timer_ok = timer is None or (
        type(timer) is int
        and (timer in ROUND_TIMER_OPTIONS or timer == ROUND_DURATION_SONG)
    )
    # Title & Artist does not score by year, so there it has no difficulty.
    difficulty_ok = difficulty is None or (
        isinstance(difficulty, str)
        and difficulty in DIFFICULTY_SCORING
        and not game_state.title_artist_mode
    )
    if not timer_ok or not difficulty_ok or (timer is None and difficulty is None):
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_INVALID_ACTION,
                "message": "Invalid round settings",
                "message_key": "INVALID_ROUND_SETTINGS",
            }
        )
        return

    game_state.set_round_settings(timer=timer, difficulty=difficulty)
    _LOGGER.info(
        "Host set round settings for the next round: timer=%s difficulty=%s",
        timer,
        difficulty,
    )
    await handler.broadcast_state()


async def admin_end_game(
    handler: BeatifyWebSocketHandler,
    ws: web.WebSocketResponse,
    data: dict,
    game_state: GameState,
) -> None:
    """Handle admin end_game action."""
    # #805: PAUSED is allowed too — when start_round() pauses the game after
    # MAX_SONG_RETRIES, the admin's only escape (other than Resume) is to end
    # the game cleanly. Without PAUSED here, the End button in the control bar
    # silently rejects with ERR_INVALID_ACTION.
    if game_state.phase not in (GamePhase.PLAYING, GamePhase.REVEAL, GamePhase.PAUSED):
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_INVALID_ACTION,
                "message": "Cannot end game in current phase",
                "message_key": "CANNOT_END_NOW",
            }
        )
        return

    await game_state.stop_media()

    # #1698: in title/artist mode, scoring for the current round is deferred
    # until the vote window is finalized. admin_next_round resolves it first;
    # admin_end_game must too, otherwise ending during REVEAL with the window
    # open snapshots totals that miss the entire last round (wrong podium /
    # winner). No-op outside title/artist mode or when nothing is pending.
    await game_state.resolve_title_artist_if_pending()

    # #1702: record + end ceremony run once per game (shared claim with the
    # next_round terminal path).
    #
    # #2689: allow_playoff=False, mirroring the REST EndGameView. End is the
    # host saying "stop now", not a game reaching its natural end, and this WS
    # path is the one the admin page actually uses. With the finale tiebreaker
    # armed and a tie for first during REVEAL, the default allow_playoff=True
    # made maybe_start_finale_playoff freeze every non-leader as a playoff
    # spectator and start another song — so End visibly continued the game and
    # only a second tap ended it, with the spectator flags on the end screen.
    # The finale tiebreaker still fires on the paths it was written for: the
    # last-round next_round branch and the REVEAL auto-advance.
    await finalize_and_end(handler, game_state, allow_playoff=False)
    _LOGGER.info(
        "Admin ended game early at round %d - players preserved for rematch",
        game_state.round,
    )
    await handler.broadcast_state()


async def admin_pause_game(
    handler: BeatifyWebSocketHandler,
    ws: web.WebSocketResponse,
    data: dict,
    game_state: GameState,
) -> None:
    """Handle admin pause_game action — the host's own pause (#2645).

    ``GameState.pause_game(reason)`` has existed for a long time, but every
    caller was server-side; the host's only "pause" was locking their phone,
    which trips ``admin_disconnected``, or Stop, which leaves the clock running
    and marks the room as missing the round.

    The tap pauses **immediately**. ``reason`` only names the announcement the
    room reads, and a host who tapped Pause without picking one has still
    paused — the screens then simply say "Pause". The same action arriving
    while already paused re-labels the announcement without leaving the pause,
    which is why the pizza can turn into "back in a minute" halfway through.
    """
    reason = data.get("reason") or HOST_PAUSE_REASON
    if reason not in HOST_PAUSE_REASONS:
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_INVALID_ACTION,
                "message": f"Unknown pause reason: {reason}",
                "message_key": "UNKNOWN_PAUSE_REASON",
                "reason": reason,
            }
        )
        return

    if game_state.phase == GamePhase.PAUSED:
        # Re-labelling an existing host pause. A pause the server owns keeps
        # its reason: "Pizza is here" must never be able to cover a speaker
        # that stopped answering — the room would wait for a host who is
        # waiting for a speaker.
        if game_state.pause_reason not in HOST_PAUSE_REASONS:
            await ws.send_json(
                {
                    "type": "error",
                    "code": ERR_INVALID_ACTION,
                    "message": "This pause was not set by the host",
                    "message_key": "PAUSE_NOT_HOST",
                }
            )
            return
        if game_state.pause_reason == reason:
            return
        game_state.pause_reason = reason
        _LOGGER.info("Host pause re-labelled: %s", reason)
        await handler.broadcast_state()
        return

    if game_state.phase not in (GamePhase.PLAYING, GamePhase.REVEAL):
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_INVALID_ACTION,
                "message": "No round to pause",
                "message_key": "NO_ROUND_TO_PAUSE",
            }
        )
        return

    if not await game_state.pause_game(reason):
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_INVALID_ACTION,
                "message": "Could not pause the game",
                "message_key": "PAUSE_FAILED",
            }
        )
        return

    _LOGGER.info("Host paused the game: %s", reason)
    await handler.broadcast_state()


async def admin_resume_game(
    handler: BeatifyWebSocketHandler,
    ws: web.WebSocketResponse,
    data: dict,
    game_state: GameState,
) -> None:
    """Handle admin resume_game action — manual recovery from PAUSED (#805).

    Before this existed, the only resume path was via admin reconnect. After
    #805, when MA fails to play 3 songs in a row the game lands in PAUSED
    with no UI affordance to recover. This action lets the Resume button in
    the PAUSED view call back into `game_state.resume_game()` to restore the
    prior phase (typically REVEAL, where the admin can try the next round).
    """
    if game_state.phase != GamePhase.PAUSED:
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_INVALID_ACTION,
                "message": "Game is not paused",
                "message_key": "NOT_PAUSED",
            }
        )
        return

    success = await game_state.resume_game()
    if not success:
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_INVALID_ACTION,
                "message": "Resume failed — no previous phase to restore",
                "message_key": "RESUME_FAILED",
            }
        )
        return

    _LOGGER.info("Admin resumed game from PAUSED")
    await handler.broadcast_state()


async def admin_dismiss_game(
    handler: BeatifyWebSocketHandler,
    ws: web.WebSocketResponse,
    data: dict,
    game_state: GameState,
) -> None:
    """Handle admin dismiss_game action."""
    if game_state.phase != GamePhase.END:
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_INVALID_ACTION,
                "message": "Can only dismiss from END phase",
                "message_key": "DISMISS_END_ONLY",
            }
        )
        return

    # #3041: hand the speaker back in the background so the podium does not
    # sit ~8 s waiting for the queue restore before ``game_ended`` goes out.
    await game_state.end_game(defer_speaker_handback=True)
    _LOGGER.info("Game dismissed - all players cleared")
    await handler.broadcast({"type": "game_ended"})
    await handler.broadcast_state()
    await handler.cleanup_game_tasks()


async def _resolve_rematch_playlists(
    handler: BeatifyWebSocketHandler,
    ws: web.WebSocketResponse,
    data: dict,
) -> tuple[list[dict] | None, list[str] | None]:
    """Turn a rematch's ``playlists`` field into songs (#2648).

    Returns ``(songs, paths)``. ``(None, None)`` means the caller asked for the
    historic same-playlist rematch and nothing should change. ``(None, paths)``
    means the request named playlists that produced no usable song — the error
    has already been sent on ``ws`` and the caller must return.
    """
    raw = data.get("playlists")
    if raw is None:
        return None, None
    if not isinstance(raw, list) or not all(isinstance(p, str) for p in raw) or not raw:
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_INVALID_ACTION,
                "message": "playlists must be a non-empty list of paths",
                "message_key": "PLAYLISTS_REQUIRED",
            }
        )
        return None, []

    paths = [p for p in raw][:MAX_REMATCH_PLAYLISTS]
    songs, warnings = await async_load_songs_from_paths(handler.hass, paths)
    if warnings:
        _LOGGER.debug("Rematch playlist swap warnings: %s", warnings[:5])
    if not songs:
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_NO_PLAYABLE_SONGS,
                "message": "No valid songs found in the selected playlist(s)",
                "message_key": "NO_VALID_SONGS",
            }
        )
        return None, paths
    return songs, paths


async def admin_rematch_game(
    handler: BeatifyWebSocketHandler,
    ws: web.WebSocketResponse,
    data: dict,
    game_state: GameState,
) -> None:
    """Handle admin rematch_game action."""
    if game_state.phase != GamePhase.END:
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_INVALID_ACTION,
                "message": "Can only rematch from END phase",
                "message_key": "REMATCH_END_ONLY",
            }
        )
        return

    # #2648: the end screen sends the playlist the room just shouted for. No
    # `playlists` key at all is the historic rematch — same music, untouched.
    # Everything below this block runs identically either way, which is the
    # point: swapping the songs must not become a second lifecycle.
    swap_songs, swap_paths = await _resolve_rematch_playlists(handler, ws, data)
    if swap_paths is not None and swap_songs is None:
        return  # the error was already sent; the finished game stands

    player_count = len(game_state.players)
    # #2706: remember the spectator socket before rematch_game() runs — its
    # reset callback (clear_admin_socket) forgets every spectator socket.
    # #3081: all of them, not just the newest one.
    previous_admin_sockets = handler.admin_sockets
    # #2706: decide on the socket identity BEFORE the rebuild, while the player
    # records are guaranteed intact.
    sender_is_participant = game_state.get_player_by_ws(ws) is not None
    try:
        game_state.rematch_game(songs=swap_songs, playlists=swap_paths)
    except NoPlayableSongsError as err:
        # rematch_game validates before it mutates, so the finished game is
        # still intact here — the host keeps the end screen and can pick again.
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_NO_PLAYABLE_SONGS,
                "message": str(err),
                "message_key": "NO_PLAYABLE_FOR_PROVIDER",
                "provider": err.provider,
            }
        )
        return

    # #1703: cancel any pending admin-disconnect pause task for the rematch.
    # rematch_game() preserves player records (admin may still be marked
    # disconnected), so a leftover grace timer would otherwise fire and pause
    # the brand-new LOBBY. cleanup_game_tasks previously ran only on dismiss.
    # #2648: it sits after the rebuild rather than before it now. rematch_game
    # is synchronous, so no timer can fire between the two lines — but a
    # rejected playlist swap returns above, and that path must not leave the
    # still-running game with its grace timer cancelled.
    await handler.cleanup_game_tasks()

    # #4009: the new lobby names the game that just ended.
    await async_refresh_last_game(handler.hass, game_state)

    # Issue #841 Phase 3: announce the rematch (use case 20). TTS survives
    # rematch_game() — only end_game() tears the service down.
    await game_state.announce_rematch()
    _LOGGER.info("Rematch started with %d players", player_count)

    # #2706: this action is reachable from EITHER admin-capable socket, and
    # www/js/player-end.js sends it over the host's PARTICIPANT socket. Handing
    # that phone the admin slot gave it the unredacted broadcast (answers,
    # admin_song) for the whole rematch — exactly what _send_state_to forbids —
    # while the admin page, which only sends admin_connect once on open, was
    # left with the redacted copy and blank reveal fields. Only a genuine
    # spectator socket may claim the slot; a phone-initiated rematch restores
    # the spectator socket rematch_game() just cleared, if it is still open.
    # #3081: every spectator socket that was registered and is still open gets
    # its admin rights back — the rematch must not silently demote a second
    # open admin page.
    for admin_socket in previous_admin_sockets:
        if not admin_socket.closed:
            handler.add_admin_socket(admin_socket)
    if not sender_is_participant:
        handler.add_admin_socket(ws)

    # The new admin_token belongs to the admin spectator sockets; the
    # requesting socket gets it too, since it asked for the rematch.
    token_msg = {
        "type": "admin_token_update",
        "admin_token": game_state.admin_token,
        "game_id": game_state.game_id,
    }
    await ws.send_json(token_msg)
    for admin_socket in handler.admin_sockets:
        if admin_socket is not ws:
            await admin_socket.send_json(token_msg)
    await handler.broadcast({"type": "rematch_started"})
    await handler.broadcast_state()


async def admin_confirm_intro_splash(
    handler: BeatifyWebSocketHandler,
    ws: web.WebSocketResponse,
    data: dict,
    game_state: GameState,
) -> None:
    """Handle admin confirm_intro_splash action (#403)."""
    round_before = game_state.round
    uri_before = (game_state.current_song or {}).get("uri")
    await game_state.confirm_intro_splash()
    if (
        game_state.phase == GamePhase.PLAYING
        and game_state.round == round_before
        and (game_state.current_song or {}).get("uri") != uri_before
    ):
        # #4192: the intro song failed and the round runs with another one.
        # Its guesses were cleared; same round number, so the clients need the
        # #3261 signal to reset theirs.
        await handler.broadcast({"type": "song_skipped", "round": game_state.round})
    await handler.broadcast_state()


async def admin_set_party_lights(
    handler: BeatifyWebSocketHandler,
    ws: web.WebSocketResponse,
    data: dict,
    game_state: GameState,
) -> None:
    """Handle admin set_party_lights action."""
    entity_ids = data.get("entity_ids", [])
    intensity = data.get("intensity", "medium")
    light_mode = data.get("light_mode", "dynamic")
    wled_presets = data.get("wled_presets")
    enabled = data.get("enabled", True)

    if enabled and entity_ids:
        await game_state.configure_party_lights(
            entity_ids, intensity, light_mode, wled_presets
        )
        _LOGGER.info(
            "Party Lights configured: %d lights, intensity=%s, mode=%s",
            len(entity_ids),
            intensity,
            light_mode,
        )
    else:
        await game_state.disable_party_lights()
        _LOGGER.info("Party Lights disabled")

    await ws.send_json({"type": "party_lights_updated", "enabled": enabled})


async def admin_kick_player(
    handler: BeatifyWebSocketHandler,
    ws: web.WebSocketResponse,
    data: dict,
    game_state: GameState,
) -> None:
    """Handle admin kick_player action — take a guest out of the game (#659/#2746).

    Two refusals were dropped here on 2026-09-08 after the design gate on
    #2746 picked option B: the phase check (LOBBY only) and the
    ``target.connected`` check. Between them they meant the case that started
    the issue — a guest who has to leave in the middle of a party, phone still
    in their pocket and connected — had no answer at all.

    What replaces them is not a second precondition but **recoverability**. In
    LOBBY the guest is still deleted outright, which is what #659 built and
    what the lobby wants: nothing has happened yet, and a leftover row is just
    clutter. From PLAYING onward the session survives and only
    ``sat_out_by_host`` is set, so the worst outcome of a mis-tap in a dark
    room is a guest who taps back in with their points intact.

    The host remains the one refusal that stays: removing them would leave the
    game with nobody who can run it.
    """
    target_name = data.get("player_name", "").strip()
    if not target_name:
        return

    target = game_state.get_player(target_name)
    if not target:
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_INVALID_ACTION,
                "message": "Player not found: " + target_name,
                "message_key": "PLAYER_NOT_FOUND",
                "player": target_name,
            }
        )
        return

    if target.is_admin:
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_INVALID_ACTION,
                "message": "Cannot remove admin",
                "message_key": "CANNOT_REMOVE_ADMIN",
            }
        )
        return

    if game_state.phase is GamePhase.LOBBY:
        # Nothing has been played, so there is nothing to preserve. Deleting
        # frees the MAX_PLAYERS slot too, which option D was right about and
        # which costs nothing before a game starts.
        removed_ws = target.ws
        game_state.remove_player(target.name)
        _LOGGER.info("Host removed %s from the lobby", target.name)
        # #3795: tell the removed phone, then let go of its socket. Without
        # this it stayed in handler.connections, saw no player of its own in
        # the frames and kept rendering a lobby/game it no longer belonged to.
        if removed_ws is not None and not removed_ws.closed:
            try:
                await removed_ws.send_json(
                    {
                        "type": "error",
                        "code": ERR_PLAYER_REMOVED,
                        "message": "Removed by the host",
                    }
                )
                await removed_ws.close()
            except (ConnectionError, RuntimeError):
                pass
        await handler.broadcast_state()
        return

    if not game_state.sit_out_player(target.name):
        await ws.send_json(
            {
                "type": "error",
                "code": ERR_INVALID_ACTION,
                "message": "Could not remove " + target_name,
                "message_key": "CANNOT_REMOVE_PLAYER",
                "player": target_name,
            }
        )
        return

    # #4108: the round may have been waiting on this guest alone. Leaving and
    # losing the connection run the same check.
    try:
        await game_state.trigger_early_reveal_if_complete()
    except Exception:  # noqa: BLE001
        _LOGGER.warning("Early-reveal check after sitting a guest out failed")

    await handler.broadcast_state()
