"""#4193 — title & artist guesses must not count as exact year hits."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

from custom_components.beatify.game.state import GamePhase
from tests.conftest import make_songs
from tests.unit.conftest import make_game_state


async def _play_round(*, title_artist_mode: bool) -> list[dict]:
    state = make_game_state()
    state.create_game(
        playlists=["test.json"],
        songs=make_songs(5),
        media_player="media_player.test",
        base_url="http://localhost:8123",
    )
    state.add_player("Alice", MagicMock())
    state._stats_service = MagicMock()
    state._stats_service.record_song_result = AsyncMock()
    state.title_artist_mode = title_artist_mode
    state.phase = GamePhase.PLAYING
    state.current_song = dict(make_songs(1)[0])

    player = state.get_player("Alice")
    player.submitted = True
    player.submission_time = state.current_time()
    if not title_artist_mode:
        player.current_guess = state.current_song["year"]

    await state.end_round()

    state._stats_service.record_song_result.assert_awaited_once()
    return state._stats_service.record_song_result.await_args.args[1]


async def test_title_artist_round_records_no_year_results():
    assert await _play_round(title_artist_mode=True) == []


async def test_year_round_still_records_the_exact_hit():
    assert await _play_round(title_artist_mode=False) == [
        {"submitted": True, "years_off": 0}
    ]
