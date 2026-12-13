"""`using-demon`: the PI maps plain requests to skills and commands, and runs them itself."""
import math
import re

from maxwells_demon.checks.budgets import tokens
from maxwells_demon.managed import render_block
from maxwells_demon.resources import data_dir, load_agents, load_skills

SKILLS = load_skills()
AGENTS = load_agents()
BODY = SKILLS["using-demon"].body if "using-demon" in SKILLS else ""

ROWS = {  # intent keyword -> what its row must name
    "question": ["plan-update", "new-study"],
    "test whether": ["new-study", "preregister"],
    "run": ["run-experiment", "researcher"],
    "where are we": ["demon status"],
    "results": ["close-study"],
    "claim": ["claim"],
    "literature": ["find-papers", "literature-review", "summarize-paper"],
    "PDFs": ["demon refs"],
    "write": ["new-paper", "paper-writing"],
    "publish": ["export-paper"],
    "disagree": ["discrepancy"],
    "code": ["validate-code"],
    "derivation": ["derive"],
    "reconfigure": ["setup"],
    "harness": ["demon sync"],
    "plot": ["figure-style"],
}


def _rows():
    return [ln for ln in BODY.splitlines() if ln.startswith("|") and "---" not in ln][1:]


def test_shipped_with_trigger_description():
    s = SKILLS["using-demon"]
    assert s.description.startswith("Use when the user asks for anything in this project")
    assert "\n" not in s.description


def test_within_cap():
    assert math.ceil(len(SKILLS["using-demon"].files["SKILL.md"]) / 4) <= 600


def test_one_row_per_intent():
    rows = _rows()
    for key, names in ROWS.items():
        hit = [r for r in rows if key.lower() in r.split("|")[1].lower()]
        assert hit, key
        assert any(all(n in r for n in names) for r in hit), (key, names)


def test_every_named_skill_or_role_exists():
    names = set(SKILLS) | set(AGENTS)
    spans = re.findall(r"`([^`]+)`", BODY)
    bare = [s for s in spans if re.fullmatch(r"[a-z][a-z-]*", s)]
    assert len(bare) >= 15
    assert not [s for s in bare if s not in names], bare


def test_rules():
    text = " ".join(BODY.split())
    assert "Run every command yourself" in text
    assert "`demon approve`" in text and "paste" in text
    assert "Never make the user choose a command" in text
    assert "one plain-language question" in text
    assert "Next:" in text


def test_block_routes_through_using_demon():
    raw = (data_dir() / "agents_block.md").read_text(encoding="utf-8")
    flat = " ".join(raw.split())
    assert "`using-demon`" in flat and "run the commands yourself" in flat
    assert "`Next:`" in flat and "`demon status`" in flat
    assert tokens(render_block([], None)) <= 600  # the block text alone
    names = sorted(SKILLS)
    assert tokens(render_block(names, ".claude/skills")) <= 780


def test_f03_block_says_trailers_go_in_one_block():
    raw = (data_dir() / "agents_block.md").read_text(encoding="utf-8")
    flat = " ".join(raw.split())
    assert "one block at the end of the message with no blank line between them" in flat
    assert "`Demon-Role: pi` directly followed by any `Co-Authored-By:` line" in flat
