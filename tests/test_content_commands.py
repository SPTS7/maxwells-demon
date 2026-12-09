"""Shipped content names only commands that exist, and the wheel carries it."""
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest
import typer

from maxwells_demon.cli import app
from maxwells_demon.resources import data_dir, load_agents, load_skills

HOOK_EVENTS = {"session-start", "pre-tool-use", "stop"}
GROUPS = ("study", "new", "mcp", "setup", "hook", "refs", "adopt")
BARE_OK = {"refs"}  # `demon refs` (and `demon refs --commit`) is a command in itself
# A command mention starts a code span: `demon <word> [<word>|<word>…]`. Only backticked
# mentions are linted: prose such as "run demon sync" is not checked, so content should
# put every command it tells an agent to run in backticks.
MENTION = re.compile(r"`demon ([a-z][a-z-]*)(?: ([a-z][a-z|-]*))?")


def _shipped_texts():
    d = data_dir()
    for p in sorted((d / "agents").glob("*.md")):
        yield p
    for p in sorted((d / "skills").rglob("*.md")):
        yield p
    yield d / "agents_block.md"


def _registered():
    root = typer.main.get_command(app)
    top = set(root.commands)
    subs = {name: set(getattr(cmd, "commands", {}) or {}) for name, cmd in root.commands.items()}
    subs["hook"] = HOOK_EVENTS  # one command taking the event as an argument
    return top, subs


def _bad_mentions(text: str, top, subs) -> tuple[list[str], int]:
    """(bad mentions, number of mentions seen) in one text."""
    bad, seen = [], 0
    for m in MENTION.finditer(text):
        seen += 1
        word, rest = m.group(1), m.group(2)
        if word not in top:
            bad.append(f"demon {word}")
        elif word in GROUPS:
            if rest is None and word in BARE_OK:
                continue
            for w in (rest or "").split("|"):
                if w not in subs[word]:
                    bad.append(f"demon {word} {w or '(no subcommand)'}")
    return bad, seen


def test_content_names_only_real_commands():
    top, subs = _registered()
    bad, seen = [], 0
    for path in _shipped_texts():
        found, n = _bad_mentions(path.read_text(encoding="utf-8"), top, subs)
        bad += [f"{path.name}: {b}" for b in found]
        seen += n
    assert seen > 20  # the regex really finds the mentions
    assert not bad, bad


def test_refs_subcommand_lint():
    top, subs = _registered()
    ok = ("Run `demon refs`, then `demon refs --commit`; add with `demon refs add`, "
          "see `demon refs show`, `demon refs want|fetch`.")
    assert _bad_mentions(ok, top, subs) == ([], 5)
    bad, _ = _bad_mentions("Try `demon refs nonsense` and `demon new`.", top, subs)
    assert bad == ["demon refs nonsense", "demon new (no subcommand)"]


PLAN3_SKILLS = {
    "amend-prereg", "claim", "close-study", "convergence", "fitting", "new-study",
    "plan-update", "preregister", "promote-routine", "record-decision", "resume", "review",
    "run-experiment", "sanity-check", "save-state", "setup-project", "sync", "uncertainty"}


PLAN2_SKILLS = {"find-papers", "summarize-paper", "literature-review", "cite-check"}
PHYSICS_PRACTICE_SKILLS = {"validate-code", "discrepancy", "derive"}
PAPER_SKILLS = {"new-paper", "paper-writing", "figure-style", "export-paper"}
SELF_USE_SKILLS = {"using-demon"}
ADOPT_SKILLS = {"adopt-project"}
ALL_SKILLS = (PLAN3_SKILLS | PLAN2_SKILLS | PHYSICS_PRACTICE_SKILLS | PAPER_SKILLS
              | SELF_USE_SKILLS | ADOPT_SKILLS)


def test_all_skills_and_six_roles_shipped():
    assert sorted(load_agents()) == sorted(
        ["setup", "researcher", "reviewer", "writer", "librarian", "clerk"])
    assert set(load_skills()) == ALL_SKILLS
    assert len(load_skills()) == len(ALL_SKILLS) == 31
    assert PAPER_SKILLS <= set(load_skills())


def test_adopt_subcommand_lint():
    top, subs = _registered()
    assert {"start", "guide", "inventory", "outline", "status", "show", "approve", "apply",
            "report"} == subs["adopt"]
    ok = ("`demon adopt start`, `demon adopt guide|inventory|status|report`, "
          "`demon adopt outline`, `demon adopt show`, `demon adopt approve`, "
          "`demon adopt apply`.")
    assert _bad_mentions(ok, top, subs) == ([], 6)
    bad, _ = _bad_mentions("`demon adopt nonsense`, `demon alias`, `demon migrate`.", top, subs)
    assert bad == ["demon adopt nonsense"]


def test_paper_commands_are_real():
    top, subs = _registered()
    text = ("`demon new paper`, `demon figure`, `demon export` and "
            "`demon new review` exist.")
    assert _bad_mentions(text, top, subs) == ([], 4)


@pytest.mark.slow
@pytest.mark.skipif(shutil.which("uv") is None, reason="uv not installed")
def test_wheel_contains_data(tmp_path):
    repo = Path(__file__).resolve().parents[1]
    subprocess.run(["uv", "build", "--wheel", "--out-dir", str(tmp_path)], cwd=repo,
                   check=True, capture_output=True)
    wheel = next(tmp_path.glob("*.whl"))
    names = set(zipfile.ZipFile(wheel).namelist())
    for rel in ("agents/researcher.md", "skills/preregister/SKILL.md",
                "skills/uncertainty/scripts/bootstrap.py", "templates/project/AGENTS.md",
                "skills/figure-style/scripts/paper.mplstyle"):
        assert f"maxwells_demon/data/{rel}" in names, rel
    assert ("maxwells_demon/data/skills/summarize-paper/LICENSE-academic-article-summarizer.txt"
            in names)
    assert any(re.fullmatch(r"[^/]+\.dist-info/licenses/THIRD_PARTY_NOTICES\.md", n)
               for n in names)
