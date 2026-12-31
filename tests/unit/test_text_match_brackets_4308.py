"""Dangling trailing dash and bracketed remix tags must match exact (#4308)."""

from __future__ import annotations

import pytest

from custom_components.beatify.game.text_match import (
    STATUS_EXACT,
    classify_field,
    normalize,
)


@pytest.mark.parametrize(
    ("guess", "truth"),
    [
        (
            "All That Matters (feat. Troels Abrahamsen) -",
            "All That Matters (feat. Troels Abrahamsen) - [ARTBAT Remix] [Mixed]",
        ),
        (
            "All That Matters (feat. Troels Abrahamsen) - ",
            "All That Matters (feat. Troels Abrahamsen) - [ARTBAT Remix] [Mixed]",
        ),
        (
            "All That Matters",
            "All That Matters (feat. Troels Abrahamsen) - [ARTBAT Remix] [Mixed]",
        ),
        (
            "All That Matters (feat. Troels Abrahamsen) -",
            "All That Matters - (ARTBAT Remix Mixed)",
        ),
        (
            "All That Matters -",
            "All That Matters [ARTBAT Remix] [Mixed]",
        ),
    ],
)
def test_trailing_dash_and_brackets_are_exact(guess: str, truth: str) -> None:
    assert classify_field(guess, truth) == STATUS_EXACT


def test_trailing_dash_stripped_before_parenthetical() -> None:
    assert (
        normalize("All That Matters (feat. Troels Abrahamsen) -") == "all that matters"
    )
    assert normalize("All That Matters -") == "all that matters"
    assert normalize("All That Matters - ") == "all that matters"


def test_hyphenated_words_not_stripped() -> None:
    assert normalize("Spider-Man") == "spiderman"
    assert normalize("A-ha") == "aha"
    assert normalize("Song -5") == "song 5"
