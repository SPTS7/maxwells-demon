from typer.testing import CliRunner

from maxwells_demon.aliases import alias_map, norm, resolve
from maxwells_demon.checks import run_checks
from maxwells_demon.cli import app
from maxwells_demon.frontmatter import read_md, write_md
from maxwells_demon.managed import END, START
from maxwells_demon.new import new_claim


def _claim(project, statement, aliases):
    p = new_claim(project, statement)
    meta, body = read_md(p)
    meta = dict(meta)
    meta["aliases"] = aliases
    write_md(p, meta, body)
    return p.stem


def _rule(project, rule):
    return [f for f in run_checks(project) if f.rule == rule]


def test_resolve_alias_ignores_case_and_spacing(project):
    cid = _claim(project, "a", ["ledger 4.2"])
    assert resolve(project, "Ledger  4.2") == cid
    assert alias_map(project) == {"ledger 4.2": [cid]}
    assert norm("  A \t b ") == "a b"


def test_resolve_unknown_is_none(project):
    _claim(project, "a", ["x"])
    assert resolve(project, "nope") is None


def test_real_id_resolves_to_itself(project):
    cid = _claim(project, "a", [])
    assert resolve(project, cid) == cid


def test_duplicate_alias_is_error(project):
    a = _claim(project, "a", ["old 1"])
    b = _claim(project, "b", ["Old  1"])
    f = _rule(project, "aliases")
    assert len(f) == 1 and f[0].level == "error"
    assert f"alias 'old 1' is on {a}, {b}" in f[0].message
    assert resolve(project, "old 1") is None


def test_alias_equal_to_other_id_is_error(project):
    a = _claim(project, "a", [])
    _claim(project, "b", [a.lower()])
    f = _rule(project, "aliases")
    assert len(f) == 1 and f[0].level == "error" and a in f[0].message


def test_cli_alias_prints_id_and_path(project, monkeypatch):
    cid = _claim(project, "a", ["ledger 4.2"])
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, ["alias", "Ledger 4.2"])
    assert r.exit_code == 0, r.output
    assert r.output.strip() == f"{cid}  claims/{cid}.md"


def test_cli_alias_unknown_exits_1(project, monkeypatch):
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, ["alias", "zzz"])
    assert r.exit_code == 1
    assert "error: no claim has the alias 'zzz'" in r.output


def test_cli_alias_ambiguous_lists_claims(project, monkeypatch):
    a = _claim(project, "a", ["o"])
    b = _claim(project, "b", ["o"])
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, ["alias", "o"])
    assert r.exit_code == 1 and a in r.output and b in r.output


def test_tool_name_in_project_agent_warns(project):
    p = project.root / ".demon" / "agents" / "x.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("use mcp__paperfinder__search and mcp__paperfinder__get\n", encoding="utf-8")
    f = _rule(project, "hardcoded-tools")
    assert len(f) == 1 and f[0].level == "warning"
    assert f[0].path == ".demon/agents/x.md"
    assert "mcp__paperfinder__search" in f[0].message and "demon mcp add" in f[0].message


def test_tool_name_in_managed_block_or_archive_ignored(project):
    agents = project.root / "AGENTS.md"
    agents.write_text(f"intro\n{START}\nmcp__zz__tool\n{END}\n", encoding="utf-8")
    old = project.root / "archive" / "agents" / "o.md"
    old.parent.mkdir(parents=True)
    old.write_text("mcp__zz__tool", encoding="utf-8")
    assert _rule(project, "hardcoded-tools") == []
    agents.write_text(f"mcp__aa__t\n{START}\n{END}\n", encoding="utf-8")
    assert len(_rule(project, "hardcoded-tools")) == 1


def test_fresh_project_has_neither_finding(project):
    assert _rule(project, "aliases") == [] and _rule(project, "hardcoded-tools") == []
