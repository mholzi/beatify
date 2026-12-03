"""#3691: the reaction bar must not cover the Wrong-year confirm buttons."""

from __future__ import annotations

import re
from pathlib import Path

_WWW = Path(__file__).resolve().parents[2] / "custom_components" / "beatify" / "www"
_CSS = re.sub(r"/\*.*?\*/", "", (_WWW / "css" / "styles.css").read_text(), flags=re.S)
_JS = (_WWW / "js" / "player-reveal.js").read_text()


def test_reveal_reserves_bottom_space_while_confirm_open():
    m = re.search(
        r"#reveal-view:has\(\.reveal-report-confirm:not\(\.hidden\)\) \.reveal-container\s*\{([^}]*)\}",
        _CSS,
    )
    assert m, "missing bottom padding rule for the open confirm"
    assert "padding-bottom" in m.group(1)


def test_admin_bar_variant_reserves_more_space():
    assert re.search(
        r"main:has\(\.admin-control-bar:not\(\.hidden\)\) #reveal-view:has\(\.reveal-report-confirm:not\(\.hidden\)\)",
        _CSS,
    )


def test_show_confirm_scrolls_into_view():
    body = _JS.split("function _showReportConfirm", 1)[1].split(
        "function _hideReportConfirm", 1
    )[0]
    assert "scrollIntoView" in body
