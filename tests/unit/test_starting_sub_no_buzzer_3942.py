"""#3942 - the starting screen must not tell guests to grab a buzzer.

Beatify has no buzzer: guests answer on their phones. The line lives in every
locale file and as the HTML default on the TV and the player page.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

WWW = Path(__file__).parents[2] / "custom_components" / "beatify" / "www"
LOCALES = ("en", "de", "es", "fr", "it", "nl")
BUZZER = re.compile(r"buzzer|pulsador|pulsante", re.IGNORECASE)


def test_starting_sub_has_no_buzzer_in_any_locale():
    for loc in LOCALES:
        data = json.loads((WWW / "i18n" / f"{loc}.json").read_text(encoding="utf-8"))
        sub = data["starting"]["sub"]
        assert not BUZZER.search(sub), f"{loc}: {sub}"


def test_starting_sub_has_no_buzzer_in_html_defaults():
    for page in ("dashboard.html", "player.html"):
        html = (WWW / page).read_text(encoding="utf-8")
        match = re.search(r'data-i18n="starting\.sub">([^<]*)<', html)
        assert match, page
        assert not BUZZER.search(match.group(1)), f"{page}: {match.group(1)}"
