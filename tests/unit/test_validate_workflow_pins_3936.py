"""#3936: hacs/action and hassfest are pinned to a commit, not a moving branch.

``@main`` / ``@master`` let any upstream change land in a required check
without review. Third-party actions in validate.yml must name a 40-character
commit SHA; Dependabot's github-actions entry bumps it from the trailing
``# <tag or branch>`` comment.
"""

from __future__ import annotations

import re
from pathlib import Path

WORKFLOW = Path(__file__).parents[2] / ".github" / "workflows" / "validate.yml"
USES = re.compile(r"^\s*(?:-\s*)?uses:\s*(?P<repo>[^@\s]+)@(?P<ref>\S+)(?P<rest>.*)$")


def _third_party_uses() -> list[tuple[str, str, str]]:
    found = []
    for line in WORKFLOW.read_text(encoding="utf-8").splitlines():
        m = USES.match(line)
        if m and not m["repo"].startswith("actions/"):
            found.append((m["repo"], m["ref"], m["rest"]))
    return found


def test_both_validators_are_present():
    repos = {r for r, _, _ in _third_party_uses()}
    assert "hacs/action" in repos
    assert "home-assistant/actions/hassfest" in repos


def test_third_party_actions_are_pinned_to_a_sha():
    for repo, ref, _ in _third_party_uses():
        assert re.fullmatch(r"[0-9a-f]{40}", ref), f"{repo}@{ref} is not a commit SHA"


def test_the_pin_names_its_tag_or_branch():
    for repo, _, rest in _third_party_uses():
        assert re.search(r"#\s*\S+", rest), f"{repo}: no '# tag-or-branch' comment"
