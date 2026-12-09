"""Session, plan and project skills ship and name the commands they rely on."""
import re

from maxwells_demon.resources import load_skills

SKILLS = load_skills()
NAMES = ("resume", "save-state", "plan-update", "record-decision", "promote-routine",
         "setup-project", "sync")
MENTIONS = {
    "resume": ["demon status"],
    "save-state": ["demon save", "demon check --fast"],
    "record-decision": ["demon new decision"],
    "promote-routine": ["demon index"],
    "setup-project": ["questions", "methods", "data", "conventions", "result", "harness",
                      "demon mcp", "demon sync", "demon setup done"],
    "sync": ["demon migrate", "demon sync --dry-run"],
}


def test_skills_shipped():
    for name in NAMES:
        assert name in SKILLS, name
        assert "Stop if" in SKILLS[name].body, name


def test_required_mentions():
    for name, words in MENTIONS.items():
        body = SKILLS[name].body
        for w in words:
            assert w in body, f"{name}: {w}"


def test_setup_project_shows_before_commit():
    sentences = re.split(r"(?<=[.;])\s+|\n", SKILLS["setup-project"].body)
    assert any("before" in s and "commit" in s for s in sentences)


def test_setup_project_commit_order():
    """After the yes: sync without committing, one setup commit, mcp add, setup done."""
    body = SKILLS["setup-project"].body
    tail = body[body.index("After the yes"):]
    steps = ["demon sync --no-commit", '"Demon-Role: setup"', "demon mcp add",
             "demon setup done"]
    pos = [tail.index(s) for s in steps]
    assert pos == sorted(pos)
    assert "--no-verify" not in body
