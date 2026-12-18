#!/usr/bin/env python3
"""Does the documentation still describe the version that ships? (#2808)

Release step 7 says "pull the README and the docs along" and names two numbers.
On 2026-09-10 both were right, the step was ticked off, and two other things
had been stale for a month: the README's "What's New" stopped at v4.2.0, four
minor versions back, and a provider-coverage report still counted a 5,980-song
catalogue that had grown to 8,432.

A prose instruction that ends in "and anything else under docs/" is not a
check. This is: it reads the catalogue and the manifest, and says which file
disagrees with them.

Usage:
    python3 scripts/check_docs_current.py           # report, exit 1 on drift
    python3 scripts/check_docs_current.py --json    # machine-readable
    python3 scripts/check_docs_current.py --fix     # write the catalogue numbers
                                                    # into the README, then report

The check is deliberately narrow. It only compares claims that can be derived
from the repository — song counts, playlist counts, the newest version named.
It cannot tell whether a paragraph is still *true*, and it does not pretend to.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAYLISTS = ROOT / "custom_components" / "beatify" / "playlists"
MANIFEST = ROOT / "custom_components" / "beatify" / "manifest.json"
README = ROOT / "README.md"
CONST = ROOT / "custom_components" / "beatify" / "const.py"
SCORING = ROOT / "custom_components" / "beatify" / "game" / "scoring.py"


def _literal(path: Path, name: str):
    """The value of a module-level ``NAME = <literal>`` (plain or annotated).

    Read with ``ast`` so the script never imports Home Assistant.
    """
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets = [node.target]
        else:
            continue
        if any(isinstance(t, ast.Name) and t.id == name for t in targets):
            return ast.literal_eval(node.value)
    raise LookupError(f"{name} not found in {path}")


def speed_multiplier_max() -> float:
    return float(_literal(SCORING, "SPEED_MULTIPLIER_MAX"))


def streak_milestones() -> dict[int, int]:
    return dict(_literal(CONST, "STREAK_MILESTONES"))


def max_players() -> int:
    return int(_literal(CONST, "MAX_PLAYERS"))


def catalogue() -> tuple[int, int]:
    """(playlist files, song entries) — the same arithmetic the README claims."""
    files = sorted(PLAYLISTS.glob("**/*.json"))
    songs = 0
    count = 0
    for f in files:
        if f.name.startswith("_"):
            continue
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        entries = data.get("songs")
        if not isinstance(entries, list):
            continue
        count += 1
        songs += len(entries)
    return count, songs


def shipped_version() -> str:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))["version"]


def _num(text: str) -> int:
    return int(text.replace(",", "").replace(".", ""))


def check() -> list[dict]:
    """Every disagreement between the docs and the repository."""
    playlists, songs = catalogue()
    version = shipped_version()
    stable = version.split("-")[0]
    findings: list[dict] = []

    readme = README.read_text(encoding="utf-8")

    # 1. "Beatify comes with N songs across M curated playlists"
    m = re.search(
        r"comes with \*{0,2}([\d,\.]+)\*{0,2} songs across \*{0,2}(\d+)\*{0,2}"
        r" curated playlists",
        readme,
    )
    if not m:
        findings.append(
            {
                "file": "README.md",
                "what": "the catalogue sentence is gone",
                "detail": (
                    "no 'comes with N songs across M curated playlists' line — "
                    "either it was reworded or it was dropped; this check cannot "
                    "follow it"
                ),
            }
        )
    elif (_num(m.group(1)), int(m.group(2))) != (songs, playlists):
        findings.append(
            {
                "file": "README.md",
                "what": "catalogue numbers are stale",
                "detail": (
                    f"says {m.group(1)} songs / {m.group(2)} playlists, "
                    f"repository has {songs:,} / {playlists}"
                ),
            }
        )

    # 2. The comparison table repeats them.
    for claim in re.finditer(r"(\d+) playlists ship with it, ([\d,\.]+) songs", readme):
        if (int(claim.group(1)), _num(claim.group(2))) != (playlists, songs):
            findings.append(
                {
                    "file": "README.md",
                    "what": "comparison table is stale",
                    "detail": (
                        f"says {claim.group(1)} playlists / {claim.group(2)} songs, "
                        f"repository has {playlists} / {songs:,}"
                    ),
                }
            )

    # 3. "What's New" has to lead with the version that ships.
    #
    # Only while a stable is in the manifest. During an rc cycle the README
    # would otherwise have to announce a version nobody can install yet, and
    # every rc-cut PR would carry a README edit for no reader's benefit. The
    # contract is: the README is current **when a stable ships**.
    prerelease = "-" in version
    section = re.search(r"##\s*What's New\s*(.+?)(?=\n##\s|\Z)", readme, re.S)
    if section and not prerelease:
        heads = re.findall(r"###\s*v(\d+\.\d+\.\d+)", section.group(1))
        if not heads:
            findings.append(
                {
                    "file": "README.md",
                    "what": "What's New lists no version at all",
                    "detail": "expected the newest release at the top",
                }
            )
        elif heads[0] != stable:
            findings.append(
                {
                    "file": "README.md",
                    "what": "What's New is behind",
                    "detail": (
                        f"newest entry is v{heads[0]}, the shipped version is v{stable}"
                    ),
                }
            )

    findings.extend(_check_gameplay_claims(readme))
    return findings


def _check_gameplay_claims(readme: str) -> list[dict]:
    """Speed bonus, streak milestones and player limit against the constants (#3934).

    A journalist copied these from the README into print, and three of them had
    drifted from the code. They are numbers the code defines, so they are read
    from the code.
    """
    findings: list[dict] = []

    def stale(what: str, detail: str) -> None:
        findings.append({"file": "README.md", "what": what, "detail": detail})

    # Speed bonus: "Submit early: **up to 5x multiplier**"
    top = speed_multiplier_max()
    m = re.search(r"Submit early:\s*\*{0,2}(?:up to )?([\d.]+)x multiplier", readme)
    if not m:
        stale("speed bonus line is gone", "no 'Submit early: Nx multiplier' line")
    elif float(m.group(1)) != top:
        stale(
            "speed bonus is stale",
            f"says {m.group(1)}x, SPEED_MULTIPLIER_MAX is {top:g}",
        )

    # Streak milestones: "- **3 in a row:** +5 bonus points"
    claimed = {
        int(n): int(pts)
        for n, pts in re.findall(
            r"\*\*(\d+) in a row:\*\*\s*\+(\d+) bonus points", readme
        )
    }
    real = streak_milestones()
    if claimed != real:
        stale(
            "streak milestones are stale",
            f"README lists {claimed}, STREAK_MILESTONES is {real}",
        )

    # Player limit: "Up to 20 players", never "20+".
    cap = max_players()
    claims = re.findall(
        r"(?:[Uu]p to|[Tt]ested with) (\d+)(\+?)(?= (?:concurrent |on their own )?"
        r"(?:players|phones)| on their own| concurrent)"
        r"|(\d+)(\+) (?:concurrent |on their own )?(?:players|phones|on their own)",
        readme,
    )
    numbers = [(int(a or c), bool(b or d)) for a, b, c, d in claims]
    if not numbers:
        stale("player limit is gone", "no 'up to N players' claim found")
    for n, plus in numbers:
        if n != cap or plus:
            stale(
                "player limit is stale",
                f"says {n}{'+' if plus else ''} players, MAX_PLAYERS is {cap}",
            )

    return findings


def fix_catalogue_numbers() -> bool:
    """Write the real song and playlist counts into both README claims.

    Only the two numbers derived from the catalogue. "What's New" stays a human
    job, so anything else this check finds is still reported after a fix.
    Returns True when the README changed.
    """
    playlists, songs = catalogue()
    before = README.read_text(encoding="utf-8")
    after = re.sub(
        r"(comes with \*{0,2})[\d,\.]+(\*{0,2} songs across \*{0,2})\d+"
        r"(\*{0,2} curated playlists)",
        rf"\g<1>{songs:,}\g<2>{playlists}\g<3>",
        before,
    )
    after = re.sub(
        r"\d+ playlists ship with it, [\d,\.]+ songs",
        f"{playlists} playlists ship with it, {songs:,} songs",
        after,
    )
    if after == before:
        return False
    README.write_text(after, encoding="utf-8")
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument(
        "--fix", action="store_true", help="write the catalogue numbers into the README"
    )
    args = ap.parse_args()

    if args.fix and fix_catalogue_numbers() and not args.json:
        print("README.md: catalogue numbers updated")

    findings = check()
    if args.json:
        print(json.dumps({"findings": findings}, indent=2, ensure_ascii=False))
        return 1 if findings else 0

    playlists, songs = catalogue()
    print(f"catalogue: {playlists} playlists, {songs:,} songs")
    print(f"shipped:   v{shipped_version()}")
    if not findings:
        print("\nthe documentation matches the repository")
        return 0
    print(f"\n{len(findings)} disagreement(s):\n")
    for f in findings:
        print(f"  {f['file']} — {f['what']}")
        print(f"    {f['detail']}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
