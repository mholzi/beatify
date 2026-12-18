"""#2808: the documentation has to describe the version that ships.

Release step 7 names two numbers and then says "and anything else under
`docs/` that mentions a version". On 2026-09-10 the two numbers were right, the
step was ticked off, and two other things had been stale for a month: the
README's "What's New" ended at v4.2.0 — four minor versions back — and
`docs/provider-coverage.md` still counted a 5,980-song catalogue that had grown
to 8,432, so every percentage in it was wrong.

A step that depends on somebody taking a trailing clause seriously is not a
check. This one runs in CI.

**It is deliberately quiet during an rc cycle.** Otherwise every rc-cut PR
would have to announce a version nobody can install yet. The contract is: the
README is current *when a stable ships*.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from check_docs_current import catalogue, check, shipped_version  # noqa: E402


class TestDocsMatchTheRepository:
    def test_no_disagreements(self):
        findings = check()
        assert not findings, "documentation drift:\n" + "\n".join(
            f"  {f['file']} — {f['what']}: {f['detail']}" for f in findings
        )


class TestTheCheckItself:
    """A check that cannot fail is decoration."""

    def test_it_notices_a_stale_catalogue_number(self, monkeypatch):
        import check_docs_current as mod

        monkeypatch.setattr(mod, "catalogue", lambda: (99, 12345))
        findings = mod.check()
        assert any("catalogue" in f["what"] for f in findings), (
            "the numbers were moved out from under the README and the check "
            "stayed green"
        )

    def test_it_notices_a_behind_whats_new(self, monkeypatch, tmp_path):
        import check_docs_current as mod

        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        current = shipped_version().split("-")[0]
        fake = tmp_path / "README.md"
        fake.write_text(readme.replace(f"### v{current}", "### v0.1.0", 1), "utf-8")
        monkeypatch.setattr(mod, "README", fake)
        monkeypatch.setattr(mod, "shipped_version", lambda: current)

        findings = mod.check()
        assert any("What's New" in f["what"] for f in findings)

    def test_it_holds_its_tongue_during_an_rc(self, monkeypatch, tmp_path):
        """An rc must not force a README edit — that is the whole nuance."""
        import check_docs_current as mod

        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        current = shipped_version().split("-")[0]
        fake = tmp_path / "README.md"
        fake.write_text(readme.replace(f"### v{current}", "### v0.1.0", 1), "utf-8")
        monkeypatch.setattr(mod, "README", fake)
        monkeypatch.setattr(mod, "shipped_version", lambda: "9.9.9-rc1")

        findings = mod.check()
        assert not any("What's New" in f["what"] for f in findings)


class TestGameplayClaimsMatchTheConstants:
    """#3934: speed bonus, streak milestones and player limit in the README."""

    OLD_README = (
        "Submit early: **2x multiplier**\n"
        "- **3 in a row:** +20 bonus points\n"
        "- **25 in a row:** +400 bonus points\n"
        "- Up to 20+ concurrent players\n"
        "| **Players** | x | 20+ on their own phones, no app |\n"
    )

    def _findings(self, monkeypatch, tmp_path, text):
        import check_docs_current as mod

        fake = tmp_path / "README.md"
        fake.write_text(text, "utf-8")
        monkeypatch.setattr(mod, "README", fake)
        return mod._check_gameplay_claims(text)

    def test_constants_are_read_from_the_code(self):
        import check_docs_current as mod

        assert mod.speed_multiplier_max() > 1
        assert mod.streak_milestones()[3] > 0
        assert mod.max_players() > 1

    def test_the_old_readme_fails(self, monkeypatch, tmp_path):
        whats = {
            f["what"] for f in self._findings(monkeypatch, tmp_path, self.OLD_README)
        }
        assert whats == {
            "speed bonus is stale",
            "streak milestones are stale",
            "player limit is stale",
        }

    def test_the_current_readme_passes(self):
        import check_docs_current as mod

        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        assert mod._check_gameplay_claims(readme) == []

    def test_a_missing_claim_is_reported(self, monkeypatch, tmp_path):
        findings = self._findings(monkeypatch, tmp_path, "nothing here")
        assert {f["what"] for f in findings} >= {
            "speed bonus line is gone",
            "player limit is gone",
        }


class TestTheNumbersItReads:
    def test_the_catalogue_is_not_empty(self):
        playlists, songs = catalogue()
        assert playlists > 0 and songs > 0

    def test_the_manifest_version_parses(self):
        v = shipped_version()
        assert v and v[0].isdigit(), v


class TestFix:
    def test_writes_both_claims_and_nothing_else(self, tmp_path, monkeypatch):
        import check_docs_current as mod

        readme = tmp_path / "README.md"
        readme.write_text(
            "Beatify comes with 8,724 songs across 69 curated playlists:\n"
            "| Nothing. 69 playlists ship with it, 8,724 songs |\n"
            "- 39 playlists, 4,340 songs, 5 music platforms\n",
            encoding="utf-8",
        )
        monkeypatch.setattr(mod, "README", readme)
        monkeypatch.setattr(mod, "catalogue", lambda: (70, 8763))

        assert mod.fix_catalogue_numbers() is True
        assert readme.read_text(encoding="utf-8") == (
            "Beatify comes with 8,763 songs across 70 curated playlists:\n"
            "| Nothing. 70 playlists ship with it, 8,763 songs |\n"
            "- 39 playlists, 4,340 songs, 5 music platforms\n"
        )
        assert mod.fix_catalogue_numbers() is False


@pytest.mark.parametrize("path", ["scripts/check_docs_current.py"])
def test_the_checker_is_committed(path):
    """It only helps if it travels with the repository."""
    assert (ROOT / path).exists()
