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
    assert _tokens(SKILLS[name].files["SKILL.md"]) <= 800, name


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



def _nested_parens(text: str) -> bool:
    depth = 0
    for c in text:
        if c == "(":
            depth += 1
            if depth > 1:
                return True
        elif c == ")":
            depth = max(depth - 1, 0)
    return False


def test_claim_skill_has_no_nested_parentheses():
    text = SKILLS["claim"].files["SKILL.md"]
    assert not any(_nested_parens(line) for line in text.splitlines())
