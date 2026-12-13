"""The six shipped role definitions."""
import re

import pytest

from maxwells_demon.model.agent import ROLES
from maxwells_demon.resources import load_agents

AGENTS = load_agents()


def test_six_roles_shipped():
    assert set(AGENTS) == set(ROLES)


def test_tiers():
    tiers = {n: a.tier for n, a in AGENTS.items()}
    assert tiers == {"setup": "strong", "researcher": "strong", "reviewer": "strong",
                     "writer": "standard", "librarian": "standard", "clerk": "fast"}


def test_reviewer_edits_only_reviews():
    assert AGENTS["reviewer"].may_edit == ["studies/*/reviews/**", "papers/*/reviews/**"]


def test_reviewer_may_edit_paper_reviews():
    assert "papers/*/reviews/**" in AGENTS["reviewer"].may_edit


def test_writer_has_shell_and_paper_paths():
    w = AGENTS["writer"]
    assert "shell" in w.capabilities
    for p in ("papers/*/paper.yaml", "papers/*/manuscript/**", "papers/*/figures/**",
              "**/summary*.md"):
        assert p in w.may_edit, p


def test_writer_does_not_export():
    hits = [s for s in re.split(r"(?<=[.;!?])\s+|\n", AGENTS["writer"].body)
            if "demon export" in s]
    assert hits
    assert all("not" in s.lower() or "never" in s.lower() for s in hits), hits


@pytest.mark.parametrize("role,needles", [
    ("researcher", ["demon run", "library/REGISTRY.md", "literature/summaries/INDEX.md"]),
    ("librarian", ["demon refs show", "demon refs", "find-papers", "summarize-paper",
                   "literature-review", "cite-check", "literature/WANTED.md",
                   "literature/summaries/INDEX.md", "checks.citation"]),
    ("reviewer", ["demon new review", "FATAL", "--level L2"]),
    ("writer", ["[C-nnnn]", "demon figure", "paper.yaml"]),
    ("clerk", ["demon save"]),
    ("setup", ["setup-project", "demon setup done"]),
])
def test_required_mentions(role, needles):
    for n in needles:
        assert n in AGENTS[role].body, f"{role}: {n}"


def test_setup_role_is_for_reconfiguration_not_first_interview():
    d = AGENTS["setup"].description.lower()
    assert "reconfigur" in d and "adopt" in d
    assert "setup: pending" not in d


def test_no_role_mentions_running_approve_itself():
    for name, a in AGENTS.items():
        text = " ".join([a.description, a.inputs, a.output, a.body])
        for sentence in re.split(r"(?<=[.;!?])\s+|\n", text):
            if "demon approve" in sentence:
                low = sentence.lower()
                assert "never" in low or "user" in low, f"{name}: {sentence}"


def test_roles_that_run_demon_have_shell():
    for name, a in AGENTS.items():
        if "demon " in a.body:
            assert "shell" in a.capabilities, name


def test_librarian_never_downloads():
    body = AGENTS["librarian"].body
    for sentence in re.split(r"(?<=[.;!?])\s+|\n", body):
        if "download" in sentence.lower():
            assert "never" in sentence.lower(), sentence


def test_claim_skill_mentions_source_ref():
    from maxwells_demon.resources import load_skills
    body = load_skills()["claim"].body
    assert "ref: <key>" in body and "cite-check" in body


def test_reviewer_ties_citation_check_to_literature_claims():
    body = AGENTS["reviewer"].body
    assert "`checks.citation` is `verified` for every literature claim" in body
    assert "for every cited claim" not in body
