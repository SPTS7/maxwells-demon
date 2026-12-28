"""Lint over whatever agents and skills ship with the package."""
import math

import pytest

from maxwells_demon.checks.numbers import TAG
from maxwells_demon.model.agent import RETURN_CONTRACT
from maxwells_demon.resources import load_agents, load_skills

AGENTS = load_agents()
SKILLS = load_skills()


def _tokens(text: str) -> int:
    return math.ceil(len(text) / 4)


def _texts():
    for name, a in AGENTS.items():
        yield f"agent {name}", a.description + "\n" + a.inputs + "\n" + a.output + "\n" + a.body
    for name, s in SKILLS.items():
        for path, text in s.files.items():
            yield f"skill {name}/{path}", text


@pytest.mark.parametrize("name", sorted(AGENTS))
def test_agent_size(name):
    a = AGENTS[name]
    text = "\n".join([a.description, a.inputs, a.output, *a.may_edit, a.body])
    # Per tier: a role is read only by its own subagent, in a fresh context.
    assert _tokens(text) <= {"strong": 750, "standard": 500, "fast": 250}[a.tier], name


@pytest.mark.parametrize("name", sorted(SKILLS))
def test_skill_size(name):
    assert _tokens(SKILLS[name].files["SKILL.md"]) <= 1000, name


def test_descriptions_one_line():
    for name, d in [*((n, a.description) for n, a in AGENTS.items()),
                    *((n, s.description) for n, s in SKILLS.items())]:
        assert "\n" not in d.strip(), name


def test_no_claim_tags_in_shipped_text():
    for where, text in _texts():
        assert not TAG.search(text), f"{where}: write examples as <number> [C-nnnn]"


def test_no_mcp_tool_names_in_shipped_text():
    for where, text in _texts():
        assert "mcp__" not in text, where


def test_no_return_contract_in_shipped_text():
    for where, text in _texts():
        assert RETURN_CONTRACT not in text, where


def test_standing_prompts_stay_small():
    """Every session pays for the managed block and the descriptions; a skill is paid for
    when loaded. The caps are what keeps this package from growing back."""
    from maxwells_demon.resources import data_dir
    block = (data_dir() / "agents_block.md").read_text(encoding="utf-8")
    standing = block + "".join(s.description for s in SKILLS.values()) + "".join(
        a.description for a in AGENTS.values())
    assert _tokens(standing) <= 600
    assert sum(_tokens(s.files["SKILL.md"]) for s in SKILLS.values()) <= 2600


def test_skills_name_only_scripts_that_ship():
    import re
    for name, s in SKILLS.items():
        named = set(re.findall(r"`(?:scripts/)?([a-z_]+\.(?:py|mplstyle))`", s.body))
        shipped = {p.split("/")[-1] for p in s.files if p.startswith("scripts/")}
        assert named == shipped, name


def test_the_borrowed_summary_template_keeps_its_licence():
    text = SKILLS["paper"].files["LICENSE-academic-article-summarizer.txt"]
    assert "Permission is hereby granted" in text and "furansa" in text


def test_the_prompts_cover_both_review_policies_and_the_kept_rules():
    demon = SKILLS["demon"].files["SKILL.md"]
    for needed in ("policy: each", "demon study analysed", "demon study reviewed",
                   "Demon-Role: researcher", "known answer", "tests/", "demon lock"):
        assert needed in demon, needed
    assert "Demon-Role: reviewer" in AGENTS["reviewer"].body
    assert "status: literature" in AGENTS["source-checker"].body
    assert "source-checker" in SKILLS["paper"].files["SKILL.md"].split("**Sources.**")[1].split(
        "**Send.**")[0]
