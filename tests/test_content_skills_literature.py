"""find-papers, literature-review and cite-check: shipped, with their fallbacks and commands."""
import math

import pytest

from maxwells_demon.literature.citations import cited_keys
from maxwells_demon.resources import data_dir, load_agents, load_skills

SKILLS = load_skills()
NAMES = ["find-papers", "literature-review", "cite-check"]

MENTIONS = {
    "find-papers": ["demon refs add", "demon refs want", "literature/WANTED.md",
                    "Family, Given"],
    "literature-review": ["literature/summaries/INDEX.md", "literature/reviews/", "[@<key>]"],
    "cite-check": ["checks.citation", "verified", "inferred", "blocked", "unverified",
                   "literature/checks/"],
}


def test_three_skills_shipped():
    assert set(NAMES) <= set(SKILLS)


@pytest.mark.parametrize("name", NAMES)
def test_required_mentions(name):
    for m in MENTIONS[name]:
        assert m in SKILLS[name].body, f"{name}: {m}"


@pytest.mark.parametrize("name", NAMES)
def test_self_cap_and_shape(name):
    s = SKILLS[name]
    assert math.ceil(len(s.files["SKILL.md"]) / 4) <= 400
    assert s.description.startswith("Use when")
    assert s.body.strip().splitlines()[-1].startswith("Stop if")


def test_needs_declare_fallbacks():
    assert SKILLS["find-papers"].needs["literature-search"]
    assert SKILLS["cite-check"].needs["paper-fulltext"]
    assert not SKILLS["literature-review"].needs


def test_no_literal_citation_in_content():
    texts = [data_dir().joinpath("agents_block.md").read_text(encoding="utf-8")]
    texts += [t for s in load_skills().values() for t in s.files.values()]
    texts += [a.body for a in load_agents().values()]
    for t in texts:
        assert cited_keys(t) == [], t[:60]


def test_find_papers_never_downloads():
    stop = SKILLS["find-papers"].body.strip().splitlines()[-1]
    assert stop.startswith("Stop if") and "download" in stop
