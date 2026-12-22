"""#2588: the cover hint appears only where the fun fact really contradicts.

A cover's fun fact often names the year of the ORIGINAL — right next to the
answer, with the report button beside it. That is how #2587 came about: "Randy
Newman wrote the song in 1972" sat next to the correct answer 1986, and a
player reported an error that was none.

Design variant D of four: show the hint **only on a real contradiction** and name
the number it is about. #4026: the evidence is the wording of the fun fact, not
``alt_artists``.
"""

from __future__ import annotations

from custom_components.beatify.game.serializers import GameStateSerializer as S
from custom_components.beatify.game.state import GamePhase
from custom_components.beatify.server.serializers import (
    build_state_message,
    redact_state_for_player,
)
from tests.conftest import make_game_state, make_songs


def _song(**kw):
    basis = {
        "title": "You Can Leave Your Hat On",
        "artist": "Joe Cocker",
        "year": 1986,
        "alt_artists": ["Randy Newman"],
        "fun_fact": "Randy Newman wrote and recorded it in 1972.",
    }
    basis.update(kw)
    return basis


class TestCoverOriginalYear:
    def test_the_real_case_from_2587(self):
        assert S._cover_original_year(_song()) == 1972

    def test_alt_artists_alone_is_no_cover_marker(self):
        """#4026: they are the wrong answers of the Artist Challenge."""
        fire = _song(
            title="We Didn't Start the Fire",
            artist="Billy Joel",
            year=1989,
            fun_fact=(
                "The song lists 118 historical events and figures from 1949-1989."
            ),
        )
        assert S._cover_original_year(fire) is None

    def test_a_later_year_is_never_the_original(self):
        """#4026: Blinding Lights said "2021 was the original" for 2019."""
        s = _song(year=2019, fun_fact="Billboard's 2021 cover of the year list.")
        assert S._cover_original_year(s) is None

    def test_a_cover_needs_no_alt_artists(self):
        s = _song(alt_artists=[], fun_fact="A cover of The Troggs' 1967 hit.")
        assert S._cover_original_year(s) == 1967

    def test_a_rerelease_is_not_a_cover(self):
        s = _song(fun_fact="Originally released in 1983, it charted again later.")
        assert S._cover_original_year(s) is None

    def test_cue_and_year_must_share_a_sentence(self):
        s = _song(fun_fact="It is a cover of an old song. Cocker toured in 1972.")
        assert S._cover_original_year(s) is None

    def test_a_year_in_the_title_is_ignored(self):
        s = _song(
            title="1969 Revisited",
            fun_fact="A cover of the B-side 1969 Revisited.",
        )
        assert S._cover_original_year(s) is None

    def test_no_hint_when_the_fun_fact_agrees(self):
        s = _song(fun_fact="A cover of a song, recorded in 1986 for the film.")
        assert S._cover_original_year(s) is None

    def test_no_hint_without_a_fun_fact(self):
        assert S._cover_original_year(_song(fun_fact="")) is None

    def test_a_translated_fun_fact_counts_too(self):
        """The server does not know which language the player reads, and a
        translation can carry the number where the original paraphrases it."""
        s = _song(fun_fact="Newman's version came first.")
        s["fun_fact_de"] = "Ursprünglich von Randy Newman, 1972 aufgenommen."
        assert S._cover_original_year(s) == 1972

    def test_the_earliest_matching_year_wins(self):
        s = _song(fun_fact="A cover of the 1972 song, itself a remake of a 1961 one.")
        assert S._cover_original_year(s) == 1961

    def test_a_missing_year_field_yields_nothing(self):
        assert S._cover_original_year(_song(year=None)) is None


# ---------------------------------------------------------------------------
# #4003: the field must reach the screens that render it
# ---------------------------------------------------------------------------


def _game(phase):
    gs = make_game_state()
    gs.create_game(
        playlists=["test.json"],
        songs=make_songs(3),
        media_player="media_player.test",
        base_url="http://localhost:8123",
    )
    gs.current_song = dict(_song(album_art="/art.png"))
    gs.phase = phase
    return gs


class TestRevealPayload4003:
    """The phone (player-reveal.js) and the TV (dashboard.js) both read
    ``song.cover_original_year`` from the REVEAL frame. #2598 only put it into
    the PLAYING frame's ``admin_song``, so the hint never showed anywhere."""

    def test_reveal_song_carries_the_original_year_for_every_recipient(self):
        gs = _game(GamePhase.REVEAL)
        admin = build_state_message(gs)
        player = redact_state_for_player(admin)
        assert admin["song"]["cover_original_year"] == 1972
        assert player["song"]["cover_original_year"] == 1972

    def test_reveal_song_carries_none_for_an_original(self):
        gs = _game(GamePhase.REVEAL)
        gs.current_song = dict(_song(fun_fact="Recorded for the film."))
        assert build_state_message(gs)["song"]["cover_original_year"] is None

    def test_playing_frame_does_not_carry_it(self):
        gs = _game(GamePhase.PLAYING)
        message = build_state_message(gs)
        assert "cover_original_year" not in message.get("song", {})
        assert "cover_original_year" not in message.get("admin_song", {})
