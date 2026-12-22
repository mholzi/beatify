"""German fun facts keep their umlauts (#4037).

Several data batches wrote German text in plain ASCII ("fur", "gehoert",
"Kunstler"), which is large print on the TV. The list below holds only
spellings that are never right in German text, so names and English titles
do not trip it.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

PLAYLISTS = (
    Path(__file__).resolve().parents[2] / "custom_components" / "beatify" / "playlists"
)

STRIPPED = re.compile(
    r"\b(?:fur|fuer|uber|ueber|gehort|gehoert|wahrend|waehrend|spater|spaeter"
    r"|zuruck|zurueck|zunachst|beruhmt\w*|beruehmt\w*|fugte|fuehrte|fuhrte"
    r"|grosste\w*|groesste\w*|schliesslich|veroeffentlicht\w*|Kunstler\w*"
    r"|Kuenstler\w*|Sanger|Sangerin|Saenger\w*|Lander|Landern|gegenuber"
    r"|ursprunglich\w*|urspruenglich\w*|uberraschend\w*|fruher|frueher"
    r"|franzosisch\w*|europaisch\w*|Grossbritannien)\b"
)


def test_german_fun_facts_have_no_stripped_umlauts():
    hits = []
    for path in sorted(PLAYLISTS.rglob("*.json")):
        songs = json.loads(path.read_text(encoding="utf-8")).get("songs", [])
        for index, song in enumerate(songs):
            found = STRIPPED.findall(song.get("fun_fact_de") or "")
            if found:
                hits.append(f"{path.name}[{index}]: {', '.join(found)}")
    assert not hits, f"{len(hits)} fun facts without umlauts: {hits[:10]}"
