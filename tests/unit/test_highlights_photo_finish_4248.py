"""#4248: repeated photo finishes must not fill the whole highlights reel."""

from __future__ import annotations

from custom_components.beatify.game.highlights import HighlightsTracker


def test_only_one_photo_finish_and_other_highlights_get_slots():
    tracker = HighlightsTracker()
    for round_num in (3, 4, 8):
        tracker.record_photo_finish(["Alice", "Bob"], round_num)
    tracker.record_speed_record("Alice", 2.1, 5)
    tracker.record_exact_match("Bob", "Song", 1984, 6)

    top = tracker.to_dict()

    assert [h["type"] for h in top] == ["photo_finish", "exact_match", "speed_record"]
    assert top[0]["round"] == 3
