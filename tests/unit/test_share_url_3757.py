"""#3757: share text and share card image point to the same URL."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from custom_components.beatify.const import SHARE_URL
from custom_components.beatify.game.share import build_share_data

PLAYER_END_JS = (
    Path(__file__).resolve().parents[2]
    / "custom_components/beatify/www/js/player-end.js"
)


def test_share_data_carries_the_share_url() -> None:
    state = SimpleNamespace(playlists=["70s-hits.json"], round=10, players={})
    assert build_share_data(state)["share_url"] == SHARE_URL


def test_card_image_uses_share_url_from_share_data() -> None:
    js = PLAYER_END_JS.read_text(encoding="utf-8")
    assert "shareData.share_url" in js
    assert "beatify.life" not in js
    assert "beatify.fun" not in js
