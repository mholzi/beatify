"""Fail when a bundled playlist changed without a version bump.

Installed copies are only overwritten when the bundled ``version`` is higher
(``_copy_bundled_playlists_sync`` in ``game/playlist.py``), so a data change
without a bump never reaches existing installs (#4024).

Compares ``HEAD`` against its merge base with the given ref. New files are fine.

Usage: python scripts/check_playlist_versions.py origin/main
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

PLAYLIST_DIR = "custom_components/beatify/playlists"


def is_newer(new: object, old: object) -> bool:
    """Same ordering as ``_compare_versions``: dotted integers, else not newer."""
    try:
        return tuple(int(x) for x in str(new).split(".")) > tuple(
            int(x) for x in str(old).split(".")
        )
    except ValueError:
        return False


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        encoding="utf-8",
    ).stdout


def _version(repo: Path, rev: str, path: str) -> object:
    return json.loads(_git(repo, "show", f"{rev}:{path}")).get("version", "0.0")


def find_unbumped(repo: Path, base_ref: str) -> list[tuple[str, object, object]]:
    """Return ``(path, old_version, new_version)`` for every offending playlist."""
    base = _git(repo, "merge-base", base_ref, "HEAD").strip()
    changed = _git(
        repo,
        "diff",
        "--name-only",
        "-z",
        "--no-renames",
        "--diff-filter=M",
        base,
        "HEAD",
        "--",
        PLAYLIST_DIR,
    )
    offenders = []
    for path in filter(None, changed.split("\0")):
        if not path.endswith(".json"):
            continue
        old, new = _version(repo, base, path), _version(repo, "HEAD", path)
        if not is_newer(new, old):
            offenders.append((path, old, new))
    return offenders


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: check_playlist_versions.py <base-ref>", file=sys.stderr)
        return 2
    offenders = find_unbumped(Path(__file__).resolve().parent.parent, argv[0])
    for path, old, new in offenders:
        print(f"::error file={path}::changed without a version bump ({old} -> {new})")
    if offenders:
        print(
            f"{len(offenders)} playlist(s) need a higher 'version', otherwise "
            "existing installs never receive the change."
        )
        return 1
    print("All changed playlists have a higher version.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
