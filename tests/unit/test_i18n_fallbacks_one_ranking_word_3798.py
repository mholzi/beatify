"""#3798: English markup fallbacks and one word for the ranking."""

import json
import re
from pathlib import Path

WWW = Path(__file__).resolve().parents[2] / "custom_components" / "beatify" / "www"
LOCALES = ["en", "de", "es", "fr", "it", "nl"]


def _html(name):
    return (WWW / name).read_text(encoding="utf-8")


def test_markup_fallbacks_are_english():
    assert 'data-i18n="dashboard.wakeLockTitle">Keep screen awake?<' in _html(
        "dashboard.html"
    )
    assert re.search(r'data-i18n="admin.rematch">Rematch<', _html("player.html"))
    for name in ("dashboard.html", "player.html", "admin.html"):
        assert "Revanche</" not in _html(name)
        assert "Bildschirm wachhalten" not in _html(name)


def test_one_word_for_the_ranking():
    for loc in LOCALES:
        board = json.loads((WWW / "i18n" / f"{loc}.json").read_text(encoding="utf-8"))[
            "leaderboard"
        ]
        assert board["standings"] == board["title"], loc
    for name in ("dashboard.html", "player.html", "admin.html"):
        assert 'data-i18n="leaderboard.standings">Standings<' not in _html(name)
