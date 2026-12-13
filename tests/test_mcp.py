import pytest
from typer.testing import CliRunner

from maxwells_demon import gitutil, mcp, resources
from maxwells_demon.checks import run_checks
from maxwells_demon.cli import app
from maxwells_demon.model.mcp import McpServer, load_mcp


def _srv(name="lit", cap="literature-search"):
    return McpServer(name=name, command=["uvx", "x"], capabilities={cap: ["search"]})


@pytest.fixture
def shipped(tmp_path, monkeypatch):
    d = tmp_path / "shipped"
    (d / "agents").mkdir(parents=True)
    (d / "skills").mkdir(parents=True)
    monkeypatch.setattr(resources, "data_dir", lambda: d)
    return d


def _agent(project, name, caps):
    d = project.root / ".demon" / "agents"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.md").write_text(
        f"---\nname: {name}\ndescription: Does things.\ntier: fast\ncapabilities: {caps}\n"
        "may_edit: []\ninputs: x\noutput: y\n---\nBody.\n", encoding="utf-8")


def _skill(project, name, cap, fallback):
    d = project.root / ".demon" / "skills" / name
    d.mkdir(parents=True)
    fb = "null" if fallback is None else repr(fallback)
    (d / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: Use when testing.\nneeds:\n  {cap}: {fb}\n---\nBody.\n",
        encoding="utf-8")


def _warns(project):
    return [f for f in run_checks(project) if f.rule == "mcp-capabilities"]


def test_presets_parse_and_have_capabilities():
    p = mcp.presets()
    assert p
    for s in p.values():
        assert s.capabilities
        assert set(s.capabilities) <= {"literature-search", "paper-fulltext"}


def test_add_custom_server_roundtrip(project):
    mcp.add_server(project, _srv())
    assert load_mcp(project).servers == [_srv()]


def test_add_duplicate_name_refused(project):
    mcp.add_server(project, _srv())
    with pytest.raises(mcp.McpError):
        mcp.add_server(project, _srv())


def test_env_value_refused_cli(project, monkeypatch):
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, ["mcp", "add", "x", "--command", "uvx x",
                                 "--capability", "literature-search", "--env", "KEY=abc"])
    assert r.exit_code == 1
    assert "never a value" in r.output
    assert not (project.root / ".demon" / "mcp.yaml").exists()


def test_cli_add_custom_and_list(project, monkeypatch):
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, ["mcp", "add", "x", "--command", "uvx x",
                                 "--capability", "literature-search:a,b", "--env", "KEY"])
    assert r.exit_code == 0, r.output
    assert "added x" in r.output and "synced" in r.output
    assert load_mcp(project).servers[0].capabilities == {"literature-search": ["a", "b"]}
    r = CliRunner().invoke(app, ["mcp", "list"])
    assert "x" in r.output and "literature-search" in r.output


def test_cli_add_preset(project, monkeypatch):
    monkeypatch.chdir(project.root)
    name = next(iter(mcp.presets()))
    r = CliRunner().invoke(app, ["mcp", "add", name])
    assert r.exit_code == 0, r.output
    assert [s.name for s in load_mcp(project).servers] == [name]


def test_cli_preset_with_env_refused(project, monkeypatch):
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, ["mcp", "add", "zotero", "--env", "ZOTERO_LOCAL"])
    assert r.exit_code == 1
    assert "--env" in r.output and "preset" in r.output
    assert not (project.root / ".demon" / "mcp.yaml").exists()


def test_cli_preset_env_hint(project, monkeypatch):
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, ["mcp", "add", "zotero"])
    assert r.exit_code == 0, r.output
    assert "ZOTERO_LOCAL" in r.output and "set" in r.output
    assert "ZOTERO_LOCAL=true" in r.output


def test_cli_add_commits_declaration_with_sync(project, monkeypatch):
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, ["mcp", "add", "arxiv"])
    assert r.exit_code == 0, r.output
    body = gitutil.git(project.root, "log", "-1", "--format=%B")
    assert "Demon-Sync:" in body
    changed = gitutil.git(project.root, "show", "--name-only", "--format=", "HEAD").split()
    assert ".demon/mcp.yaml" in changed and ".mcp.json" in changed
    assert gitutil.is_clean(project.root)


def test_cli_add_sync_error_keeps_declaration(project, monkeypatch):
    monkeypatch.chdir(project.root)
    (project.root / ".mcp.json").write_text("{not json", encoding="utf-8")
    head = gitutil.head(project.root)
    r = CliRunner().invoke(app, ["mcp", "add", "arxiv"])
    assert r.exit_code == 1
    assert ".mcp.json" in r.output and "run demon sync" in r.output
    assert [s.name for s in load_mcp(project).servers] == ["arxiv"]
    assert gitutil.head(project.root) == head
    (project.root / ".mcp.json").unlink()
    r = CliRunner().invoke(app, ["sync"])
    assert r.exit_code == 0, r.output
    assert gitutil.git(project.root, "status", "--porcelain") == ""
    assert "arxiv" in gitutil.git(project.root, "show", "HEAD:.demon/mcp.yaml")


def _git_status(project):
    import subprocess
    return subprocess.run(["git", "status", "--porcelain"], cwd=project.root,
                          capture_output=True, text=True, check=True).stdout


def test_cli_add_leaves_unrelated_wip_uncommitted(project, monkeypatch):
    monkeypatch.chdir(project.root)
    agents = project.root / "AGENTS.md"
    agents.write_text(agents.read_text(encoding="utf-8") + "\nWIP line\n", encoding="utf-8")
    cfg = project.root / ".demon/config.yaml"
    cfg.write_text(cfg.read_text(encoding="utf-8") + "# wip\n", encoding="utf-8")
    r = CliRunner().invoke(app, ["mcp", "add", "arxiv"])
    assert r.exit_code == 0, r.output
    files = gitutil.git(project.root, "show", "--name-only", "--format=", "HEAD").split()
    assert ".demon/mcp.yaml" in files
    assert "AGENTS.md" not in files and ".demon/config.yaml" not in files
    status = _git_status(project)
    assert " M AGENTS.md" in status and " M .demon/config.yaml" in status


def test_cli_add_os_and_git_errors_are_clean(project, monkeypatch):
    from maxwells_demon import sync
    monkeypatch.chdir(project.root)

    real_write = sync._write_atomic

    def deny(path, text):
        if path.name == sync.JOURNAL:
            return real_write(path, text)
        raise PermissionError("simulated: permission denied")

    monkeypatch.setattr(sync, "_write_atomic", deny)
    r = CliRunner().invoke(app, ["mcp", "add", "arxiv"])
    assert r.exit_code == 1 and "Traceback" not in r.output
    assert "stopped partway" in r.output and "run demon sync" in r.output
    monkeypatch.undo()
    monkeypatch.chdir(project.root)

    def boom(*a, **k):
        raise gitutil.GitError("simulated git failure")

    monkeypatch.setattr(sync.gitutil, "commit", boom)
    r = CliRunner().invoke(app, ["sync"])
    assert r.exit_code == 1 and "simulated git failure" in r.output
    assert "Traceback" not in r.output
    monkeypatch.undo()
    monkeypatch.chdir(project.root)
    for k in ("AUTHOR", "COMMITTER"):  # undo() dropped the fixture's identity; CI has no global one
        monkeypatch.setenv(f"GIT_{k}_NAME", "Test")
        monkeypatch.setenv(f"GIT_{k}_EMAIL", "test@example.com")
    r = CliRunner().invoke(app, ["sync"])
    assert r.exit_code == 0, r.output
    assert _git_status(project) == ""


@pytest.mark.parametrize("os_name,cmd,argv", [
    ("posix", "run 'a b' --x", ["run", "a b", "--x"]),
    ("nt", r'"C:\Program Files\srv.exe" --x', [r"C:\Program Files\srv.exe", "--x"]),
])
def test_cli_command_split_per_platform(project, monkeypatch, os_name, cmd, argv):
    from types import SimpleNamespace

    from maxwells_demon.commands import mcp as mcp_cmd
    monkeypatch.chdir(project.root)
    monkeypatch.setattr(mcp_cmd, "os", SimpleNamespace(name=os_name))
    assert mcp_cmd.split_command(cmd) == argv


def test_parse_capability_with_and_without_tools():
    assert mcp.parse_capability("literature-search:search,get") == ("literature-search",
                                                                    ["search", "get"])
    assert mcp.parse_capability("paper-fulltext") == ("paper-fulltext", [])


def test_unknown_preset_lists_names(project):
    with pytest.raises(mcp.McpError) as e:
        mcp.add_preset(project, "nope")
    for n in mcp.presets():
        assert n in str(e.value)


def test_needs_without_server_or_fallback_warns(project, shipped):
    _skill(project, "lit", "literature-search", None)
    w = _warns(project)
    assert len(w) == 1 and w[0].level == "warning"
    assert "skill lit needs a literature-search server and has no fallback; demon mcp add" in w[0].message


def test_needs_with_fallback_is_silent(project, shipped):
    _skill(project, "lit", "literature-search", "search the web")
    assert _warns(project) == []


def test_needs_with_server_is_silent(project, shipped):
    _skill(project, "lit", "literature-search", None)
    mcp.add_server(project, _srv())
    assert _warns(project) == []


def test_agent_capability_without_server_warns_unless_web(project, shipped):
    _agent(project, "scout", "[read, literature-search]")
    w = _warns(project)
    assert len(w) == 1 and "agent scout needs a literature-search server" in w[0].message
    _agent(project, "scout", "[read, web, literature-search]")
    assert _warns(project) == []


def test_cli_add_refuses_uncommitted_mcp_yaml(project, monkeypatch):
    monkeypatch.chdir(project.root)
    assert CliRunner().invoke(app, ["mcp", "add", "arxiv"]).exit_code == 0
    path = project.root / ".demon" / "mcp.yaml"
    path.write_text(path.read_text(encoding="utf-8") + "# my note\n", encoding="utf-8")
    head = gitutil.head(project.root)
    r = CliRunner().invoke(app, ["mcp", "add", "x", "--command", "uvx x",
                                 "--capability", "literature-search"])
    assert r.exit_code == 1
    assert "commit or discard your edits to .demon/mcp.yaml first" in r.output
    assert "# my note" in path.read_text(encoding="utf-8")
    assert gitutil.head(project.root) == head


def test_cli_add_refuses_untracked_mcp_yaml(project, monkeypatch):
    monkeypatch.chdir(project.root)
    mcp.add_server(project, _srv())  # written by hand, never committed
    r = CliRunner().invoke(app, ["mcp", "add", "arxiv"])
    assert r.exit_code == 1
    assert "commit or discard your edits to .demon/mcp.yaml first" in r.output


def test_cli_add_after_crash_continues(project, monkeypatch):
    """A previous add that died before its commit left mcp.yaml as demon wrote it."""
    from maxwells_demon import sync
    monkeypatch.chdir(project.root)
    real = sync.gitutil.commit

    def boom(*a, **k):
        raise gitutil.GitError("simulated crash")

    monkeypatch.setattr(sync.gitutil, "commit", boom)
    assert CliRunner().invoke(app, ["mcp", "add", "arxiv"]).exit_code == 1
    monkeypatch.setattr(sync.gitutil, "commit", real)
    r = CliRunner().invoke(app, ["mcp", "add", "x", "--command", "uvx x",
                                 "--capability", "literature-search"])
    assert r.exit_code == 0, r.output
    assert gitutil.is_clean(project.root)
    assert [s.name for s in load_mcp(project).servers] == ["arxiv", "x"]


def test_duplicate_server_names_rejected(project):
    (project.root / ".demon").mkdir(exist_ok=True)
    srv = "  - name: lit\n    command: [uvx, x]\n    capabilities: {literature-search: []}\n"
    (project.root / ".demon" / "mcp.yaml").write_text("servers:\n" + srv + srv,
                                                     encoding="utf-8")
    with pytest.raises(ValueError, match=r"\.demon/mcp\.yaml.*'lit'"):
        load_mcp(project)


def test_cli_list_reports_bad_mcp_yaml(project, monkeypatch):
    monkeypatch.chdir(project.root)
    srv = "  - name: lit\n    command: [uvx, x]\n    capabilities: {literature-search: []}\n"
    (project.root / ".demon" / "mcp.yaml").write_text("servers:\n" + srv + srv,
                                                     encoding="utf-8")
    r = CliRunner().invoke(app, ["mcp", "list"])
    assert r.exit_code == 1 and "lit" in r.output and "Traceback" not in r.output
