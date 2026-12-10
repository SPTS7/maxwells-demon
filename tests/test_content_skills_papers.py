"""Paper skills: shipped, naming the commands they rely on, within their caps."""
import math
import re
from pathlib import Path

import pytest

from maxwells_demon.resources import load_agents, load_skills

AGENTS = load_agents()
SKILLS = load_skills()
NAMES = ["new-paper", "paper-writing", "export-paper"]

MENTIONS = {
    "new-paper": ["demon new paper", "claims/INDEX.md", "on-hold"],
    "paper-writing": ["[C-nnnn]", "untagged_ok", "literature/references.bib",
                      "demon check --fast", "Demon-Role: writer", "figure-style",
                      "{#eq:name}", "!include", "macros.tex"],
    "export-paper": ["demon figure", "demon export", "cite-check", "L2", "submitted", "latex/", "latexmk -pdf main.tex", "CLAIMS.md"],
}
CAPS = {"new-paper": 300, "paper-writing": 450, "export-paper": 350}


def _sentences(text: str):
    return re.split(r"(?<=[.;!?])\s+|\n", text)


def test_skills_shipped():
    assert set(NAMES) <= set(SKILLS)


@pytest.mark.parametrize("name", NAMES)
def test_required_mentions(name):
    for m in MENTIONS[name]:
        assert m in SKILLS[name].body, f"{name}: {m}"


def test_export_paper_has_no_pandoc():
    assert "pandoc" not in SKILLS["export-paper"].body


def test_readme_papers_section_describes_latex_draft():
    readme = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8")
    papers = readme.split("## Papers", 1)[1].split("\n## ", 1)[0]
    for needle in ("latex/", "latexmk -pdf main.tex", "rule `latex`"):
        assert needle in papers, needle
    assert "pandoc" not in readme


@pytest.mark.parametrize("name", NAMES)
def test_shape(name):
    s = SKILLS[name]
    assert s.description.startswith("Use when")
    lines = s.body.strip().splitlines()
    assert lines[0].startswith("1. ")
    assert lines[-1].startswith("Stop if")


def test_export_paper_never_pushes():
    hits = [s for s in _sentences(SKILLS["export-paper"].body) if "pushed" in s]
    assert hits
    assert all("nothing" in s or "not" in s for s in hits), hits


def test_review_skill_takes_a_paper_at_l2():
    body = SKILLS["review"].body
    assert "paper slug" in body and "--level L2" in body and "paper-checklist.md" in body
    text = SKILLS["review"].files["paper-checklist.md"].lower()
    for needle in ("unit", "figure", "declared runs", "exploratory", "--level l2"):
        assert needle in text, needle
    assert "review/paper-checklist.md" in AGENTS["reviewer"].body


def test_markdown_only():
    """demon is Markdown-only: no `--tex` flag in the paper skills."""
    for name in NAMES:
        assert "--tex" not in SKILLS[name].body, name


@pytest.mark.parametrize("name", NAMES)
def test_caps(name):
    assert math.ceil(len(SKILLS[name].files["SKILL.md"]) / 4) <= CAPS[name], name


def test_writer_returns_missing_sources_as_blockers():
    body = SKILLS["paper-writing"].body
    assert "demon refs add" not in body
    assert "`Blockers:`" in body and "find-papers" in body
    assert "PI only" in body and "paper-claims" in body
    assert "`paper-writing` steps 2–8" in AGENTS["writer"].body


def test_figure_style_copies_style_file_into_paper():
    body = SKILLS["figure-style"].body
    assert 'Path(__file__).with_name("paper.mplstyle")' in body and "png" in body
    assert not body.lstrip().startswith("#")
