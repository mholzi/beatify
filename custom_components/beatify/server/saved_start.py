"""Turn the saved setup into a start-game payload (#4111).

The setup blob (``setup_state.read_setup``) stores the admin page's
``localStorage`` settings verbatim. ``beatify.start_game`` has no browser, so
the mapping that ``admin.js`` does in ``buildGameOptionsPayload`` happens here.
A new game option has to be added in both places; a test compares the keys.
"""

from __future__ import annotations

from typing import Any

from custom_components.beatify.const import (
    DEFAULT_ROUND_DURATION,
    DIFFICULTY_DEFAULT,
    PROVIDER_DEFAULT,
    SAMPLE_DURATION_OPTIONS,
)
from custom_components.beatify.game.config import is_valid_round_duration

#: payload key -> (saved settings key, the admin page's default)
_FLAGS: dict[str, tuple[str, bool]] = {
    "artist_challenge_enabled": ("artistChallenge", True),
    "artist_penalty_enabled": ("artistPenalty", False),
    "movie_quiz_enabled": ("movieQuiz", True),
    "intro_mode_enabled": ("introMode", False),
    "closest_wins_mode": ("closestWinsMode", False),
    "sudden_death_mode": ("suddenDeathMode", False),
    "title_artist_mode": ("titleArtistMode", False),
    "title_artist_race_mode": ("titleArtistRaceMode", False),
    "title_only_mode": ("titleOnlyMode", False),
    "title_artist_choice_mode": ("titleArtistChoiceMode", False),
    "rampup_order_enabled": ("rampupOrder", False),
    "finale_double_enabled": ("finaleDouble", False),
    "finale_tiebreaker_enabled": ("finaleTiebreaker", False),
    "comeback_token_enabled": ("comebackToken", False),
    "difficulty_bet_scaling_enabled": ("difficultyBetScaling", False),
    "sabotage_enabled": ("sabotage", False),
    "sabotage_refill_enabled": ("sabotageRefill", False),
}


def _number(value: Any) -> float | None:
    """A stored number, also as the string an older build wrote (#1867)."""
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        return None
    try:
        number = float(value)
    except ValueError:
        return None
    return number if number == number and abs(number) != float("inf") else None


def start_body_from_setup(
    setup: dict[str, Any], output: dict[str, Any]
) -> dict[str, Any]:
    """Build the start-game body from a complete setup blob.

    ``output`` holds the stored TTS and party-light settings.
    """
    settings = setup.get("game_settings") or {}

    body: dict[str, Any] = {}
    for key, (stored, default) in _FLAGS.items():
        value = settings.get(stored)
        body[key] = value if isinstance(value, bool) else default
    # #1180: Title & Artist replaces the year round, and with it these two.
    if body["title_artist_mode"]:
        body["artist_challenge_enabled"] = False
        body["closest_wins_mode"] = False
    else:
        body["title_artist_race_mode"] = False
        body["title_only_mode"] = False
        body["title_artist_choice_mode"] = False
    if body["title_artist_race_mode"]:
        body["title_artist_choice_mode"] = False

    duration = _number(settings.get("duration"))
    # #4299: 0 is the "♪ Song" timer, a valid pick like the seconds.
    if duration is not None and is_valid_round_duration(round(duration)):
        body["round_duration"] = round(duration)
    sample = _number(settings.get("sampleDuration"))
    body["sample_duration"] = (
        int(sample)
        if sample in SAMPLE_DURATION_OPTIONS
        and sample < body.get("round_duration", DEFAULT_ROUND_DURATION)
        else 0
    )
    max_rounds = _number(settings.get("maxRounds"))
    body["max_rounds"] = int(max_rounds) if max_rounds and max_rounds > 0 else 0
    body["reveal_auto_advance"] = settings.get("revealAutoAdvance", 0)

    body["difficulty"] = settings.get("difficulty") or DIFFICULTY_DEFAULT
    body["provider"] = settings.get("provider") or PROVIDER_DEFAULT
    body["language"] = settings.get("language") or "en"
    body["playlists"] = [
        path
        for entry in settings.get("selectedPlaylists") or []
        if (path := entry.get("path") if isinstance(entry, dict) else entry)
    ]
    body["media_player"] = setup.get("last_player")
    body["tts"] = output.get("tts")
    body["party_lights"] = output.get("party_lights")
    return body
