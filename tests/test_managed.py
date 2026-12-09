import pytest
from hypothesis import given, strategies as st

from maxwells_demon.checks.budgets import tokens
from maxwells_demon.managed import END, START, ManagedError, render_block, replace_block

NAMES = [f"skill-{i}" for i in range(22)]


@given(before=st.text(), after=st.text(), block=st.text(min_size=1))
def test_replace_keeps_outside_bytes(before, after, block):
    if START in before + after + block or END in before + after + block:
        return
    if "old" in before + after + block:  # the old body must be the only "old"
        return
    text = f"{before}{START}\nold\n{END}{after}"
    out = replace_block(text, block)
    assert out.startswith(before + START) and out.endswith(END + after)
    assert block.strip("\n") in out and "old" not in out


def test_missing_end_marker_raises():
    with pytest.raises(ManagedError):
        replace_block(f"a\n{START}\nx\n", "b")


def test_duplicate_markers_raise():
    with pytest.raises(ManagedError):
        replace_block(f"{START}\n{END}\n{START}\n{END}\n", "b")


def test_out_of_order_raises():
    with pytest.raises(ManagedError):
        replace_block(f"{END}\n{START}\n", "b")


def test_block_within_cap():
    assert tokens(render_block(NAMES, ".claude/skills")) <= 700


def test_skills_line_optional():
    assert "Skills (load on demand)" not in render_block(NAMES, None)
    assert ".claude/skills/<name>/SKILL.md — skill-0, skill-1" in render_block(NAMES, ".claude/skills")


def test_block_rules():
    block = render_block([], None)
    rules = [ln for ln in block.splitlines() if ln.startswith("- ")]
    assert "setup: pending" in rules[0] and "yourself" in rules[0]
    assert "Demon-Role: pi" in block
    assert ".claude/agents" in block and ".claude/skills" in block
    assert "(`.claude/`," not in block


def test_block_names_required_commands():
    block = render_block([], None)
    for s in ("demon lock", "demon run", "demon approve", "demon check --fast", "demon save",
              "demon sync", "library/REGISTRY.md", "claims/INDEX.md", "Demon-Role",
              "literature/summaries/INDEX.md", "literature/WANTED.md", "demon refs"):
        assert s in block, s
