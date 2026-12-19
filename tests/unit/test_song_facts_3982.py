"""#3982: chart position, certification and awards reach the phone's reveal.

The reveal shows up to three short facts above the fun fact. The server picks
and normalises them from the playlist entry and sends a small language-neutral
field, ``song.facts``, only while the round is in REVEAL.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from custom_components.beatify.game.serializers import GameStateSerializer
from custom_components.beatify.game.song_facts import (
    best_certification,
    best_chart,
    count_awards,
    song_facts,
)
from custom_components.beatify.game.state import GamePhase
from custom_components.beatify.server.serializers import (
    build_state_message,
    redact_state_for_player,
)
from tests.conftest import make_game_state, make_songs

PLAYLISTS = Path(__file__).resolve().parents[2] / "custom_components/beatify/playlists"

CERT_LEVELS = {"diamond", "multiplatinum", "platinum", "gold", "silver"}
CHART_CODES = {"US", "UK", "DE", "AT", "CH", "FR", "IT", "ES", "CA", "ESC"}


class TestChart:
    def test_lowest_peak_over_all_countries_wins(self):
        chart = {"billboard_peak": 5, "uk_peak": 2, "german_peak": 9}
        assert best_chart(chart) == {"pos": 2, "countries": ["UK"]}

    def test_one_country_is_named(self):
        assert best_chart({"billboard_peak": 1}) == {"pos": 1, "countries": ["US"]}

    def test_countries_sharing_the_best_position_are_all_listed(self):
        chart = {
            "billboard_peak": 1,
            "uk_peak": 1,
            "german_peak": 1,
            "austrian_peak": 4,
        }
        assert best_chart(chart) == {"pos": 1, "countries": ["US", "UK", "DE"]}

    def test_every_peak_key_in_the_playlists_is_understood(self):
        keys = {
            "billboard_peak": "US",
            "us_peak": "US",
            "uk_peak": "UK",
            "german_peak": "DE",
            "austrian_peak": "AT",
            "swiss_peak": "CH",
            "fr_peak": "FR",
            "france_peak": "FR",
            "it_peak": "IT",
            "spain_peak": "ES",
            "canada_peak": "CA",
        }
        for key, code in keys.items():
            assert best_chart({key: 7}) == {"pos": 7, "countries": [code]}

    def test_two_keys_for_one_country_count_once(self):
        chart = {"billboard_peak": 3, "us_peak": 1}
        assert best_chart(chart) == {"pos": 1, "countries": ["US"]}

    def test_zero_null_and_empty_mean_no_data(self):
        assert best_chart({"billboard_peak": 0, "uk_peak": 0, "german_peak": 0}) is None
        assert best_chart({"billboard_peak": None, "uk_peak": ""}) is None
        assert best_chart({}) is None
        # a zero never wins over a real peak
        assert best_chart({"billboard_peak": 0, "uk_peak": 12}) == {
            "pos": 12,
            "countries": ["UK"],
        }

    def test_weeks_and_points_are_not_a_position(self):
        assert best_chart({"weeks_on_chart": 30, "eurovision_points": 200}) is None

    def test_eurovision_stands_alone_when_nothing_else_charted(self):
        chart = {"eurovision_position": 1, "country": "Austria", "eurovision_points": 5}
        assert best_chart(chart) == {"pos": 1, "countries": ["ESC"]}

    def test_eurovision_does_not_inflate_the_country_count(self):
        chart = {"eurovision_position": 1, "billboard_peak": 1}
        assert best_chart(chart) == {"pos": 1, "countries": ["US"]}

    def test_a_better_eurovision_place_beats_a_worse_chart_peak(self):
        chart = {"eurovision_position": 1, "uk_peak": 14}
        assert best_chart(chart) == {"pos": 1, "countries": ["ESC"]}

    @pytest.mark.parametrize(
        "junk",
        [None, "", "x", 5, [], [1], {"billboard_peak": "1"}, {"billboard_peak": True},
         {"billboard_peak": 1.5}, {"billboard_peak": -2}, {"billboard_peak": [1]}],
    )  # fmt: skip
    def test_malformed_data_yields_nothing(self, junk):
        assert best_chart(junk) is None


class TestCertification:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("Gold (US)", {"level": "gold", "country": "US"}),
            ("RIAA Gold", {"level": "gold", "country": "US"}),
            ("RIAA Platinum", {"level": "platinum", "country": "US"}),
            ("RIAA 3x Platinum", {"level": "platinum", "count": 3, "country": "US"}),
            ("3\u00d7 Platin (DE)", {"level": "platinum", "count": 3, "country": "DE"}),
            ("4x Platinum (UK)", {"level": "platinum", "count": 4, "country": "UK"}),
            ("4\u00d7 Platinum (UK)", {"level": "platinum", "count": 4, "country": "UK"}),
            ("Platin (DE)", {"level": "platinum", "country": "DE"}),
            ("Diamond (US)", {"level": "diamond", "country": "US"}),
            ("Diamond (France)", {"level": "diamond", "country": "FR"}),
            ("Gold (Germany)", {"level": "gold", "country": "DE"}),
            ("3\u00d7 Gold (DE)", {"level": "gold", "count": 3, "country": "DE"}),
            ("Silver (UK)", {"level": "silver", "country": "UK"}),
            ("Multi-Platinum (Italy)", {"level": "multiplatinum", "country": "IT"}),
            ("Multi-Platinum (Worldwide)", {"level": "multiplatinum"}),
            ("gold (us)", {"level": "gold", "country": "US"}),
            ("1x Platinum (US)", {"level": "platinum", "country": "US"}),
        ],
    )  # fmt: skip
    def test_spellings_are_normalised(self, raw, expected):
        assert best_certification([raw]) == expected

    def test_order_diamond_multiplatinum_platinum_gold_silver(self):
        order = [
            "Diamond (DE)",
            "6x Platinum (US)",
            "3x Platinum (US)",
            "Multi-Platinum (Italy)",
            "Platinum (UK)",
            "3x Gold (DE)",
            "Gold (US)",
            "Silver (UK)",
        ]
        # each entry beats every later one, whatever the list order
        for i, better in enumerate(order):
            for worse in order[i + 1 :]:
                expected = best_certification([better])
                assert best_certification([worse, better]) == expected
                assert best_certification([better, worse]) == expected

    def test_more_platinum_beats_less_and_diamond_beats_all(self):
        assert (
            best_certification(["2x Platinum (US)", "4x Platinum (UK)"])["count"] == 4
        )
        assert (
            best_certification(["27x Platinum (US)", "Diamond (FR)"])["level"]
            == "diamond"
        )

    def test_versions_and_other_programmes_are_skipped(self):
        for raw in (
            "Gold (UK, 2003 duet version)",
            "Gold (US, album track)",
            "Gold (US, compilation)",
            "Gold (US Latin)",
            "Gold (Atlantis)",
            "Golden Earring",
            "Triple Gold (UK)",
            "RIAA Gold (UK)",
            "0x Platinum (US)",
            "",
        ):
            assert best_certification([raw]) is None, raw

    def test_an_unreadable_entry_does_not_hide_a_readable_one(self):
        assert best_certification(["???", "Gold (US, album track)", "Silver (UK)"]) == {
            "level": "silver",
            "country": "UK",
        }

    @pytest.mark.parametrize(
        "junk", [None, "", 5, {}, [None], [5, {}, []], ["", "  "], True]
    )
    def test_malformed_data_yields_nothing(self, junk):
        assert best_certification(junk) is None


class TestAwards:
    def test_counts_distinct_prizes(self):
        assert (
            count_awards(
                ["Grammy Award - Record of the Year", "Brit Award - Song of the Year"]
            )
            == 2
        )
        assert count_awards(["Eurovision Winner 1969 (4-way tie)"]) == 1

    def test_nominations_are_left_out(self):
        awards = [
            "Grammy Award - Record of the Year",
            "Academy Award Nomination for Best Original Song",
            "Grammy nomination",
            "Grammy Award - Best Rap Song (nominated)",
            "Brit Award for Best British Single (Nomination, 1998)",
            "CMA Award Nomination - Musical Event of the Year",
        ]
        assert count_awards(awards) == 1

    def test_only_nominations_means_no_pill(self):
        assert (
            count_awards(
                [
                    "Grammy nomination",
                    "Academy Award nomination for Best Original Song (1995)",
                ]
            )
            == 0
        )

    def test_rankings_polls_and_sales_certificates_are_not_prizes(self):
        assert count_awards(["Rolling Stone - #2 Greatest Song of All Time"]) == 0
        assert count_awards(["Best Eurovision Song Ever (2005 poll)"]) == 0
        assert (
            count_awards(
                ["Recording Industry Association of America 'Songs of the Century'"]
            )
            == 0
        )
        assert count_awards(["Goldene Schallplatte (1974)"]) == 0

    def test_the_same_prize_twice_counts_once(self):
        assert count_awards(["Echo (2008)", "echo  (2008)", " Echo (2008) "]) == 1

    @pytest.mark.parametrize("junk", [None, "", 5, {}, [None, 5, {}, [], ""], True])
    def test_malformed_data_yields_nothing(self, junk):
        assert count_awards(junk) == 0


class TestSongFacts:
    def test_the_whole_payload(self):
        song = {
            "chart_info": {"billboard_peak": 1, "uk_peak": 3},
            "certifications": ["Platinum (US)", "4x Platinum (US)", "Gold (UK)"],
            "awards": [
                "Grammy Award - Record of the Year",
                "Grammy nomination",
                "Echo (1991)",
            ],
        }
        assert song_facts(song) == {
            "chart": {"pos": 1, "countries": ["US"]},
            "cert": {"level": "platinum", "count": 4, "country": "US"},
            "awards": 2,
        }

    def test_keys_appear_only_with_data(self):
        assert song_facts({"awards": ["Echo (1991)"]}) == {"awards": 1}
        assert song_facts({"certifications": ["Gold (US)"]}) == {
            "cert": {"level": "gold", "country": "US"}
        }

    @pytest.mark.parametrize(
        "song",
        [None, "x", [], {}, {"title": "x"},
         {"chart_info": {"billboard_peak": 0, "uk_peak": 0}, "certifications": [], "awards": []},
         {"chart_info": "x", "certifications": 5, "awards": {"a": 1}}],
    )  # fmt: skip
    def test_no_data_means_no_facts(self, song):
        assert song_facts(song) is None

    def test_does_not_change_the_song(self):
        song = {
            "chart_info": {"billboard_peak": 1},
            "certifications": ["Gold (US)"],
            "awards": ["x"],
        }
        before = json.dumps(song, sort_keys=True)
        song_facts(song)
        assert json.dumps(song, sort_keys=True) == before


# ---------------------------------------------------------------------------
# Anti-cheat: nothing in the payload before REVEAL
# ---------------------------------------------------------------------------

SONG = {
    "title": "Africa",
    "artist": "Toto",
    "year": 1982,
    "album_art": "/art.png",
    "fun_fact": "Written by David Paich.",
    "chart_info": {"billboard_peak": 1, "uk_peak": 3},
    "certifications": ["4x Platinum (US)"],
    "awards": ["Grammy Award - Record of the Year"],
}


def _game(phase: GamePhase):
    gs = make_game_state()
    gs.create_game(
        playlists=["test.json"],
        songs=make_songs(3),
        media_player="media_player.test",
        base_url="http://localhost:8123",
    )
    gs.current_song = dict(SONG)
    gs.phase = phase
    return gs


def _every_key(node):
    if isinstance(node, dict):
        for k, v in node.items():
            yield k
            yield from _every_key(v)
    elif isinstance(node, list):
        for v in node:
            yield from _every_key(v)


class TestOnlyInReveal:
    def test_reveal_carries_the_facts_for_every_recipient(self):
        gs = _game(GamePhase.REVEAL)
        admin = build_state_message(gs)
        player = redact_state_for_player(admin)
        expected = {
            "chart": {"pos": 1, "countries": ["US"]},
            "cert": {"level": "platinum", "count": 4, "country": "US"},
            "awards": 1,
        }
        assert admin["song"]["facts"] == expected
        assert player["song"]["facts"] == expected
        assert GameStateSerializer.serialize(gs)["song"]["facts"] == expected

    @pytest.mark.parametrize(
        "phase",
        [GamePhase.LOBBY, GamePhase.PLAYING, GamePhase.PAUSED, GamePhase.END],
    )
    def test_no_other_phase_carries_it_for_any_recipient(self, phase):
        gs = _game(phase)
        admin = build_state_message(gs)
        player = redact_state_for_player(admin)
        for message in (admin, player):
            assert "facts" not in set(_every_key(message))
            blob = json.dumps(message)
            for clue in (
                "platinum",
                "billboard_peak",
                "chart_info",
                "certifications",
                "Grammy",
            ):
                assert clue not in blob

    def test_playing_while_the_song_is_guessed_has_no_facts_even_with_data(self):
        gs = _game(GamePhase.PLAYING)
        message = build_state_message(gs)
        assert set(message["song"]) == {"artist", "title", "album_art"}
        assert "facts" not in set(_every_key(message))

    def test_a_song_without_data_has_no_key_in_reveal(self):
        gs = _game(GamePhase.REVEAL)
        gs.current_song = {
            "title": "x",
            "artist": "y",
            "year": 2000,
            "chart_info": {"billboard_peak": 0},
        }
        assert "facts" not in build_state_message(gs)["song"]

    def test_malformed_playlist_data_does_not_break_the_reveal(self):
        gs = _game(GamePhase.REVEAL)
        gs.current_song = {
            "title": "x",
            "artist": "y",
            "year": 2000,
            "chart_info": "oops",
            "certifications": {"a": 1},
            "awards": 7,
        }
        message = build_state_message(gs)
        assert message["song"]["title"] == "x"
        assert "facts" not in message["song"]


# ---------------------------------------------------------------------------
# Every real playlist entry: no invalid pill
# ---------------------------------------------------------------------------


def _all_songs():
    files = sorted(PLAYLISTS.rglob("*.json"))
    assert len(files) >= 60, "playlists not found"
    for path in files:
        data = json.loads(path.read_text(encoding="utf-8"))
        for song in data.get("songs", []):
            yield path.name, song


def _valid(facts) -> bool:
    if set(facts) - {"chart", "cert", "awards"} or not facts:
        return False
    chart = facts.get("chart")
    if chart is not None:
        ok = (
            set(chart) == {"pos", "countries"}
            and isinstance(chart["pos"], int)
            and not isinstance(chart["pos"], bool)
            and chart["pos"] >= 1
            and chart["countries"]
            and set(chart["countries"]) <= CHART_CODES
            and len(set(chart["countries"])) == len(chart["countries"])
            and ("ESC" not in chart["countries"] or chart["countries"] == ["ESC"])
        )
        if not ok:
            return False
    cert = facts.get("cert")
    if cert is not None:
        if cert.get("level") not in CERT_LEVELS or set(cert) - {
            "level",
            "count",
            "country",
        }:
            return False
        count = cert.get("count")
        if count is not None and not (isinstance(count, int) and 2 <= count <= 99):
            return False
        if count is not None and cert["level"] in {"diamond", "multiplatinum"}:
            return False
        country = cert.get("country")
        if country is not None and not (
            isinstance(country, str) and len(country) == 2 and country.isupper()
        ):
            return False
    awards = facts.get("awards")
    if awards is not None and not (
        isinstance(awards, int) and not isinstance(awards, bool) and awards >= 1
    ):
        return False
    return True


class TestRealPlaylists:
    def test_no_song_yields_an_invalid_pill(self):
        counts = {0: 0, 1: 0, 2: 0, 3: 0}
        for name, song in _all_songs():
            facts = song_facts(song)
            if facts is None:
                counts[0] += 1
                continue
            assert _valid(facts), (name, song.get("title"), facts)
            # JSON-safe, so it can go into the websocket frame
            assert json.loads(json.dumps(facts)) == facts
            counts[len(facts)] += 1
        assert sum(counts.values()) > 8000
        assert counts[1] and counts[2] and counts[3]

    def test_a_zero_only_chart_entry_never_makes_a_pill(self):
        zero_only = 0
        for name, song in _all_songs():
            chart = song.get("chart_info")
            if not isinstance(chart, dict):
                continue
            peaks = [
                v
                for k, v in chart.items()
                if k.endswith("_peak") or k == "eurovision_position"
            ]
            if peaks and all(not v for v in peaks):
                zero_only += 1
                assert "chart" not in (song_facts(song) or {}), (
                    name,
                    song.get("title"),
                )
        assert zero_only > 0

    def test_every_certification_spelling_is_understood_or_deliberately_skipped(self):
        skipped = set()
        for _name, song in _all_songs():
            certs = song.get("certifications")
            if not isinstance(certs, list):
                continue
            for raw in certs:
                if best_certification([raw]) is None:
                    skipped.add(raw)
        # Versions, album tracks, compilations and a different (Latin) programme.
        assert skipped == {
            "Gold (US Latin)",
            "Gold (UK, 2003 duet version)",
            "Gold (US, album track)",
            "Gold (US, compilation)",
        }

    def test_every_skipped_award_is_a_nomination_ranking_poll_or_certificate(self):
        skipped = set()
        for _name, song in _all_songs():
            awards = song.get("awards")
            if not isinstance(awards, list):
                continue
            for raw in awards:
                if isinstance(raw, str) and raw.strip() and count_awards([raw]) == 0:
                    skipped.add(raw)
        assert skipped
        for raw in skipped:
            low = raw.lower()
            assert any(
                word in low
                for word in (
                    "nomin",
                    "goldene schallplatte",
                    "greatest song",
                    "songs of the century",
                    "poll",
                )
            ), raw

    def test_atemlos_is_the_three_pill_case(self):
        songs = [
            s for _n, s in _all_songs() if s.get("title") == "Atemlos durch die Nacht"
        ]
        assert songs
        best = max(songs, key=lambda s: len(song_facts(s) or {}))
        facts = song_facts(best)
        assert facts == {
            "chart": facts["chart"],
            "cert": facts["cert"],
            "awards": facts["awards"],
        }
