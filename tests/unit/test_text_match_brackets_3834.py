"""Bracketed title qualifiers must not turn correct guesses into near misses (#3834)."""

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
            "Get Lucky",
            "Get Lucky (Radio Edit) [feat. Pharrell Williams and Nile Rodgers]",
        ),
        ("Bullitt", "Bullitt (Main Title) [Movie Version]"),
        ("Immigrant Song", 'Immigrant Song [from "The Girl with the Dragon Tattoo"]'),
        ("Showing Out", "Showing Out (Get Fresh At the Weekend) [7''Version]"),
        ("Itchycoo Park", "Itchycoo Park (Stereo Version) - 2013 Remaster"),
    ],
)
def test_bracket_qualifiers_are_exact(guess, truth):
    assert classify_field(guess, truth) == STATUS_EXACT


def test_stacked_mixed_qualifiers():
    assert normalize("X (A) [B] (C)") == "x"


def test_only_brackets_not_reduced_to_empty():
    assert normalize("[Intro]") == "intro"
    assert normalize("(Untitled)") == "untitled"
    assert classify_field("Intro", "[Intro]") == STATUS_EXACT


def test_non_trailing_brackets_kept():
    assert normalize("Song [Live] Part 2") == "song live part 2"
