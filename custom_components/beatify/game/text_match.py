"""Pure text-matching helpers for Title & Artist guessing mode (Issue #1180).

This module is intentionally pure and dependency-free: it imports only the
standard library and the project's tuning constants. It backs per-field
classification (title and artist are matched independently) used by the game
challenge, scoring, and serializer layers in later phases.
"""

from __future__ import annotations

import re
import unicodedata

from custom_components.beatify.const import (
    FUZZY_BUDGET_LEN_DIVISOR,
    FUZZY_EXTRA_EDIT_LENGTHS,
    FUZZY_MAX_EDITS,
    FUZZY_MIN_LEN,
    MAX_GUESS_LEN,
    NEAR_MISS_MAX_RATIO,
)

# Per-field classification statuses. These exact strings cross the WebSocket
# boundary (serializers + frontend), so do not rename them.
STATUS_EXACT = "exact"
STATUS_FUZZY = "fuzzy"
STATUS_NEAR_MISS = "near_miss"
STATUS_WRONG = "wrong"
STATUS_SKIPPED = "skipped"

# A guess shares a "significant" word with the truth if a token at least this
# long appears in both — catches partial titles ("Bohemian" for "Bohemian
# Rhapsody") that edit-distance ratio alone would call wrong.
_MIN_SHARED_TOKEN_LEN = 4

# Leading article ("the", "a", "an") followed by whitespace.
_LEADING_ARTICLE_RE = re.compile(r"^(?:the|a|an)\s+")
# A trailing bracketed qualifier, e.g. "(Remastered)" / "[feat. X]" / "[Movie
# Version]". Applied repeatedly so stacked qualifiers ("X (A) [B]") all go.
_PARENTHETICAL_RE = re.compile(r"\s*(?:\([^)]*\)|\[[^\]]*\])\s*$")
# A trailing dash-suffix, e.g. " - 2009 Remaster", or a dangling " -".
_DASH_SUFFIX_RE = re.compile(r"\s+-(?:\s+.*|\s*)$")
# A featured-artist segment, e.g. "feat. X" / "ft. X" (matches to end).
_FEAT_RE = re.compile(r"\s+(?:feat\.?|ft\.?)\s+.*$", re.IGNORECASE)
# Anything that is not a word character or whitespace (punctuation).
_PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)
# Runs of whitespace.
_WHITESPACE_RE = re.compile(r"\s+")


def _strip_diacritics(text: str) -> str:
    """Return ``text`` with combining diacritical marks removed (é -> e)."""
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _strip_trailing_qualifiers(text: str) -> str:
    """Repeatedly strip trailing ``(...)`` / ``[...]`` qualifiers (#3834).

    Falls back to ``text`` unchanged if stripping would leave nothing (a title
    that is only a bracketed phrase).
    """
    stripped = text
    while True:
        shorter = _PARENTHETICAL_RE.sub("", stripped)
        if shorter == stripped:
            break
        stripped = shorter
    return stripped if stripped.strip() else text


def display_title(text: str) -> str:
    """Return ``text`` without version suffixes, keeping case and accents (#4325).

    Same qualifiers ``normalize`` ignores for matching: "- Remastered 2011",
    "(Live)", "feat. X". Used for the tiles players pick from.
    """
    result = _strip_trailing_qualifiers(text.strip())
    result = _FEAT_RE.sub("", result)
    result = _DASH_SUFFIX_RE.sub("", result)
    result = _strip_trailing_qualifiers(result).strip()
    return result or text.strip()


def normalize(text: str) -> str:
    """Normalize a title or artist string for matching.

    Pipeline (order matters):
    1. lowercase
    2. Unicode NFD + strip diacritics (é -> e)
    3. strip featured-artist segments (feat. / ft.)
    4. strip trailing qualifiers: dash-suffixes and ()/[] groups (stacked)
    5. strip punctuation
    6. collapse whitespace
    7. strip a single leading article ("the" / "a" / "an")
    """
    if not text:
        return ""

    result = text.lower()
    result = _strip_diacritics(result)
    # Strip featured-artist + trailing qualifiers before punctuation removal so
    # the dash / parenthesis anchors still exist.
    result = _FEAT_RE.sub("", result)
    result = _DASH_SUFFIX_RE.sub("", result)
    result = _strip_trailing_qualifiers(result)
    result = _PUNCT_RE.sub("", result)
    result = _WHITESPACE_RE.sub(" ", result).strip()
    result = _LEADING_ARTICLE_RE.sub("", result)
    return result


def levenshtein(a: str, b: str) -> int:
    """Return the Levenshtein edit distance between ``a`` and ``b``.

    Pure two-row dynamic-programming implementation; no dependencies.
    """
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)

    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        current = [i]
        for j, cb in enumerate(b, start=1):
            insert_cost = current[j - 1] + 1
            delete_cost = previous[j] + 1
            substitute_cost = previous[j - 1] + (0 if ca == cb else 1)
            current.append(min(insert_cost, delete_cost, substitute_cost))
        previous = current
    return previous[-1]


def fuzzy_budget(truth_len: int) -> int:
    """Allowed fuzzy edit distance for a normalized truth of this length.

    Returns 0 below ``FUZZY_MIN_LEN`` (too short to fuzz at all). Otherwise the
    base ``FUZZY_MAX_EDITS`` plus one per ``FUZZY_EXTRA_EDIT_LENGTHS`` threshold
    reached — so a long title tolerates an extra typo — but never more than one
    edit per ``FUZZY_BUDGET_LEN_DIVISOR`` characters, which keeps short titles
    strict (a 5-char title gets 1 edit, not the full base of 3).
    """
    if truth_len < FUZZY_MIN_LEN:
        return 0
    scaled = FUZZY_MAX_EDITS + sum(
        1 for t in FUZZY_EXTRA_EDIT_LENGTHS if truth_len >= t
    )
    return min(scaled, truth_len // FUZZY_BUDGET_LEN_DIVISOR)


def _shares_significant_token(a: str, b: str) -> bool:
    """True if normalized strings ``a`` and ``b`` share a word >= the min length."""
    a_tokens = {t for t in a.split() if len(t) >= _MIN_SHARED_TOKEN_LEN}
    b_tokens = {t for t in b.split() if len(t) >= _MIN_SHARED_TOKEN_LEN}
    return bool(a_tokens & b_tokens)


def classify_field(guess: str, truth: str) -> str:
    """Classify a single field guess against the truth.

    Returns one of ``STATUS_SKIPPED``, ``STATUS_EXACT``, ``STATUS_FUZZY``,
    ``STATUS_NEAR_MISS``, ``STATUS_WRONG``.

    The fuzzy auto-accept budget scales with the truth's length (see
    ``fuzzy_budget``). The near-miss band is what goes to the community vote: a
    guess past fuzzy is only a near-miss if it is still plausibly close — within
    ``NEAR_MISS_MAX_RATIO`` edits of the truth, or sharing a significant word
    with it. A guess that is neither (e.g. "Beatles" for "Queen") is just
    ``STATUS_WRONG``: no vote, no points.
    """
    if not guess or not guess.strip():
        return STATUS_SKIPPED

    # Defensive length cap (#1362): the WS ingest handler already truncates, but
    # bound here too so any direct caller cannot drive the O(n*m) Levenshtein DP
    # with an unbounded string and freeze the HA event loop.
    guess = guess[:MAX_GUESS_LEN]

    guess_norm = normalize(guess)
    truth_norm = normalize(truth)

    if guess_norm == truth_norm:
        return STATUS_EXACT

    dist = levenshtein(guess_norm, truth_norm)
    if dist <= fuzzy_budget(len(truth_norm)):
        return STATUS_FUZZY

    longest = max(len(guess_norm), len(truth_norm), 1)
    if dist / longest <= NEAR_MISS_MAX_RATIO or _shares_significant_token(
        guess_norm, truth_norm
    ):
        return STATUS_NEAR_MISS

    return STATUS_WRONG
