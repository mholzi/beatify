"""Shareable result cards for Beatify (Issue #120).

Generates Wordle-style emoji grids and share data for end-of-game sharing.
Read-only — does not modify scoring or game mechanics.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..const import SHARE_URL

if TYPE_CHECKING:
    from .player import PlayerSession

# Emoji mapping for round results
_RESULT_EMOJI: dict[str, str] = {
    "exact": "🟣",
    "scored": "🟢",
    "close": "🟡",
    "missed": "🔴",
}


def build_emoji_grid(
    player: PlayerSession,
    playlist_name: str,
    total_rounds: int,
    is_winner: bool = True,
) -> str:
    """Build Wordle-style emoji grid for text sharing.

    Args:
        player: PlayerSession with round_results populated
        playlist_name: Display name of the playlist
        total_rounds: Total rounds played in the game
        is_winner: Only winners (rank 1, ties included) get the crown (#3783)

    Returns:
        Formatted text string ready for clipboard/sharing

    """
    # Build emoji row from round results
    emoji_row = "".join(_RESULT_EMOJI.get(r, "⬜") for r in player.round_results)

    # Count stats
    scored_count = sum(
        1 for r in player.round_results if r in ("exact", "scored", "close")
    )
    exact_count = sum(1 for r in player.round_results if r == "exact")

    lines = [
        f"🎵 Beatify — {playlist_name}",
        f"{'👑' if is_winner else '🎮'} {player.name}: {player.score}pts",
        "",
        emoji_row,
        f"  {scored_count}/{total_rounds} correct | 🔥 Best Streak: {player.best_streak}",
        "",
        f"🎯 {exact_count} Exact | 💰 {player.bets_won}/{player.bets_placed} Bets",
    ]

    # Issue #2324: the collected row, as the span it covers rather than a list.
    # A share card is pasted into a chat, so twelve song titles would bury the
    # grid above it; "12 songs · 1968–2019" is the same brag in one line.
    # Omitted entirely at zero, like every other optional line here would be —
    # "0 songs collected" reads as a failure notice on a card meant to be shown.
    if player.collection:
        years = sorted(entry["year"] for entry in player.collection)
        lines.append("")
        lines.append(f"🗂️ {len(player.collection)} collected | {years[0]}–{years[-1]}")

    lines += [
        "",
        SHARE_URL,
    ]

    return "\n".join(lines)


def _fallback_playlist_name(playlist_path: str) -> str:
    """Readable name from a playlist file name (no display name available)."""
    stem = playlist_path.split("/")[-1].replace(".json", "").replace("-", " ")
    return stem.title()


def _playlist_display_name(game_state: Any, playlist_path: str) -> str:
    """The playlist's own display name (#3906).

    Songs carry it as ``_playlist_name`` (set when the playlist is loaded). A
    game whose songs do not (Crate Digger mixes, older state) falls back to the
    title-cased file name.
    """
    for song in getattr(game_state, "songs", None) or []:
        if (
            isinstance(song, dict)
            and song.get("_playlist_source") == playlist_path
            and isinstance(song.get("_playlist_name"), str)
            and song["_playlist_name"].strip()
        ):
            return song["_playlist_name"].strip()
    return _fallback_playlist_name(playlist_path)


def build_share_data(game_state: Any) -> dict[str, Any]:
    """Build complete share data for all players.

    Args:
        game_state: GameState instance with players and game info

    Returns:
        Dict with emoji_grids (per player name), playlist_name, total_rounds

    """
    # Extract playlist name
    playlist_name = "Unknown Playlist"
    if game_state.playlists:
        playlist_name = _playlist_display_name(game_state, game_state.playlists[0])
        # #3749: a mixed game must not read as a single-playlist game on a
        # card that gets shared. Keep the first name readable and count the
        # rest: "70S Hits + 1" stays one short line on the card.
        if len(game_state.playlists) > 1:
            playlist_name = f"{playlist_name} + {len(game_state.playlists) - 1}"

    total_rounds = game_state.round

    emoji_grids: dict[str, str] = {}
    # #1664 PR-2: players keyed by player_id — key the grid by display name
    # #3783: the crown belongs to rank 1 only (tied winners share it).
    top_score = max((p.score for p in game_state.players.values()), default=0)
    for player in game_state.players.values():
        emoji_grids[player.name] = build_emoji_grid(
            player, playlist_name, total_rounds, is_winner=player.score == top_score
        )

    return {
        "emoji_grids": emoji_grids,
        "playlist_name": playlist_name,
        "total_rounds": total_rounds,
        "share_url": SHARE_URL,
    }
