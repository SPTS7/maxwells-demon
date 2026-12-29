"""Claude Code hook runtime: `demon hook session-start|pre-tool-use|stop`."""
import json

import pytest
from typer.testing import CliRunner

from maxwells_demon import gitutil, hooks
from maxwells_demon.cli import app
from maxwells_demon.frontmatter import read_yaml, write_yaml
from maxwells_demon.lock import lock_amendment, lock_study
from maxwells_demon.new import PREREG_HEADINGS, new_study

EVENTS = ("session-start", "pre-tool-use", "stop")


def _set_setup(project, value):
    cfg = project.root / ".demon" / "config.yaml"
    data = read_yaml(cfg)
    data["setup"] = value
    write_yaml(cfg, data)


def _locked_study(project):
    sdir = new_study(project, "demo", "Q-01")
    body = "\n".join(f"## {h}\n\nx = 1 within 0.1 ({h})\n" for h in PREREG_HEADINGS)
    (sdir / "prereg.md").write_text(body, encoding="utf-8", newline="\n")
    lock_study(project, "S-001")
    return sdir


def _edit(project, path, tool="Edit", cwd=None):
    return hooks.pre_tool_use({"cwd": str(cwd or project.root), "tool_name": tool,
                               "tool_input": {"file_path": str(path)}})


def _bash(project, command):
    return hooks.pre_tool_use({"cwd": str(project.root), "tool_name": "Bash",
                               "tool_input": {"command": command}})


# --- session-start ---------------------------------------------------------

def test_session_start_prints_status_and_state(project):
    _set_setup(project, "done")
    (project.root / "STATE.md").write_text("# State\n\n## Next steps\n\nfind the bug\n",
                                           encoding="utf-8")
    code, out, err = hooks.session_start({"cwd": str(project.root)})
    assert code == 0 and err == ""
    # STATE.md already lists studies and approvals: only the check count is added.
    assert out.startswith("Checks (fast):")
    assert "Active studies:" not in out and "Pending approvals:" not in out
    assert "\n\n# State\n" in out and "find the bug" in out
    assert "Setup pending" not in out


def test_session_start_without_state_prints_status(project):
    _set_setup(project, "done")
    (project.root / "STATE.md").unlink()
    code, out, _ = hooks.session_start({"cwd": str(project.root)})
    assert code == 0
    assert out.startswith("Active studies:") and "Checks (fast):" in out


def test_session_start_setup_pending_line_first(project):
    _set_setup(project, "pending")
    code, out, _ = hooks.session_start({"cwd": str(project.root)})
    assert code == 0
    assert out.splitlines()[0] == (
        "Setup pending: before any other work, follow setup.md of the demon skill in "
        "this conversation (it interviews the user; do not delegate it).")


def test_session_start_with_state_shows_literature_line(project):
    from maxwells_demon.literature import store
    _set_setup(project, "done")
    (project.root / "STATE.md").write_text("# State\n", encoding="utf-8")
    store.add_ref(project, title="Some paper", authors=["Doe, Jane"], year=1999,
                  why="background", arxiv="2101.00001", priority="high")
    _, out, _ = hooks.session_start({"cwd": str(project.root)})
    lines = out.splitlines()
    assert lines[0].startswith("Checks (fast):")
    assert lines[1] == "literature: 1 wanted, 1 high (literature/WANTED.md)"
    assert lines[2:4] == ["", "# State"]


def test_session_start_truncates_long_state(project):
    _set_setup(project, "done")
    (project.root / "STATE.md").write_text("x" * 50 + "\n" + "line\n" * 5000,
                                           encoding="utf-8")
    code, out, _ = hooks.session_start({"cwd": str(project.root)})
    assert code == 0
    assert len(out) <= 6000
    assert out.rstrip("\n").splitlines()[-1] == "… truncated; read STATE.md"


# --- pre-tool-use: locked preregistrations ---------------------------------

def test_edit_locked_prereg_blocked(project):
    sdir = _locked_study(project)
    for tool in ("Edit", "Write", "MultiEdit"):
        code, out, err = _edit(project, sdir / "prereg.md", tool)
        assert code == 2 and out == ""
        assert "prereg.md of S-001 is locked" in err
        assert "demon lock S-001 --amendment" in err
    # other files of the same study are not blocked
    assert _edit(project, sdir / "analysis.md")[0] == 0
    # reading is not editing
    assert _edit(project, sdir / "prereg.md", "Read")[0] == 0


def test_edit_draft_prereg_allowed(project):
    sdir = new_study(project, "demo", "Q-01")
    assert _edit(project, sdir / "prereg.md") == (0, "", "")


def test_edit_locked_amendment_blocked(project):
    sdir = _locked_study(project)
    a1 = sdir / "amendments" / "A-01-2026-12-09.md"
    a1.write_text("change of plan\n", encoding="utf-8")
    assert _edit(project, a1)[0] == 0  # not locked yet: still a draft
    lock_amendment(project, "S-001", a1, results_seen=False)
    code, _, err = _edit(project, a1, "Write")
    assert code == 2 and "demon lock S-001 --amendment" in err
    # a new, unlocked amendment can be written
    assert _edit(project, sdir / "amendments" / "A-02-2026-12-10.md", "Write")[0] == 0


def test_relative_and_backslash_paths_resolved(project):
    sdir = _locked_study(project)
    rel = f"studies/{sdir.name}/prereg.md"
    assert _edit(project, rel)[0] == 2
    assert _edit(project, rel.replace("/", "\\"))[0] == 2
    assert _edit(project, f"./studies/../studies/{sdir.name}/prereg.md")[0] == 2
    # relative to a sub-directory cwd
    assert _edit(project, "prereg.md", cwd=sdir)[0] == 2
    assert _edit(project, "../prereg.md", cwd=sdir / "amendments")[0] == 2


# --- pre-tool-use: demon approve is human-only -----------------------------

APPROVE = [
    "demon approve S-001",
    "cd p && demon approve S-001",
    "uv run demon approve C-0001",
    "/abs/path/demon approve C-0001",
    "yes | demon approve C-0001",
    "demon.exe approve C-0001",
    "(demon approve C-0001)",
    "x;demon approve C-0001",
    "'demon' approve C-0001",
    "demon --no-color approve C-0001",
    "python -m maxwells_demon approve C-0001",
    "echo 'demon approve S-001'",  # accepted false positive
    "DEMON approve C-0001",
    "Demon Approve C-0001",
    'demon "approve" C-0001',
    "demon 'approve' C-0001",
    "demon \\\n  approve C-0001",
    "demon --no-color \\\n approve C-0001",
    "python -m maxwells_demon 'approve' C-0001",
]
FORGED = [
    'git commit --allow-empty -m "approve: S-001" --trailer "Demon-Approved: S-001"',
    "git commit -m x -m 'demon-approver: me'",
    "git log --grep=Demon-Approved",  # blocked too: the rule matches text, not intent
    "printf 'DEMON-APPROVED: C-0001' > msg",
]
ALLOWED = [
    "demon status",
    "git log --grep='^approve: '",
    "grep -r approve src",
    "demon check --fast",
    "uv run pytest tests/test_approve.py",
    "demonstrate approve",
]


@pytest.mark.parametrize("command", APPROVE)
def test_approve_variants_blocked(project, command):
    code, out, err = _bash(project, command)
    assert code == 2 and out == ""
    assert "demon approve is for the user only" in err
    assert "their own terminal" in err


@pytest.mark.parametrize("command", FORGED)
def test_approval_trailer_text_blocked(project, command):
    code, out, err = _bash(project, command)
    assert code == 2 and out == ""
    assert "Demon-Approved" in err and "demon approve" in err


@pytest.mark.parametrize("command", ALLOWED)
def test_non_approve_commands_allowed(project, command):
    assert _bash(project, command) == (0, "", "")


def test_odd_tool_input_allowed(project):
    for payload in ({"tool_name": "Bash"}, {"tool_name": "Bash", "tool_input": "x"},
                    {"tool_name": "Edit", "tool_input": {"file_path": None}},
                    {"tool_name": "Bash", "tool_input": {"command": 3}}):
        assert hooks.pre_tool_use({"cwd": str(project.root), **payload})[0] == 0


# --- stop ------------------------------------------------------------------

def test_stop_blocks_on_error_and_lists_it(project):
    sdir = _locked_study(project)
    (sdir / "prereg.md").write_text("tampered\n", encoding="utf-8")
    code, out, err = hooks.stop({"cwd": str(project.root), "stop_hook_active": False})
    assert code == 2 and out == ""
    lines = err.splitlines()
    assert lines[0] == "demon check --fast fails; fix before stopping:"
    assert any(l.startswith("ERROR prereg-integrity ") for l in lines[1:])
    assert len(lines) <= 22


def test_stop_clean_project_allows(project):
    assert hooks.stop({"cwd": str(project.root)}) == (0, "", "")


def test_stop_hook_active_never_blocks(project, monkeypatch):
    sdir = _locked_study(project)
    (sdir / "prereg.md").write_text("tampered\n", encoding="utf-8")
    assert hooks.stop({"cwd": str(project.root), "stop_hook_active": True}) == (0, "", "")
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, ["hook", "stop"],
                           input=json.dumps({"cwd": str(project.root), "stop_hook_active": True}))
    assert r.exit_code == 0 and r.output == ""
    r = CliRunner().invoke(app, ["hook", "stop"],
                           input=json.dumps({"cwd": str(project.root)}))
    assert r.exit_code == 2 and "prereg-integrity" in r.output


# --- CLI and failure modes (Review Focus 1) --------------------------------

def _invoke(event, stdin):
    return CliRunner().invoke(app, ["hook", event], input=stdin)


@pytest.mark.parametrize("event", EVENTS)
def test_outside_project_exits_zero_silently(tmp_path, monkeypatch, event):
    monkeypatch.chdir(tmp_path)
    for stdin in ("", json.dumps({"cwd": str(tmp_path), "tool_name": "Bash",
                                  "tool_input": {"command": "demon approve S-001"}})):
        r = _invoke(event, stdin)
        assert r.exit_code == 0, r.output
        assert r.output == ""


@pytest.mark.parametrize("event", EVENTS)
@pytest.mark.parametrize("stdin", ["", "not json", "{", "[1, 2]", "null", '"str"',
                                   '{"cwd": 5}', '{"cwd": "/no/such/dir/at/all"}'])
def test_malformed_stdin_exits_zero(tmp_path, monkeypatch, event, stdin):
    monkeypatch.chdir(tmp_path)
    r = _invoke(event, stdin)
    assert r.exit_code == 0, r.output
    assert r.output == ""


@pytest.mark.parametrize("event", ["pre-tool-use", "stop"])
@pytest.mark.parametrize("stdin", ["", "not json", "[1]"])
def test_malformed_stdin_in_clean_project_exits_zero(project, monkeypatch, event, stdin):
    monkeypatch.chdir(project.root)
    r = _invoke(event, stdin)
    assert r.exit_code == 0 and r.output == ""


@pytest.mark.parametrize("event", EVENTS)
@pytest.mark.parametrize("config", [": : not yaml [", "toolkit_version: [1, 2]\nsetup: maybe\n",
                                    "- a list\n"])
def test_broken_config_exits_zero(project, monkeypatch, event, config):
    _locked_study(project)
    (project.root / ".demon" / "config.yaml").write_text(config, encoding="utf-8")
    monkeypatch.chdir(project.root)
    payload = {"cwd": str(project.root), "tool_name": "Bash",
               "tool_input": {"command": "demon approve S-001"}}
    r = _invoke(event, json.dumps(payload))
    assert r.exit_code == 0, r.output
    assert r.output == ""


def test_unknown_event_exits_zero(project, monkeypatch):
    monkeypatch.chdir(project.root)
    r = _invoke("post-tool-use", "{}")
    assert r.exit_code == 0 and r.output == ""


def test_cli_blocks_with_exit_2_and_stderr(project, monkeypatch):
    sdir = _locked_study(project)
    monkeypatch.chdir(project.root)
    r = _invoke("pre-tool-use", json.dumps({"cwd": str(project.root), "tool_name": "Write",
                                            "tool_input": {"file_path": str(sdir / "prereg.md")}}))
    assert r.exit_code == 2 and "is locked" in r.output


def test_cli_session_start_prints_context(project, monkeypatch):
    monkeypatch.chdir(project.root)
    r = _invoke("session-start", json.dumps({"cwd": str(project.root)}))
    assert r.exit_code == 0 and r.output.startswith("Setup pending:")


def test_dispatch_swallows_any_exception(project, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("bug")
    monkeypatch.setattr(hooks, "run_checks", boom)
    monkeypatch.setattr(hooks, "status_text", boom)
    monkeypatch.setattr(hooks, "checks_line", boom)
    for event in EVENTS:
        assert hooks.dispatch(event, json.dumps({"cwd": str(project.root)})) == (0, "", "")


def test_swallowed_errors_are_logged(project, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("bug in a check")
    monkeypatch.setattr(hooks, "run_checks", boom)
    payload = json.dumps({"cwd": str(project.root)})
    assert hooks.dispatch("stop", payload) == (0, "", "")
    assert hooks.dispatch("stop", payload) == (0, "", "")
    log = (project.store_dir / "hook-errors.log").read_text(encoding="utf-8")
    assert log.count("RuntimeError: bug in a check") == 2
    assert " stop\n" in log and "Traceback" in log
    assert gitutil.git(project.root, "check-ignore", ".demon/store/hook-errors.log")


def test_broken_config_is_logged(project):
    (project.root / ".demon" / "config.yaml").write_text(": [", encoding="utf-8")
    assert hooks.dispatch("stop", json.dumps({"cwd": str(project.root)})) == (0, "", "")
    log = project.root / ".demon" / "store" / "hook-errors.log"
    assert "ConfigError" in log.read_text(encoding="utf-8")


def test_outside_a_project_logs_nothing(tmp_path):
    assert hooks.dispatch("stop", json.dumps({"cwd": str(tmp_path)})) == (0, "", "")
    assert not (tmp_path / ".demon").exists()


def test_unwritable_hook_log_is_silent(project, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("bug")
    monkeypatch.setattr(hooks, "run_checks", boom)
    (project.store_dir / "hook-errors.log").mkdir(parents=True)
    assert hooks.dispatch("stop", json.dumps({"cwd": str(project.root)})) == (0, "", "")


def test_hook_hidden_from_help():
    r = CliRunner().invoke(app, ["--help"])
    assert r.exit_code == 0 and " hook " not in r.output


def test_missing_event_exits_zero(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = CliRunner().invoke(app, ["hook"], input="")
    assert r.exit_code == 0 and r.output == ""


@pytest.mark.parametrize("event", EVENTS)
@pytest.mark.parametrize("stdin", ["not json", "{", "[1]", "null", '"s"', "3"])
def test_malformed_stdin_in_failing_project_exits_zero_silently(project, monkeypatch,
                                                                 event, stdin):
    sdir = _locked_study(project)
    (sdir / "prereg.md").write_text("tampered\n", encoding="utf-8")
    monkeypatch.chdir(project.root)
    r = _invoke(event, stdin)
    assert r.exit_code == 0 and r.output == ""


def test_stop_with_empty_stdin_never_blocks(project, monkeypatch):
    sdir = _locked_study(project)
    (sdir / "prereg.md").write_text("tampered\n", encoding="utf-8")
    monkeypatch.chdir(project.root)
    r = _invoke("stop", "")
    assert r.exit_code == 0 and r.output == ""
    assert hooks.dispatch("stop", "  \n") == (0, "", "")


def test_tilde_path_expanded(project, monkeypatch):
    sdir = _locked_study(project)
    monkeypatch.setenv("HOME", str(project.root))
    monkeypatch.setenv("USERPROFILE", str(project.root))
    assert _edit(project, f"~/studies/{sdir.name}/prereg.md", cwd=sdir)[0] == 2


def test_amendment_name_case_insensitive(project):
    sdir = _locked_study(project)
    a1 = sdir / "amendments" / "A-01-2026-12-09.md"
    a1.write_text("change of plan\n", encoding="utf-8")
    lock_amendment(project, "S-001", a1, results_seen=False)
    assert _edit(project, sdir / "amendments" / "a-01-2026-12-09.md")[0] == 2
