"""The import guide (`demon adopt guide`) and what routes an import to it."""
from maxwells_demon import hooks
from maxwells_demon.frontmatter import read_yaml, write_yaml
from maxwells_demon.resources import data_dir


def _body() -> str:
    return (data_dir() / "guides" / "adopt.md").read_text(encoding="utf-8")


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
    order = ["## This project", "STATE.md", "Show the user", "commit them",
             "demon setup done"]
    pos = [step.index(w) for w in order]
    assert pos == sorted(pos)


def test_from_hint_names_backslash_and_bracket():
    step = next(ln for ln in _body().splitlines() if ln.startswith("3. "))
    assert "`?`" in step and "`\\`" in step and "`[`" in step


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
    assert "demon adopt guide" in hooks.ADOPT_PENDING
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
    assert hooks.ADOPT_PENDING not in out and "adopt guide" not in out
    from maxwells_demon.nextsteps import next_steps
    from maxwells_demon.project import Project
    assert not any("adopt guide" in s for s in next_steps(Project.find(project.root)))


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
    assert "`demon adopt guide`" in nxt[0] and "setup.md" not in text
