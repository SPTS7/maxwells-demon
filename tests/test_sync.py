import hashlib
import json
import re
import shutil
import subprocess

import pytest
from typer.testing import CliRunner

import maxwells_demon
from maxwells_demon import resources, sync
from maxwells_demon.checks import run_checks
from maxwells_demon.ci import CI_PATH
from maxwells_demon.cli import app
from maxwells_demon.frontmatter import read_yaml, write_yaml
from maxwells_demon.managed import END, START
from maxwells_demon.mcp import add_server
from maxwells_demon.model.mcp import McpServer, load_mcp, save_mcp
from maxwells_demon.scaffold import HOOK_MARKER, init_project
from maxwells_demon.versioning import VersionError

AGENT = """---
name: {name}
description: The {name} role.
tier: strong
capabilities: [read, shell]
may_edit: ['studies/**']
inputs: a study id
output: studies/<id>/out.md
---
{body}
"""

SKILL = """---
name: {name}
description: Use when doing {name}.
---
Do {name}.
"""


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


@pytest.fixture
def data(tmp_path, monkeypatch):
    d = tmp_path / "data"
    for name in ("researcher", "reviewer"):
        _write(d / "agents" / f"{name}.md", AGENT.format(name=name, body=f"Shipped {name}."))
    for name in ("claim", "resume"):
        _write(d / "skills" / name / "SKILL.md", SKILL.format(name=name))
    monkeypatch.setattr(resources, "data_dir", lambda: d)
    return d


@pytest.fixture
def proj(tmp_path, monkeypatch, data):
    for k, v in [("AUTHOR_NAME", "T"), ("AUTHOR_EMAIL", "t@e.com"),
                 ("COMMITTER_NAME", "T"), ("COMMITTER_EMAIL", "t@e.com")]:
        monkeypatch.setenv(f"GIT_{k}", v)
    p = init_project(tmp_path / "p", "p")
    (p.root / ".git" / "hooks" / "pre-commit").unlink()  # tests commit freely
    return p


def git(p, *args):
    return subprocess.run(["git", *args], cwd=p.root, capture_output=True, text=True,
                          check=True).stdout


def commit_all(p, msg="test: change"):
    git(p, "add", "-A")
    git(p, "commit", "-q", "--no-verify", "-m", msg)


def head(p):
    return git(p, "rev-parse", "HEAD").strip()


def read(p, rel):
    return (p.root / rel).read_bytes().decode("utf-8")


def generated(p):
    return json.loads(read(p, ".demon/generated.json"))


def run_sync(p, commit=True):
    return sync.apply(p, sync.build_plan(p), commit=commit)


def cli(p, monkeypatch, *args):
    monkeypatch.chdir(p.root)
    return CliRunner().invoke(app, ["sync", *args])


def add_extra_skill(p, name="extra"):
    _write(p.root / ".demon" / "skills" / name / "SKILL.md", SKILL.format(name=name))
    commit_all(p, f"test: add skill {name}")


def _server(name="arxiv"):
    return McpServer(name=name, command=["npx", "-y", "arx"], env=["KEY"],
                     capabilities={"literature-search": []})


def test_sync_writes_agents_skills_settings_ci_and_ownership(proj):
    assert "Shipped reviewer." in read(proj, ".claude/agents/reviewer.md")
    assert "name: claim" in read(proj, ".claude/skills/claim/SKILL.md")
    hooks = json.loads(read(proj, ".claude/settings.json"))["hooks"]
    assert {"SessionStart", "PreToolUse", "Stop"} <= set(hooks)
    assert f'@v{maxwells_demon.__version__}"' in read(proj, CI_PATH)
    gen = generated(proj)
    assert gen["toolkit_version"] == maxwells_demon.__version__
    assert gen["mcp_servers"] == []
    assert set(gen["files"]) == {
        ".claude/agents/researcher.md", ".claude/agents/reviewer.md",
        ".claude/skills/claim/SKILL.md", ".claude/skills/resume/SKILL.md", CI_PATH}
    for rel, digest in gen["files"].items():
        assert hashlib.sha256((proj.root / rel).read_bytes()).hexdigest() == digest
    # Claude Code lists skills itself: no skills line in the managed block.
    assert "Skills (load on demand)" not in read(proj, "AGENTS.md")
    assert not (proj.root / ".mcp.json").exists()


def test_skills_line_only_for_generic_harness(proj):
    _set_harnesses(proj, ["claude-code", "generic"])
    commit_all(proj)
    run_sync(proj)
    assert ("Skills (load on demand): .agents/skills/<name>/SKILL.md — claim, resume"
            in read(proj, "AGENTS.md"))


def test_sync_commit_has_trailer_and_only_generated_paths(proj):
    add_extra_skill(proj)
    _write(proj.root / "notes.txt", "untracked user file\n")
    with (proj.root / "PLAN.md").open("a", encoding="utf-8") as f:
        f.write("dirty but not ours\n")
    h = run_sync(proj)
    assert h == head(proj)
    msg = git(proj, "log", "-1", "--format=%B")
    assert msg.startswith("chore: demon sync") and f"Demon-Sync: {maxwells_demon.__version__}" in msg
    files = set(git(proj, "show", "--name-only", "--format=", "HEAD").split())
    assert files == {".claude/skills/extra/SKILL.md", ".demon/generated.json"}
    status = git(proj, "status", "--porcelain")
    assert " M PLAN.md" in status and "?? notes.txt" in status


def test_second_sync_is_noop(proj):
    before = head(proj)
    assert run_sync(proj) is None
    assert head(proj) == before
    add_extra_skill(proj)
    assert run_sync(proj) is not None
    after = head(proj)
    assert run_sync(proj) is None
    assert head(proj) == after
    assert git(proj, "status", "--porcelain") == ""


def test_user_agent_never_overwritten(proj):
    gen = generated(proj)
    del gen["files"][".claude/agents/reviewer.md"]
    _write(proj.root / ".demon/generated.json", json.dumps(gen))
    _write(proj.root / ".claude/agents/reviewer.md", "my own reviewer\n")
    commit_all(proj)
    plan = sync.build_plan(proj)
    assert (".claude/agents/reviewer.md", "exists and was not generated by demon") in plan.skipped
    assert ".claude/agents/reviewer.md" not in plan.write
    sync.apply(proj, plan)
    assert read(proj, ".claude/agents/reviewer.md") == "my own reviewer\n"
    assert ".claude/agents/reviewer.md" not in generated(proj)["files"]


def test_edited_generated_file_restored_and_in_diff(proj):
    original = read(proj, ".claude/agents/reviewer.md")
    _write(proj.root / ".claude/agents/reviewer.md", original + "hand edit\n")
    commit_all(proj)
    plan = sync.build_plan(proj)
    diff = plan.diff(proj)
    assert ".claude/agents/reviewer.md" in diff and "-hand edit" in diff
    sync.apply(proj, plan)
    assert read(proj, ".claude/agents/reviewer.md") == original


def test_user_settings_and_servers_survive(proj):
    user_hook = {"matcher": "Bash", "hooks": [{"type": "command", "command": "echo hi"}]}
    settings = {"model": "opus", "hooks": {"PreToolUse": [user_hook]}}
    _write(proj.root / ".claude/settings.json", json.dumps(settings))
    _write(proj.root / ".mcp.json", json.dumps({"mcpServers": {"mine": {"command": "x"}}}))
    add_server(proj, _server())
    commit_all(proj)
    run_sync(proj)
    s = json.loads(read(proj, ".claude/settings.json"))
    assert s["model"] == "opus"
    assert s["hooks"]["PreToolUse"][0] == user_hook
    assert any(h["command"] == "demon hook pre-tool-use"
               for g in s["hooks"]["PreToolUse"] for h in g["hooks"])
    servers = json.loads(read(proj, ".mcp.json"))["mcpServers"]
    assert set(servers) == {"mine", "arxiv"}
    assert generated(proj)["mcp_servers"] == ["arxiv"]
    assert "mcp__arxiv__*" not in read(proj, ".claude/agents/reviewer.md")  # no such capability
    save_mcp(proj, load_mcp(proj).model_copy(update={"servers": []}))
    commit_all(proj)
    run_sync(proj)
    assert json.loads(read(proj, ".mcp.json"))["mcpServers"] == {"mine": {"command": "x"}}
    assert generated(proj)["mcp_servers"] == []
    assert json.loads(read(proj, ".claude/settings.json"))["model"] == "opus"


def test_invalid_settings_json_stops_before_writing(proj, monkeypatch):
    _write(proj.root / ".claude/settings.json", "{bad")
    add_extra_skill(proj)
    with pytest.raises(sync.SyncError, match=r"\.claude/settings\.json"):
        sync.build_plan(proj)
    before = head(proj)
    r = cli(proj, monkeypatch)
    assert r.exit_code == 1 and "error:" in r.output and ".claude/settings.json" in r.output
    assert not (proj.root / ".claude/skills/extra").exists()
    assert head(proj) == before
    assert git(proj, "status", "--porcelain") == ""


def test_invalid_mcp_json_names_the_file(proj):
    _write(proj.root / ".mcp.json", "[]")
    commit_all(proj)
    with pytest.raises(sync.SyncError, match=r"\.mcp\.json"):
        sync.build_plan(proj)


def test_bad_mcp_yaml_names_the_file(proj):
    _write(proj.root / ".demon/mcp.yaml", "servers:\n  - name: BAD\n")
    commit_all(proj)
    with pytest.raises(sync.SyncError, match=r"^\.demon/mcp\.yaml: "):
        sync.build_plan(proj)


def test_removed_skill_is_deleted(proj):
    add_extra_skill(proj)
    run_sync(proj)
    shutil.rmtree(proj.root / ".demon/skills/extra")
    commit_all(proj)
    plan = sync.build_plan(proj)
    assert plan.delete == [".claude/skills/extra/SKILL.md"]
    assert "deleted: .claude/skills/extra/SKILL.md" in plan.diff(proj)
    sync.apply(proj, plan)
    assert not (proj.root / ".claude/skills/extra/SKILL.md").exists()
    assert ".claude/skills/extra/SKILL.md" not in generated(proj)["files"]
    assert ".claude/skills/extra/SKILL.md" in git(proj, "show", "--name-only", "--format=", "HEAD")
    assert git(proj, "status", "--porcelain") == ""


def test_removed_but_edited_file_left_in_place(proj):
    add_extra_skill(proj)
    run_sync(proj)
    _write(proj.root / ".claude/skills/extra/SKILL.md", "mine now\n")
    shutil.rmtree(proj.root / ".demon/skills/extra")
    commit_all(proj)
    plan = sync.build_plan(proj)
    assert (".claude/skills/extra/SKILL.md", "modified since generated; left in place") in plan.skipped
    assert plan.delete == []
    sync.apply(proj, plan)
    assert read(proj, ".claude/skills/extra/SKILL.md") == "mine now\n"
    assert ".claude/skills/extra/SKILL.md" not in generated(proj)["files"]


def test_project_override_wins(proj):
    _write(proj.root / ".demon/agents/reviewer.md",
           AGENT.format(name="reviewer", body="Project-specific reviewer body."))
    commit_all(proj)
    run_sync(proj)
    text = read(proj, ".claude/agents/reviewer.md")
    assert "Project-specific reviewer body." in text and "Shipped reviewer." not in text


def test_agents_md_user_text_untouched(proj):
    _with_generic(proj)  # the generic harness lists skills in the block
    text = read(proj, "AGENTS.md")
    text = "Above — π\n" + text + "\nBelow the block, user text.\n"
    _write(proj.root / "AGENTS.md", text)
    add_extra_skill(proj)
    run_sync(proj)
    new = read(proj, "AGENTS.md")
    assert "extra" in new
    assert new[:new.index(START)] == text[:text.index(START)]
    assert new[new.index(END):] == text[text.index(END):]


def test_missing_markers_is_error_not_guess(proj):
    text = read(proj, "AGENTS.md").replace(END, "")
    _write(proj.root / "AGENTS.md", text)
    commit_all(proj)
    with pytest.raises(sync.SyncError, match="marker"):
        sync.build_plan(proj)
    assert read(proj, "AGENTS.md") == text


def test_missing_agents_md_recreated(proj):
    (proj.root / "AGENTS.md").unlink()
    commit_all(proj)
    run_sync(proj)
    text = read(proj, "AGENTS.md")
    assert text.startswith("# p\n") and START in text and "Do the work yourself" in text


def test_older_demon_refuses_sync(proj, monkeypatch):
    cfg = proj.root / ".demon/config.yaml"
    data = read_yaml(cfg)
    data["toolkit_version"] = "9.0.0"
    write_yaml(cfg, data)
    commit_all(proj)
    proj.config.toolkit_version = "9.0.0"
    with pytest.raises(VersionError):
        sync.build_plan(proj)
    r = cli(proj, monkeypatch)
    assert r.exit_code == 1 and "error:" in r.output and "older" in r.output


def test_newer_demon_sync_refuses_and_names_migrate(proj, monkeypatch):
    monkeypatch.setattr(maxwells_demon, "__version__", "99.0.0")
    before, cfg = head(proj), read(proj, ".demon/config.yaml")
    with pytest.raises(sync.SyncError, match="demon migrate"):
        run_sync(proj)
    r = cli(proj, monkeypatch)
    assert r.exit_code == 1 and "demon migrate" in r.output
    assert head(proj) == before and read(proj, ".demon/config.yaml") == cfg
    assert git(proj, "status", "--porcelain") == ""


def test_sync_refuses_with_pending_migration(proj):
    from maxwells_demon import migrations
    proj.config.layout = migrations.latest() - 1
    with pytest.raises(sync.SyncError, match="demon migrate"):
        sync.build_plan(proj)


def test_dirty_target_refused_unless_no_commit(proj):
    original = read(proj, ".claude/agents/reviewer.md")
    _write(proj.root / ".claude/agents/reviewer.md", "uncommitted edit\n")
    before = head(proj)
    with pytest.raises(sync.SyncError, match=r"\.claude/agents/reviewer\.md"):
        run_sync(proj)
    assert read(proj, ".claude/agents/reviewer.md") == "uncommitted edit\n"
    assert run_sync(proj, commit=False) is None
    assert read(proj, ".claude/agents/reviewer.md") == original
    assert head(proj) == before


def test_no_commit_cli_writes_without_committing(proj, monkeypatch):
    add_extra_skill(proj)
    before = head(proj)
    r = cli(proj, monkeypatch, "--no-commit")
    assert r.exit_code == 0, r.output
    assert (proj.root / ".claude/skills/extra/SKILL.md").is_file()
    assert head(proj) == before


def test_dry_run_writes_nothing(proj, monkeypatch):
    add_extra_skill(proj)
    before = head(proj)
    r = cli(proj, monkeypatch, "--dry-run")
    assert r.exit_code == 0, r.output
    assert "new: .claude/skills/extra/SKILL.md" in r.output
    assert not (proj.root / ".claude/skills/extra").exists()
    assert head(proj) == before and git(proj, "status", "--porcelain") == ""


def test_cli_sync_reports(proj, monkeypatch):
    r = cli(proj, monkeypatch)
    assert r.exit_code == 0 and "already in sync" in r.output
    add_extra_skill(proj)
    r = cli(proj, monkeypatch)
    assert r.exit_code == 0, r.output
    assert "new: .claude/skills/extra/SKILL.md" in r.output
    assert f"synced ({head(proj)[:7]})" in r.output


def test_generic_harness_writes_agents_dir_and_prints_notes(proj, monkeypatch):
    cfg = proj.root / ".demon/config.yaml"
    data = read_yaml(cfg)
    data["harnesses"] = ["generic"]
    write_yaml(cfg, data)
    add_server(proj, _server())
    commit_all(proj)
    r = cli(proj, monkeypatch)
    assert r.exit_code == 0, r.output
    assert (proj.root / ".agents/skills/role-reviewer/SKILL.md").is_file()
    assert (proj.root / ".agents/skills/claim/SKILL.md").is_file()
    assert not (proj.root / ".claude/agents/reviewer.md").exists()
    assert "note: arxiv: configure by hand: npx -y arx; env KEY; capabilities literature-search" in r.output
    assert ".agents/skills/<name>/SKILL.md" in read(proj, "AGENTS.md")
    assert not (proj.root / ".mcp.json").exists()
    assert git(proj, "status", "--porcelain") == ""


def _sync_findings(p):
    return [f for f in run_checks(p, fast=True) if f.rule == "sync-current"]


def test_sync_current_flags_hand_edit(proj):
    assert _sync_findings(proj) == []
    _write(proj.root / ".claude/agents/reviewer.md", "hand edit\n")
    (f,) = _sync_findings(proj)
    assert (f.level, f.path, f.message) == ("error", ".claude/agents/reviewer.md",
                                            "run demon sync")


def test_sync_current_errors_on_sync_error(proj):
    _write(proj.root / ".claude/settings.json", "{bad")
    (f,) = _sync_findings(proj)
    assert f.level == "error" and ".claude/settings.json" in f.message
    assert f.path == ".claude/settings.json"


def test_sync_current_error_without_named_file_points_at_generated_json(proj):
    _write(proj.root / ".demon/generated.json", "[]")
    (f,) = _sync_findings(proj)
    assert f.level == "error" and f.path == ".demon/generated.json"


def _set_harnesses(p, names):
    cfg = p.root / ".demon/config.yaml"
    data = read_yaml(cfg)
    data["harnesses"] = names
    write_yaml(cfg, data)
    p.config.harnesses = names


def _deny(*a, **k):
    raise PermissionError("simulated: permission denied")


def test_failed_delete_is_completed_by_rerun(proj, monkeypatch):
    add_extra_skill(proj, "extra")
    run_sync(proj)
    shutil.rmtree(proj.root / ".demon/skills/extra")
    add_extra_skill(proj, "more")
    real = sync._remove
    monkeypatch.setattr(sync, "_remove", _deny)
    before = head(proj)
    r = cli(proj, monkeypatch)
    assert r.exit_code == 1, r.output
    assert "error:" in r.output and "permission denied" in r.output
    assert "Traceback" not in r.output
    assert head(proj) == before
    assert _journal(proj).exists()
    monkeypatch.setattr(sync, "_remove", real)
    r = cli(proj, monkeypatch)
    assert r.exit_code == 0 and "synced (" in r.output, r.output
    assert git(proj, "status", "--porcelain") == ""
    assert not _journal(proj).exists()
    assert not (proj.root / ".claude/skills/extra").exists()
    assert (proj.root / ".claude/skills/more/SKILL.md").is_file()
    files = generated(proj)["files"]
    assert ".claude/skills/more/SKILL.md" in files and ".claude/skills/extra/SKILL.md" not in files


def test_failed_commit_is_completed_by_rerun(proj, monkeypatch):
    from maxwells_demon.gitutil import GitError
    add_extra_skill(proj)
    real = sync.gitutil.commit

    def boom(*a, **k):
        raise GitError("simulated commit failure")

    monkeypatch.setattr(sync.gitutil, "commit", boom)
    with pytest.raises(GitError):
        run_sync(proj)
    monkeypatch.setattr(sync.gitutil, "commit", real)
    assert sync.build_plan(proj).write == {}
    assert run_sync(proj) is not None
    assert git(proj, "status", "--porcelain") == ""
    assert ".claude/skills/extra/SKILL.md" in git(proj, "show", "--name-only", "--format=", "HEAD")


def _make_wip(p):
    agents = p.root / "AGENTS.md"
    agents.write_text(agents.read_text(encoding="utf-8").replace(
        "Not set up yet: follow setup.md of the demon skill.", "WIP: muon g-2."), encoding="utf-8")
    cfg = p.root / ".demon/config.yaml"
    cfg.write_text(cfg.read_text(encoding="utf-8") + "# wip note\n", encoding="utf-8")


def _journal(p):
    rel = git(p, "rev-parse", "--git-path", "demon-sync-pending").strip()
    return p.root / rel


def test_unrelated_wip_is_never_swept_into_sync_commit(proj):
    _write(proj.root / ".demon/agents/reviewer.md",
           AGENT.format(name="reviewer", body="Project reviewer."))
    commit_all(proj)
    _make_wip(proj)
    assert run_sync(proj) is not None
    files = set(git(proj, "show", "--name-only", "--format=", "HEAD").split())
    assert files == {".claude/agents/reviewer.md", ".demon/generated.json"}
    status = git(proj, "status", "--porcelain")
    assert " M AGENTS.md" in status and " M .demon/config.yaml" in status
    assert run_sync(proj) is None  # nothing to do: WIP still not committed
    assert " M AGENTS.md" in git(proj, "status", "--porcelain")
    assert not _journal(proj).exists()


def test_journal_cleared_under_no_commit(proj):
    add_extra_skill(proj)
    assert run_sync(proj, commit=False) is None
    assert not _journal(proj).exists()


def test_cli_sync_git_error_is_clean(proj, monkeypatch):
    from maxwells_demon.gitutil import GitError
    add_extra_skill(proj)

    def boom(*a, **k):
        raise GitError("simulated git failure")

    monkeypatch.setattr(sync.gitutil, "commit", boom)
    r = cli(proj, monkeypatch)
    assert r.exit_code == 1 and "error:" in r.output and "simulated git failure" in r.output
    assert "Traceback" not in r.output
    assert _journal(proj).exists()


def test_demon_created_settings_deleted_when_harness_dropped(proj):
    _set_harnesses(proj, ["generic"])
    commit_all(proj)
    plan = sync.build_plan(proj)
    assert ".claude/settings.json" in plan.delete
    sync.apply(proj, plan)
    assert not (proj.root / ".claude/settings.json").exists()
    assert git(proj, "status", "--porcelain") == ""


def test_writes_are_atomic(proj, monkeypatch):
    import os
    add_extra_skill(proj)
    original = read(proj, "AGENTS.md")

    def fail_replace(src, dst):
        raise OSError("simulated replace failure")

    monkeypatch.setattr(os, "replace", fail_replace)
    with pytest.raises(OSError):
        run_sync(proj)
    assert read(proj, "AGENTS.md") == original
    assert not (proj.root / ".claude/skills/extra/SKILL.md").exists()
    assert not [p for p in proj.root.rglob("*.demon-tmp*")]


def test_semantically_equal_json_is_left_alone(proj):
    add_server(proj, _server())
    commit_all(proj)
    run_sync(proj)
    for rel in (".claude/settings.json", ".mcp.json"):
        data = json.loads(read(proj, rel))
        data["note"] = "café"
        _write(proj.root / rel, json.dumps(data, indent=4, ensure_ascii=True))
    commit_all(proj)
    before = {rel: read(proj, rel) for rel in (".claude/settings.json", ".mcp.json")}
    plan = sync.build_plan(proj)
    assert ".claude/settings.json" not in plan.write and ".mcp.json" not in plan.write
    assert _sync_findings(proj) == []
    assert run_sync(proj) is None
    assert {rel: read(proj, rel) for rel in before} == before


def test_dropped_harness_strips_demon_hooks_and_servers(proj):
    user_hook = {"matcher": "Bash", "hooks": [{"type": "command", "command": "echo hi"}]}
    _write(proj.root / ".claude/settings.json",
           json.dumps({"model": "opus", "hooks": {"PreToolUse": [user_hook]}}))
    _write(proj.root / ".mcp.json", json.dumps({"mcpServers": {"mine": {"command": "x"}}}))
    add_server(proj, _server())
    commit_all(proj)
    run_sync(proj)
    _set_harnesses(proj, ["generic"])
    commit_all(proj)
    run_sync(proj)
    s = json.loads(read(proj, ".claude/settings.json"))
    assert s == {"model": "opus", "hooks": {"PreToolUse": [user_hook]}}
    assert json.loads(read(proj, ".mcp.json"))["mcpServers"] == {"mine": {"command": "x"}}
    assert generated(proj)["mcp_servers"] == ["arxiv"]
    assert git(proj, "status", "--porcelain") == ""
    _set_harnesses(proj, ["claude-code"])
    commit_all(proj)
    run_sync(proj)
    assert set(json.loads(read(proj, ".mcp.json"))["mcpServers"]) == {"mine", "arxiv"}
    assert "demon hook stop" in read(proj, ".claude/settings.json")


def test_reenabled_harness_reports_user_edit_left_in_place(proj):
    _write(proj.root / ".claude/agents/reviewer.md", "my edit\n")
    _set_harnesses(proj, ["generic"])
    commit_all(proj)
    plan = sync.build_plan(proj)
    assert (".claude/agents/reviewer.md", "modified since generated; left in place") in plan.skipped
    sync.apply(proj, plan)
    _set_harnesses(proj, ["claude-code"])
    commit_all(proj)
    plan = sync.build_plan(proj)
    assert (".claude/agents/reviewer.md", "left in place when harness was dropped") in plan.skipped
    sync.apply(proj, plan)
    assert read(proj, ".claude/agents/reviewer.md") == "my edit\n"


def test_sync_current_silent_on_version_mismatch(proj, monkeypatch):
    _write(proj.root / ".claude/agents/reviewer.md", "hand edit\n")
    monkeypatch.setattr(maxwells_demon, "__version__", "99.0.0")
    assert _sync_findings(proj) == []


def test_never_synced_project_warns_once(proj):
    (proj.root / ".demon/generated.json").unlink()
    shutil.rmtree(proj.root / ".claude")
    (f,) = _sync_findings(proj)
    assert f.level == "warning"
    assert f.message == "harness files were never generated; run demon sync"


def test_git_hook_reinstalled_and_chained(proj):
    hooks = proj.root / ".git" / "hooks"
    assert not (hooks / "pre-commit").exists()
    assert run_sync(proj) is None
    assert HOOK_MARKER in (hooks / "pre-commit").read_text()
    (hooks / "pre-commit").write_text("#!/bin/sh\necho foreign\n")
    run_sync(proj)
    assert (hooks / "pre-commit.local").read_text() == "#!/bin/sh\necho foreign\n"
    assert HOOK_MARKER in (hooks / "pre-commit").read_text()


def _with_generic(p):
    _set_harnesses(p, ["claude-code", "generic"])
    commit_all(p)
    run_sync(p)


def _fail_commit_once(p, monkeypatch):
    """Run a sync whose commit fails, as if the process died after writing."""
    from maxwells_demon.gitutil import GitError
    real = sync.gitutil.commit

    def boom(*a, **k):
        raise GitError("simulated crash before commit")

    monkeypatch.setattr(sync.gitutil, "commit", boom)
    with pytest.raises(GitError):
        run_sync(p)
    monkeypatch.setattr(sync.gitutil, "commit", real)


def test_journal_records_path_and_hash(proj, monkeypatch):
    _with_generic(proj)  # so a new skill also rewrites the AGENTS.md block
    add_extra_skill(proj)
    _fail_commit_once(proj, monkeypatch)
    lines = _journal(proj).read_text(encoding="utf-8").splitlines()
    entries = dict(ln.split("\t") for ln in lines)
    rel = ".claude/skills/extra/SKILL.md"
    assert entries[rel] == hashlib.sha256((proj.root / rel).read_bytes()).hexdigest()
    assert entries["AGENTS.md"] == hashlib.sha256(
        (proj.root / "AGENTS.md").read_bytes()).hexdigest()


def test_journal_records_tombstone_for_deletion(proj, monkeypatch):
    add_extra_skill(proj)
    run_sync(proj)
    shutil.rmtree(proj.root / ".demon/skills/extra")
    commit_all(proj)
    _fail_commit_once(proj, monkeypatch)
    entries = dict(ln.split("\t") for ln in
                   _journal(proj).read_text(encoding="utf-8").splitlines())
    assert entries[".claude/skills/extra/SKILL.md"] == "-"
    assert run_sync(proj) is not None  # still absent: the deletion is committed
    assert git(proj, "status", "--porcelain") == ""


def test_crash_then_user_edit_of_leftover_refuses(proj, monkeypatch):
    _with_generic(proj)  # so a new skill also rewrites the AGENTS.md block
    add_extra_skill(proj)
    _fail_commit_once(proj, monkeypatch)
    with (proj.root / "AGENTS.md").open("a", encoding="utf-8") as f:
        f.write("user WIP\n")
    before = head(proj)
    r = cli(proj, monkeypatch)
    assert r.exit_code == 1, r.output
    assert "uncommitted changes in files sync would rewrite: AGENTS.md" in r.output
    assert head(proj) == before
    assert "user WIP" in read(proj, "AGENTS.md")


def test_leftover_still_matching_is_committed(proj, monkeypatch):
    _with_generic(proj)  # so a new skill also rewrites the AGENTS.md block
    add_extra_skill(proj)
    _fail_commit_once(proj, monkeypatch)
    assert run_sync(proj) is not None
    files = set(git(proj, "show", "--name-only", "--format=", "HEAD").split())
    assert "AGENTS.md" in files and ".claude/skills/extra/SKILL.md" in files
    assert git(proj, "status", "--porcelain") == ""


def test_help_says_no_commit_leaves_committing_to_you():
    # CI sets GITHUB_ACTIONS/FORCE_COLOR, which makes Typer colour the help; strip the codes.
    r = CliRunner().invoke(app, ["sync", "--help"], terminal_width=200)
    text = " ".join(re.sub(r"\x1b\[[0-9;]*m", "", r.output).split())
    assert "--no-commit" in text
    assert "committing is left to you" in text and "failed sync left" in text


GOOGLE = ["claude-code", "gemini-cli", "antigravity"]


def test_google_harnesses_sync_merge_and_drop(proj):
    add_server(proj, _server("arxiv"))
    _write(proj.root / ".gemini/settings.json", json.dumps({"theme": "dark"}))
    _write(proj.root / ".agents/mcp_config.json",
           json.dumps({"mcpServers": {"mine": {"command": "m"}}}))
    _set_harnesses(proj, GOOGLE)
    commit_all(proj)
    run_sync(proj)
    files = generated(proj)["files"]
    for rel in (".gemini/skills/claim/SKILL.md", ".gemini/skills/role-reviewer/SKILL.md",
                ".agents/skills/claim/SKILL.md", ".agents/skills/role-reviewer/SKILL.md"):
        assert rel in files and (proj.root / rel).is_file()
    gem = json.loads(read(proj, ".gemini/settings.json"))
    assert gem["theme"] == "dark" and "arxiv" in gem["mcpServers"]
    assert "AGENTS.md" in gem["context"]["fileName"]
    ag = json.loads(read(proj, ".agents/mcp_config.json"))
    assert ag["mcpServers"] == {"mine": {"command": "m"}}  # arxiv needs env: notes only
    assert ".gemini/settings.json" not in files and ".agents/mcp_config.json" not in files
    assert generated(proj)["mcp_servers"] == ["arxiv"]
    assert git(proj, "status", "--porcelain") == ""
    _set_harnesses(proj, ["claude-code"])
    commit_all(proj)
    run_sync(proj)
    assert not (proj.root / ".gemini/skills").exists()
    assert not (proj.root / ".agents/skills").exists()
    assert (proj.root / ".claude/skills/claim/SKILL.md").is_file()
    gem = json.loads(read(proj, ".gemini/settings.json"))
    assert gem["theme"] == "dark" and "arxiv" not in gem.get("mcpServers", {})
    assert json.loads(read(proj, ".agents/mcp_config.json"))["mcpServers"] == {
        "mine": {"command": "m"}}


def test_gemini_settings_created_by_demon_keeps_only_filename_when_dropped(proj):
    _set_harnesses(proj, ["claude-code", "gemini-cli"])
    commit_all(proj)
    run_sync(proj)
    assert (proj.root / ".gemini/settings.json").is_file()
    _set_harnesses(proj, ["claude-code"])
    commit_all(proj)
    run_sync(proj)
    assert json.loads(read(proj, ".gemini/settings.json")).get("mcpServers", {}) == {}


def test_opencode_and_pi_sync_merge_and_drop(proj):
    add_server(proj, _server("arxiv"))
    _write(proj.root / "opencode.json", json.dumps({"theme": "dark"}))
    _write(proj.root / ".pi/mcp.json", json.dumps({"mcpServers": {"mine": {"command": "m"}}}))
    _set_harnesses(proj, ["claude-code", "opencode", "pi"])
    commit_all(proj)
    plan = sync.build_plan(proj)
    assert any("trust this project" in n for n in plan.notes)
    run_sync(proj)
    files = generated(proj)["files"]
    for rel in (".opencode/skills/claim/SKILL.md", ".opencode/skills/role-reviewer/SKILL.md",
                ".pi/skills/claim/SKILL.md", ".pi/skills/role-reviewer/SKILL.md"):
        assert rel in files and (proj.root / rel).is_file()
    oc = json.loads(read(proj, "opencode.json"))
    assert oc["theme"] == "dark" and oc["$schema"] == "https://opencode.ai/config.json"
    assert oc["mcp"]["servers"]["arxiv"]["environment"] == {"KEY": "{env:KEY}"}
    p_ = json.loads(read(proj, ".pi/mcp.json"))
    assert set(p_["mcpServers"]) == {"mine", "arxiv"}
    assert "opencode.json" not in files and ".pi/mcp.json" not in files
    assert generated(proj)["mcp_servers"] == ["arxiv"]
    assert git(proj, "status", "--porcelain") == ""
    _set_harnesses(proj, ["claude-code"])
    commit_all(proj)
    run_sync(proj)
    assert not (proj.root / ".opencode/skills").exists()
    assert not (proj.root / ".pi/skills").exists()
    assert json.loads(read(proj, "opencode.json")) == {
        "$schema": "https://opencode.ai/config.json", "theme": "dark"}
    assert json.loads(read(proj, ".pi/mcp.json")) == {"mcpServers": {"mine": {"command": "m"}}}


def test_opencode_pi_files_created_by_demon_are_removed_when_dropped(proj):
    add_server(proj, _server("arxiv"))
    _set_harnesses(proj, ["claude-code", "opencode", "pi"])
    commit_all(proj)
    run_sync(proj)
    assert (proj.root / "opencode.json").is_file() and (proj.root / ".pi/mcp.json").is_file()
    _set_harnesses(proj, ["claude-code"])
    commit_all(proj)
    run_sync(proj)
    assert not (proj.root / "opencode.json").exists()
    assert not (proj.root / ".pi/mcp.json").exists()


def test_opencode_v1_and_jsonc_fall_back_to_notes(proj):
    add_server(proj, _server("arxiv"))
    v1 = json.dumps({"mcp": {"old": {"type": "local", "command": ["o"]}}})
    _write(proj.root / "opencode.json", v1)
    _set_harnesses(proj, ["claude-code", "opencode"])
    commit_all(proj)
    plan = sync.build_plan(proj)
    assert any("arxiv" in n and "V1" in n for n in plan.notes)
    run_sync(proj)
    assert json.loads(read(proj, "opencode.json")) == json.loads(v1)
    (proj.root / "opencode.json").unlink()
    _write(proj.root / "opencode.jsonc", "// c\n{}\n")
    commit_all(proj)
    plan = sync.build_plan(proj)
    assert any("opencode.jsonc" in n and "arxiv" in n for n in plan.notes)
    run_sync(proj)
    assert not (proj.root / "opencode.json").exists()
    assert read(proj, "opencode.jsonc") == "// c\n{}\n"
