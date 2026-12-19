"""Reveal facts for a song: best chart position, best certification, awards (#3982).

The bundled playlists carry ``chart_info``, ``certifications`` and ``awards``
in the spelling of whoever wrote the entry. The phone's reveal shows at most
three short facts above the fun fact, so the server picks and normalises here
and sends a small language-neutral structure; the client words it in the game
language. Nothing in the output is finished text.

``song_facts`` returns ``None`` when there is nothing to show. Anything that
cannot be understood is skipped, never shown half-parsed. The playlist files
themselves are not touched (``game/playlist.py`` reads them for the difficulty
estimate).

Output shape (each key only when there is data)::

    {
        "chart": {"pos": 1, "countries": ["US"]},
        "cert": {"level": "platinum", "count": 4, "country": "US"},
        "awards": 4,
    }

``chart.countries`` lists every country that reached the best position
(``ESC`` stands for the Eurovision Song Contest and appears alone). ``cert.level``
is one of ``diamond``, ``multiplatinum``, ``platinum``, ``gold``, ``silver``;
``count`` appears for two or more and ``country`` only when known.
"""

from __future__ import annotations

import re
from typing import Any

# chart_info key -> country code. Keys of the form ``*_peak`` that are not
# listed here are skipped on purpose (none exist in the bundled playlists).
_CHART_KEYS: dict[str, str] = {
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
_EUROVISION_KEY = "eurovision_position"
_EUROVISION = "ESC"
_COUNTRY_ORDER = ("US", "UK", "DE", "AT", "CH", "FR", "IT", "ES", "CA")

# Certification country text (casefolded) -> code. ``None`` = understood but
# not worth showing ("Worldwide").
_CERT_COUNTRIES: dict[str, str | None] = {
    "us": "US",
    "usa": "US",
    "united states": "US",
    "uk": "UK",
    "united kingdom": "UK",
    "de": "DE",
    "germany": "DE",
    "at": "AT",
    "austria": "AT",
    "ch": "CH",
    "switzerland": "CH",
    "fr": "FR",
    "france": "FR",
    "it": "IT",
    "italy": "IT",
    "au": "AU",
    "australia": "AU",
    "ca": "CA",
    "canada": "CA",
    "se": "SE",
    "sweden": "SE",
    "dk": "DK",
    "denmark": "DK",
    "ie": "IE",
    "ireland": "IE",
    "il": "IL",
    "israel": "IL",
    "ua": "UA",
    "ukraine": "UA",
    "fi": "FI",
    "finland": "FI",
    "nl": "NL",
    "netherlands": "NL",
    "es": "ES",
    "spain": "ES",
    "mx": "MX",
    "mexico": "MX",
    "ar": "AR",
    "argentina": "AR",
    "worldwide": None,
}

_CERT_PATTERN = re.compile(
    r"^\s*(?P<riaa>RIAA\s+)?"
    r"(?:(?P<count>\d{1,2})\s*[x\u00d7]\s*)?"
    r"(?P<level>Multi-?Platinum|Multi-?Platin|Diamond|Diamant|Platinum|Platin|Gold|Silver)"
    r"(?:\s*\(\s*(?P<country>[^()]+?)\s*\))?\s*$",
    re.IGNORECASE,
)

_LEVEL_WORDS = {
    "diamond": "diamond",
    "diamant": "diamond",
    "platinum": "platinum",
    "platin": "platinum",
    "gold": "gold",
    "silver": "silver",
}

# Ranking: diamond > multi-platinum (more is better) > platinum > gold > silver.
_RANK = {"diamond": 5, "multiplatinum": 4, "platinum": 3, "gold": 2, "silver": 1}

# Entries in ``awards`` that are not a prize the song won.
_NOT_A_WIN = re.compile(
    r"nomin"  # nominations, "(nominated)"
    r"|goldene schallplatte"  # a sales certification, not an award
    r"|greatest song"  # a magazine ranking
    r"|songs of the century"  # a list
    r"|\bpoll\b",  # a vote
    re.IGNORECASE,
)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def best_chart(chart_info: Any) -> dict[str, Any] | None:
    """Lowest real peak over all countries, with every country sharing it."""
    if not isinstance(chart_info, dict):
        return None
    peaks: dict[str, int] = {}
    for key, code in _CHART_KEYS.items():
        value = chart_info.get(key)
        if _is_int(value) and value >= 1:
            peaks[code] = min(value, peaks.get(code, value))
    countries_best = min(peaks.values()) if peaks else None
    esc = chart_info.get(_EUROVISION_KEY)
    esc_pos = esc if _is_int(esc) and esc >= 1 else None

    if countries_best is None and esc_pos is None:
        return None
    if countries_best is not None and (esc_pos is None or countries_best <= esc_pos):
        pos = countries_best
        countries = [c for c in _COUNTRY_ORDER if peaks.get(c) == pos]
    else:
        pos = esc_pos
        countries = [_EUROVISION]
    return {"pos": pos, "countries": countries}


def _parse_cert(raw: Any) -> tuple[tuple[int, int], dict[str, Any]] | None:
    if not isinstance(raw, str):
        return None
    m = _CERT_PATTERN.match(raw)
    if not m:
        return None
    word = m.group("level").lower().replace("-", "")
    count = int(m.group("count")) if m.group("count") else None
    country_text = m.group("country")
    country: str | None
    if country_text is not None:
        key = re.sub(r"\s+", " ", country_text).strip().casefold()
        if key not in _CERT_COUNTRIES:
            return None  # "UK, 2003 duet version", "US Latin": not this song as a whole
        country = _CERT_COUNTRIES[key]
    else:
        country = "US" if m.group("riaa") else None
    if m.group("riaa") and country not in (None, "US"):
        return None

    if count is not None and count < 1:
        return None
    if word.startswith("multiplatin"):
        level = "platinum" if count and count >= 2 else "multiplatinum"
    else:
        level = _LEVEL_WORDS[word]
    if level in ("diamond", "multiplatinum") or count == 1:
        count = None

    if level == "platinum" and count and count >= 2:
        rank = (_RANK["multiplatinum"], count)
    elif level == "multiplatinum":
        rank = (_RANK["multiplatinum"], 2)
    else:
        rank = (_RANK[level], count or 1)

    out: dict[str, Any] = {"level": level}
    if count and count >= 2:
        out["count"] = count
    if country:
        out["country"] = country
    return rank, out


def best_certification(certifications: Any) -> dict[str, Any] | None:
    """The single highest certification, normalised; ``None`` if none is usable."""
    if isinstance(certifications, str):
        certifications = [certifications]
    if not isinstance(certifications, list):
        return None
    best: tuple[tuple[int, int], dict[str, Any]] | None = None
    for raw in certifications:
        parsed = _parse_cert(raw)
        if parsed and (best is None or parsed[0] > best[0]):
            best = parsed
    return best[1] if best else None


def count_awards(awards: Any) -> int:
    """Distinct prizes won; nominations, rankings and certifications left out."""
    if isinstance(awards, str):
        awards = [awards]
    if not isinstance(awards, list):
        return 0
    seen: set[str] = set()
    for raw in awards:
        if not isinstance(raw, str):
            continue
        text = re.sub(r"\s+", " ", raw).strip()
        if not text or _NOT_A_WIN.search(text):
            continue
        seen.add(text.casefold())
    return len(seen)


def song_facts(song: Any) -> dict[str, Any] | None:
    """Structured facts for the reveal, or ``None`` when the song has none."""
    if not isinstance(song, dict):
        return None
    facts: dict[str, Any] = {}
    chart = best_chart(song.get("chart_info"))
    if chart:
        facts["chart"] = chart
    cert = best_certification(song.get("certifications"))
    if cert:
        facts["cert"] = cert
    awards = count_awards(song.get("awards"))
    if awards:
        facts["awards"] = awards
    return facts or None
