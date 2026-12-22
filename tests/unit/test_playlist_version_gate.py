"""CI gate: changed playlist data needs a higher version (#4024)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from custom_components.beatify.game.playlist import _compare_versions

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from check_playlist_versions import PLAYLIST_DIR, find_unbumped, is_newer  # noqa: E402


@pytest.mark.parametrize(
    ("new", "old"),
    [
        ("1.1", "1.0"),
        ("1.10", "1.9"),
        ("1.0.1", "1.0"),
        ("1.0", "1.0"),
        ("0.9", "1.0"),
        ("abc", "1.0"),
    ],
)
def test_ordering_matches_the_integration(new: str, old: str) -> None:
    assert is_newer(new, old) == (_compare_versions(new, old) > 0)


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
        check=True,
        capture_output=True,
    )


def _write(repo: Path, name: str, version: str, fact: str = "old") -> None:
    path = repo / PLAYLIST_DIR / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": version, "fact": fact}), encoding="utf-8")


def _commit(repo: Path) -> None:
    _git(repo, "add", "-A")
    _git(repo, "commit", "--no-gpg-sign", "-m", "c")


def test_only_changed_playlists_without_a_bump_are_reported(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-b", "main")
    for name in ("same.json", "lower.json", "bumped.json", "untouched.json"):
        _write(tmp_path, name, "1.1")
    _write(tmp_path, "community/nested.json", "1.0")
    _commit(tmp_path)

    _git(tmp_path, "checkout", "-b", "pr")
    _write(tmp_path, "same.json", "1.1", "new")
    _write(tmp_path, "lower.json", "1.0", "new")
    _write(tmp_path, "bumped.json", "1.2", "new")
    _write(tmp_path, "community/nested.json", "1.0", "new")
    _write(tmp_path, "added.json", "1.0")
    _commit(tmp_path)

    # The base moving on afterwards must not count against the PR.
    _git(tmp_path, "checkout", "main")
    _write(tmp_path, "untouched.json", "1.2", "main")
    _commit(tmp_path)
    _git(tmp_path, "checkout", "pr")

    assert [
        p.removeprefix(f"{PLAYLIST_DIR}/")
        for p, _, _ in find_unbumped(tmp_path, "main")
    ] == [
        "community/nested.json",
        "lower.json",
        "same.json",
    ]


def test_the_schema_gate_workflow_runs_the_check() -> None:
    workflow = (ROOT / ".github/workflows/validate.yml").read_text(encoding="utf-8")
    assert "python scripts/check_playlist_versions.py" in workflow
    assert "fetch-depth: 0" in workflow
