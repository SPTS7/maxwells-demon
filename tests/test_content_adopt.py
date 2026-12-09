"""The `adopt-project` skill and the content that routes an import to it."""
import math
import re

from maxwells_demon import hooks
from maxwells_demon.frontmatter import read_yaml, write_yaml
from maxwells_demon.resources import load_agents, load_skills

SKILLS = load_skills()
AGENTS = load_agents()


def _body() -> str:
    return SKILLS["adopt-project"].body


def test_skill_shipped_and_within_cap():
    s = SKILLS["adopt-project"]
    assert s.description == ("Use when importing an existing repository into demon "
                             "(an import is in progress: .demon/adopt/ exists and setup is "
                             "pending)")
    assert math.ceil(len(s.files["SKILL.md"]) / 4) <= 500
    lines = [ln for ln in s.body.strip().splitlines() if ln.strip()]
    assert lines[-1].startswith("Stop if")
    assert sum(ln.startswith("Stop if") for ln in lines) == 1
    steps = [int(m.group(1)) for ln in lines if (m := re.match(r"(\d+)\. ", ln))]
    assert steps == list(range(1, 8))


def test_required_mentions():
    body = _body()
    for w in ("demon adopt inventory", "demon adopt outline", "demon adopt status",
              "demon adopt show", "demon adopt approve", "demon adopt apply --dry-run",
              "demon adopt report", "demon alias", "demon setup done", "results_seen",
              "mapping.yaml"):
        assert w in body, w


def test_steps_in_order():
    body = _body()
    order = ["demon adopt inventory", "status_map", "results_seen", "demon adopt status",
             "demon adopt show", "demon adopt apply --dry-run", "demon adopt report",
             "## This project", "demon setup done", "demon-adopt"]
    pos = [body.index(w) for w in order]
    assert pos == sorted(pos)


def test_step_7_shows_then_commits_as_setup_then_setup_done():
    step = next(ln for ln in _body().splitlines() if ln.startswith("7. "))
    order = ["## This project", "STATE.md", "Show the user", '--trailer "Demon-Role: setup"',
             "demon setup done"]
    pos = [step.index(w) for w in order]
    assert pos == sorted(pos)


def test_from_hint_names_backslash_and_bracket():
    step = next(ln for ln in _body().splitlines() if ln.startswith("3. "))
    assert "`?`" in step and "`\\`" in step and "`[`" in step


def test_approve_is_for_the_user():
    sentences = re.split(r"(?<=[.;])\s+|\n", _body())
    hit = [s for s in sentences if "demon adopt approve" in s]
    assert hit and all("user" in s for s in hit)


def test_questions_go_under_ask_for_a_subagent():
    assert "`Ask:`" in _body()


def test_setup_role_points_to_adopt_project():
    body = AGENTS["setup"].body
    flat = " ".join(body.split())
    assert ".demon/adopt/" in flat and "`adopt-project`" in flat and "`demon adopt guide`" in flat
    assert ".demon/adopt/` exists and setup is pending" in flat


def test_setup_project_defers_to_adopt_project():
    first = SKILLS["setup-project"].body.strip().splitlines()[0]
    assert ".demon/adopt/" in first and "`adopt-project`" in first
    assert "and setup is pending" in first


def test_using_demon_routes_imports_and_leaves_approval_to_the_user():
    body = SKILLS["using-demon"].body
    row = next(r for r in body.splitlines() if r.startswith("|") and "import" in r.split("|")[1])
    assert "`demon adopt start <path>`" in row and "`adopt-project`" in row
    assert "open that folder and follow `adopt-project`" in row
    rule = next(ln for ln in body.splitlines() if "never types demon commands" in ln)
    assert "`demon adopt approve`" in rule


def test_session_start_points_an_import_to_adopt_project(project):
    cfg = project.root / ".demon" / "config.yaml"
    data = read_yaml(cfg)
    data["setup"] = "pending"
    write_yaml(cfg, data)
    (project.root / ".demon" / "adopt").mkdir()
    (project.root / ".demon" / "adopt" / "state.yaml").write_text("stage: mapping\n",
                                                                  encoding="utf-8")
    code, out, _ = hooks.session_start({"cwd": str(project.root)})
    assert code == 0
    assert out.splitlines()[0] == hooks.ADOPT_PENDING
    assert "adopt-project" in hooks.ADOPT_PENDING and "demon adopt guide" in hooks.ADOPT_PENDING
    assert "Setup pending" not in out


def test_no_adopt_routing_once_setup_is_done(project):
    """The route switches off: setup done, .demon/adopt/ still present."""
    (project.root / ".demon" / "adopt").mkdir()
    (project.root / ".demon" / "adopt" / "state.yaml").write_text("stage: applied\n",
                                                                  encoding="utf-8")
    cfg = project.root / ".demon" / "config.yaml"
    data = read_yaml(cfg)
    data["setup"] = "done"
    write_yaml(cfg, data)
    _, out, _ = hooks.session_start({"cwd": str(project.root)})
    assert hooks.ADOPT_PENDING not in out and "adopt-project" not in out
    from maxwells_demon.nextsteps import next_steps
    from maxwells_demon.project import Project
    assert not any("adopt-project" in s for s in next_steps(Project.find(project.root)))


def test_status_during_mapping_points_to_adopt_project(project):
    from maxwells_demon.project import Project
    from maxwells_demon.state import status_text
    (project.root / ".demon" / "adopt").mkdir()
    write_yaml(project.root / ".demon" / "adopt" / "state.yaml",
               {"base": "0" * 40, "branch": "demon-adopt", "stage": "mapping"})
    cfg = project.root / ".demon" / "config.yaml"
    data = read_yaml(cfg)
    data["setup"] = "pending"
    write_yaml(cfg, data)
    text = status_text(Project.find(project.root))
    nxt = text.split("Next:\n", 1)[1].splitlines()
    assert "`adopt-project`" in nxt[0] and "setup-project" not in text
