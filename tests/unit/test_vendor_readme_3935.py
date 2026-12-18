"""#3935: every vendored JS file is recorded in vendor/README.md.

Dependabot only watches package.json, so the libraries copied into
``www/js/vendor/`` are invisible to it. The README is the only record of their
name, version, source and license, so a file that is not listed there is a
library nobody is tracking.
"""

from __future__ import annotations

from pathlib import Path

VENDOR = (
    Path(__file__).parents[2]
    / "custom_components"
    / "beatify"
    / "www"
    / "js"
    / "vendor"
)
README = VENDOR / "README.md"


def _vendored_files() -> list[Path]:
    return sorted(p for p in VENDOR.iterdir() if p.is_file() and p.name != "README.md")


def test_vendor_readme_exists():
    assert README.is_file(), "vendor/README.md is missing"


def test_every_vendor_file_is_listed():
    text = README.read_text(encoding="utf-8")
    missing = [p.name for p in _vendored_files() if f"`{p.name}`" not in text]
    assert not missing, f"not listed in vendor/README.md: {missing}"


def test_every_library_row_names_a_source_and_license():
    rows = [
        line
        for line in README.read_text(encoding="utf-8").splitlines()
        if line.startswith("| `") and ".js` |" in line
    ]
    assert len(rows) >= 3
    for row in rows:
        assert "https://github.com/" in row, f"no source URL: {row}"
        assert "MIT" in row or "ISC" in row, f"no license: {row}"


def test_qrcode_ships_its_mit_notice():
    notice = (VENDOR / "qrcode.LICENSE").read_text(encoding="utf-8")
    assert "MIT License" in notice
    assert "davidshimjs" in notice
    assert "Permission is hereby granted" in notice
