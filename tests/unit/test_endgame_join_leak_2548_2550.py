"""#2548, #2549 and #2550 — three end-of-game / join-time mismatches.

* #2548: the speaker crowned the highest scorer while the screen crowned the
  sudden-death survivor.
* #2549: the join screen turned guests away during PAUSED, although
  ``add_player`` would have accepted them.
* #2550: an active artist challenge shipped the answer to every player socket.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

from custom_components.beatify.game.state import GamePhase
from custom_components.beatify.server.serializers import (
    REDACTED_PLACEHOLDER,
    build_game_status_response,
    redact_state_for_player,
)
from tests.conftest import make_game_state, make_songs


def _make_game(names, *, songs=5, **create_kwargs):
    gs = make_game_state()
    gs.create_game(
        playlists=["t.json"],
        songs=make_songs(songs),
        media_player="media_player.x",
        base_url="http://h",
        **create_kwargs,
    )
    for n in names:
        ws = MagicMock()
        ws.closed = False
        gs.add_player(n, ws)
        gs.get_player(n).connected = True
    return gs


# ---------------------------------------------------------------------------
# #2548 — the speaker must agree with the screen
# ---------------------------------------------------------------------------


def _tts_game():
    gs = _make_game(["Alice", "Bob"])
    gs._tts_service = "tts.google"
    gs._tts_announce_winner = True
    gs._tts_announce_podium = True
    gs._tts_announce = AsyncMock()
    return gs


class TestSuddenDeathAnnouncements:
    async def test_winner_is_the_survivor_not_the_high_scorer(self):
        gs = _tts_game()
        gs.sudden_death_mode = True
        alice = gs.get_player("Alice")
        bob = gs.get_player("Bob")
        alice.score = 120
        alice.eliminated = True
        alice.eliminated_round = 8
        bob.score = 95

        await gs.announce_winner()

        spoken = gs._tts_announce.await_args.args[0]
        assert "Bob" in spoken
        assert "Alice" not in spoken

    async def test_podium_follows_the_leaderboard_order(self):
        gs = _tts_game()
        gs.sudden_death_mode = True
        alice = gs.get_player("Alice")
        bob = gs.get_player("Bob")
        alice.score = 120
        alice.eliminated = True
        alice.eliminated_round = 8
        bob.score = 95

        await gs.announce_podium()

        spoken = gs._tts_announce.await_args.args[0]
        # Bottom-up: 2nd is read first, 1st last.
        assert spoken.index("Bob") > spoken.index("Alice")

    async def test_normal_game_still_crowns_the_high_scorer(self):
        gs = _tts_game()
        gs.get_player("Alice").score = 120
        gs.get_player("Bob").score = 95

        await gs.announce_winner()

        assert "Alice" in gs._tts_announce.await_args.args[0]


# ---------------------------------------------------------------------------
# #2549 — a paused game still accepts joins
# ---------------------------------------------------------------------------


class TestJoinWhilePaused:
    def test_paused_can_join(self):
        gs = _make_game(["Alice"])
        gs.phase = GamePhase.PAUSED

        payload = build_game_status_response(gs, gs.game_id)

        assert payload["can_join"] is True

    def test_ended_still_cannot_join(self):
        gs = _make_game(["Alice"])
        gs.phase = GamePhase.END

        payload = build_game_status_response(gs, gs.game_id)

        assert payload["can_join"] is False


# ---------------------------------------------------------------------------
# #2947 — a guest holding the finished game's id finds the rematch lobby
# ---------------------------------------------------------------------------


class TestStatusAfterRematch:
    def test_predecessor_id_answers_for_the_rematch(self):
        gs = _make_game(["Alice"])
        old_id = gs.game_id
        gs.phase = GamePhase.END
        gs.rematch_game()

        payload = build_game_status_response(gs, old_id)

        assert payload["exists"] is True
        assert payload["phase"] == "LOBBY"
        assert payload["can_join"] is True
        assert payload["game_id"] == gs.game_id
        assert payload["game_id"] != old_id

    def test_rejoin_follows_the_open_game_3794(self):
        """A fresh game after a restart has an unrelated id (#3794)."""
        gs = _make_game(["Alice"])

        payload = build_game_status_response(gs, "deadgame1", rejoin=True)

        assert payload["exists"] is True
        assert payload["can_join"] is True
        assert payload["game_id"] == gs.game_id

    def test_unknown_id_without_rejoin_stays_unknown_3794(self):
        gs = _make_game(["Alice"])

        payload = build_game_status_response(gs, "deadgame1")

        assert payload["exists"] is False

    def test_rejoin_without_any_game_is_still_unknown_3794(self):
        payload = build_game_status_response(None, "deadgame1", rejoin=True)

        assert payload["exists"] is False

    def test_current_id_carries_no_redirect(self):
        gs = _make_game(["Alice"])
        gs.phase = GamePhase.END
        gs.rematch_game()

        payload = build_game_status_response(gs, gs.game_id)

        assert payload["exists"] is True
        assert "game_id" not in payload

    def test_only_one_generation_back(self):
        gs = _make_game(["Alice"])
        first_id = gs.game_id
        gs.phase = GamePhase.END
        gs.rematch_game()
        gs.phase = GamePhase.END
        gs.rematch_game()

        assert build_game_status_response(gs, first_id)["exists"] is False

    def test_new_game_forgets_the_predecessor(self):
        gs = _make_game(["Alice"])
        gs.phase = GamePhase.END
        gs.rematch_game()
        assert gs.rematched_from_game_id is not None

        gs.create_game(
            playlists=["t.json"],
            songs=make_songs(5),
            media_player="media_player.x",
            base_url="http://h",
        )

        assert gs.rematched_from_game_id is None

    async def test_end_game_forgets_the_predecessor(self):
        gs = _make_game(["Alice"])
        old_id = gs.game_id
        gs.phase = GamePhase.END
        gs.rematch_game()

        await gs.end_game()

        assert gs.rematched_from_game_id is None
        assert build_game_status_response(gs, old_id)["exists"] is False


# ---------------------------------------------------------------------------
# #2550 — the artist challenge answer must not reach players
# ---------------------------------------------------------------------------


class TestArtistChallengeRedaction:
    def test_artist_is_redacted_during_the_challenge(self):
        message = {
            "type": "state",
            "phase": "PLAYING",
            "artist_challenge": {"options": ["Queen", "Abba"]},
            "song": {"artist": "Queen", "title": "Bohemian Rhapsody", "album_art": "x"},
        }

        out = redact_state_for_player(message)

        assert out["song"]["artist"] == REDACTED_PLACEHOLDER
        assert out["song"]["title"] == "Bohemian Rhapsody"
        assert out["song"]["album_art"] == "x"
        assert message["song"]["artist"] == "Queen", "input must not be mutated"

    def test_reveal_is_untouched(self):
        message = {
            "type": "state",
            "phase": "REVEAL",
            "artist_challenge": {"options": ["Queen"]},
            "song": {"artist": "Queen", "title": "Bohemian Rhapsody"},
        }

        assert redact_state_for_player(message)["song"]["artist"] == "Queen"

    def test_no_challenge_leaves_the_artist_alone(self):
        message = {
            "type": "state",
            "phase": "PLAYING",
            "song": {"artist": "Queen", "title": "Bohemian Rhapsody"},
        }

        assert redact_state_for_player(message)["song"]["artist"] == "Queen"

    def test_title_artist_mode_still_redacts_both(self):
        message = {
            "type": "state",
            "phase": "PLAYING",
            "title_artist_mode": True,
            "artist_challenge": {"options": ["Queen"]},
            "song": {"artist": "Queen", "title": "Bohemian Rhapsody"},
        }

        out = redact_state_for_player(message)

        assert out["song"]["artist"] == REDACTED_PLACEHOLDER
        assert out["song"]["title"] == REDACTED_PLACEHOLDER
