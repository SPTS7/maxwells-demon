"""A fresh project through the CLI: in sync, hooks runnable, MCP wiring, upgrade path."""
import json
import math
import shlex

import pytest
from typer.testing import CliRunner

import maxwells_demon
from maxwells_demon import gitutil
from maxwells_demon.cli import app
from maxwells_demon.frontmatter import read_yaml

runner = CliRunner()


def demon(*args, expect=0, input=None):
    r = runner.invoke(app, list(args), input=input)
    assert r.exit_code == expect, f"demon {' '.join(args)} -> {r.exit_code}\n{r.output}"
    return r.output


@pytest.fixture
def fresh(tmp_path, monkeypatch):
    for k in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{k}_NAME", "Test")
        monkeypatch.setenv(f"GIT_{k}_EMAIL", "test@example.com")
    monkeypatch.chdir(tmp_path)
    demon("init", "p")
    root = tmp_path / "p"
    monkeypatch.chdir(root)
    return root


def _rules(output):
    return {line.split()[1] for line in output.splitlines()
            if line.startswith(("ERROR ", "WARNING ", "INFO "))}


def test_fresh_project_is_in_sync_and_clean(fresh):
    out = demon("check")
    assert "0 errors" in out
    assert not _rules(out) & {"sync-current", "budgets", "numbers"}
    assert "already in sync" in demon("sync")
    agents_md = (fresh / "AGENTS.md").read_text(encoding="utf-8")
    assert math.ceil(len(agents_md) / 4) <= 2500
    assert len([p for p in (fresh / ".claude" / "agents").iterdir() if p.is_file()]) == 6
    skills = {p.name for p in (fresh / ".claude" / "skills").iterdir() if p.is_dir()}
    assert len(skills) == 31
    assert {"new-paper", "paper-writing", "figure-style", "export-paper"} <= skills
    assert gitutil.is_clean(fresh)


def test_session_start_on_fresh_project_mentions_setup(fresh):
    out = demon("hook", "session-start", input=json.dumps({"cwd": str(fresh)}))
    assert "setup-project" in out and "Setup pending" in out


def _hook_commands(root):
    settings = json.loads((root / ".claude" / "settings.json").read_text(encoding="utf-8"))
    out = {}
    for event, groups in settings["hooks"].items():
        for g in groups:
            for h in g["hooks"]:
                out[event] = h["command"]
    return out


def _run_hook(command, payload):
    argv = shlex.split(command)
    assert argv[0] == "demon"
    return runner.invoke(app, argv[1:], input=json.dumps(payload))


def test_generated_hooks_run(fresh):
    cmds = _hook_commands(fresh)
    assert set(cmds) == {"SessionStart", "PreToolUse", "Stop"}
    base = {"cwd": str(fresh), "session_id": "s", "transcript_path": "/dev/null"}
    payloads = {
        "SessionStart": {**base, "hook_event_name": "SessionStart", "source": "startup"},
        "PreToolUse": {**base, "hook_event_name": "PreToolUse", "tool_name": "Bash",
                       "tool_input": {"command": "demon status"}},
        "Stop": {**base, "hook_event_name": "Stop", "stop_hook_active": False},
    }
    for event, cmd in cmds.items():
        r = _run_hook(cmd, payloads[event])
        assert r.exit_code == 0, (event, r.output)
    blocked = {**payloads["PreToolUse"], "tool_input": {"command": "demon approve C-0001"}}
    r = _run_hook(cmds["PreToolUse"], blocked)
    assert r.exit_code == 2
    assert "for the user only" in r.output


def test_mcp_add_updates_mcp_json_and_tools(fresh):
    out = demon("mcp", "add", "lit", "--command", "uvx lit-server",
                "--capability", "literature-search:search")
    assert "synced" in out
    servers = json.loads((fresh / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]
    assert servers["lit"]["command"] == "uvx"
    researcher = (fresh / ".claude" / "agents" / "researcher.md").read_text(encoding="utf-8")
    tools_line = next(ln for ln in researcher.splitlines() if ln.startswith("tools:"))
    assert "mcp__lit__search" in tools_line
    body = gitutil.git(fresh, "log", "-1", "--format=%B")
    assert "Demon-Sync:" in body
    changed = gitutil.git(fresh, "show", "--name-only", "--format=", "HEAD").split()
    assert ".demon/mcp.yaml" in changed and ".mcp.json" in changed
    assert gitutil.is_clean(fresh)
    assert "0 errors" in demon("check")


def test_upgrade_path(fresh, monkeypatch):
    monkeypatch.setattr(maxwells_demon, "__version__", "99.0.0")
    out = demon("check")
    assert "toolkit-version" in _rules(out) and "demon migrate" in out
    demon("sync", expect=1)
    demon("migrate", "--yes")
    assert "Demon-Migrate:" in gitutil.git(fresh, "log", "-1", "--format=%B")
    assert read_yaml(fresh / ".demon" / "config.yaml")["toolkit_version"] == "99.0.0"
    ci = next((fresh / ".github" / "workflows").glob("*.yml")).read_text(encoding="utf-8")
    assert "@v99.0.0" in ci
    assert "0 errors, 0 warnings" in demon("check")
    assert "already in sync" in demon("sync")


def test_setup_skill_order_with_two_harnesses(fresh, monkeypatch):
    """The setup-project skill's steps after the user's yes, in its exact order, with a
    harness change in the drafts: sync --no-commit, one setup commit (through the real
    pre-commit hook), mcp add per preset, setup done."""
    import os
    import shutil
    import subprocess
    import sys
    from pathlib import Path
    bindir = Path(sys.executable).parent
    if shutil.which("demon", path=str(bindir)) is None:
        pytest.skip("demon console script not installed next to the interpreter")
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ.get('PATH', '')}")
    assert shutil.which("demon"), "the pre-commit hook needs demon on PATH to actually run"
    agents = fresh / "AGENTS.md"
    agents.write_text(agents.read_text(encoding="utf-8").replace(
        "Not set up yet — run the setup-project skill.", "Muon g-2 analysis."),
        encoding="utf-8")
    with (fresh / "PLAN.md").open("a", encoding="utf-8") as f:
        f.write("| Q-01 | What is a_mu? | active | |\n")
    cfg = fresh / ".demon" / "config.yaml"
    cfg.write_text(cfg.read_text(encoding="utf-8").replace(
        "harnesses:\n- claude-code", "harnesses:\n- claude-code\n- generic"), encoding="utf-8")
    assert read_yaml(cfg)["harnesses"] == ["claude-code", "generic"]

    demon("sync", "--no-commit")
    subprocess.run(["git", "add", "-A"], cwd=fresh, check=True)
    r = subprocess.run(["git", "commit", "-q", "-m", "setup: project drafts",
                        "--trailer", "Demon-Role: setup"], cwd=fresh,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    demon("mcp", "add", "arxiv")
    assert "setup done" in demon("setup", "done")

    assert gitutil.is_clean(fresh)
    assert read_yaml(cfg)["setup"] == "done"
    assert "already in sync" in demon("sync")
    assert "0 errors" in demon("check")
    log = gitutil.git(fresh, "log", "--format=%s").splitlines()
    assert log[:3] == ["chore: setup done", "chore: demon sync", "setup: project drafts"]


def test_opencode_and_pi_through_the_cli(fresh):
    cfg = fresh / ".demon" / "config.yaml"
    cfg.write_text(cfg.read_text(encoding="utf-8").replace(
        "harnesses:\n- claude-code", "harnesses:\n- claude-code\n- opencode\n- pi"),
        encoding="utf-8")
    out = demon("sync")
    assert "trust this project" in out
    demon("mcp", "add", "arxiv")
    assert (fresh / ".opencode" / "skills" / "role-reviewer" / "SKILL.md").is_file()
    assert (fresh / ".pi" / "skills" / "claim" / "SKILL.md").is_file()
    assert "arxiv" in json.loads((fresh / "opencode.json").read_text(encoding="utf-8"))["mcp"]["servers"]
    assert "arxiv" in json.loads((fresh / ".pi" / "mcp.json").read_text(encoding="utf-8"))["mcpServers"]
    assert "already in sync" in demon("sync")
    assert "0 errors" in demon("check")
    assert gitutil.git(fresh, "status", "--porcelain").split() == ["M", ".demon/config.yaml"]


def test_notes_say_what_to_do_without_a_blanket_prefix():
    from maxwells_demon.adapters import generic, pi
    from maxwells_demon.model.mcp import McpConfig, McpServer
    mcp = McpConfig(servers=[McpServer(name="arxiv", command=["uvx", "arxiv-mcp-server"],
                                       capabilities={"literature": []})])
    g = generic.render(None, {}, {}, mcp).notes
    assert g and all("configure by hand" in n for n in g)
    p = pi.render(None, {}, {}, McpConfig()).notes
    assert p == [pi.TRUST_NOTE] and "by hand" not in p[0]
