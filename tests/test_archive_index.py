from typer.testing import CliRunner

from maxwells_demon import archive
from maxwells_demon.archive import Reason
from maxwells_demon.checks import run_checks
from maxwells_demon.cli import app
from maxwells_demon.index import HEADER, render_archive_index, write_archive_index


def _put(project, rel: str, text: str = "x\n") -> None:
    p = project.root / "archive" / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")


def _gen(project):
    return [f for f in run_checks(project) if f.rule == "generated-current"]


def test_reasons_roundtrip_and_order(project):
    assert archive.REASONS == "archive/reasons.yaml"
    assert archive.load(project) == []
    a = Reason("old/**", "outdated/", "stale", "2026-12-09")
    b = Reason("CLAUDE.md", "CLAUDE.md", "demon writes its own", "2026-12-09")
    archive.record(project, [a])
    archive.record(project, [b])
    assert archive.load(project) == [a, b]


def test_reason_rows_count_files(project):
    for n in ("a.md", "b.md", "sub/c.md"):
        _put(project, "old/" + n)
    _put(project, "CLAUDE.md")
    archive.record(project, [Reason("old/**", "outdated/", "already stale | marked", "2026-12-09"),
                             Reason("CLAUDE.md", "CLAUDE.md", "demon writes its own",
                                    "2026-12-09")])
    text = render_archive_index(project)
    assert text.startswith(HEADER + "\n\n| path | files | from | reason | date |")
    assert "| old/** | 3 | outdated/ | already stale \\| marked | 2026-12-09 |" in text
    assert "| CLAUDE.md | 1 | CLAUDE.md | demon writes its own | 2026-12-09 |" in text
    assert "(unlisted)" not in text


def test_unlisted_row(project):
    _put(project, "listed/a.md")
    _put(project, "stray.md")
    _put(project, "stray2.md")
    archive.record(project, [Reason("listed/**", "x", "why", "2026-12-09")])
    assert "| (unlisted) | 2 | | no reason recorded | |" in render_archive_index(project)
    _put(project, "INDEX.md")  # bookkeeping files never count
    assert "| (unlisted) | 2 |" in render_archive_index(project)


def test_empty_archive_needs_no_index(project):
    assert not (project.root / "archive" / "INDEX.md").exists()
    assert _gen(project) == []
    assert "(unlisted)" not in render_archive_index(project)


def test_stale_archive_index_is_error(project):
    _put(project, "a.md")
    write_archive_index(project)
    assert _gen(project) == []
    _put(project, "b.md")
    f = _gen(project)
    assert [(x.level, x.path, x.message) for x in f] == [
        ("error", "archive/INDEX.md", "run demon index")]


def test_missing_archive_index_warns(project):
    _put(project, "a.md")
    f = _gen(project)
    assert [(x.level, x.path, x.message) for x in f] == [
        ("warning", "archive/INDEX.md", "run demon index")]


def test_cli_index_writes_archive_index(project, monkeypatch):
    _put(project, "a.md")
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, ["index"])
    assert r.exit_code == 0, r.output
    assert (project.root / "archive" / "INDEX.md").is_file()
    assert _gen(project) == []


def test_fresh_project_still_clean(project):
    assert run_checks(project) == []


def test_ignored_files_do_not_count(project):
    (project.root / ".gitignore").write_text(".DS_Store\n__pycache__/\n", encoding="utf-8")
    _put(project, "a.md")
    write_archive_index(project)
    _put(project, ".DS_Store")
    _put(project, "pkg/__pycache__/x.pyc")
    assert "(unlisted) | 1 |" in render_archive_index(project)
    assert _gen(project) == []


def test_bookkeeping_only_at_top_level(project):
    _put(project, "INDEX.md")
    _put(project, "reasons.yaml", "reasons: []\n")
    _put(project, "sub/INDEX.md")
    _put(project, "sub/.gitkeep")
    assert "(unlisted) | 1 |" in render_archive_index(project)


def test_cli_prints_relative_paths_and_skips_empty_archive(project, monkeypatch):
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, ["index"])
    assert r.exit_code == 0, r.output
    assert "wrote claims/INDEX.md" in r.output
    assert "wrote library/REGISTRY.md" in r.output
    assert "archive/INDEX.md" not in r.output
    assert not (project.root / "archive" / "INDEX.md").exists()
    _put(project, "a.md")
    r = CliRunner().invoke(app, ["index"])
    assert "wrote archive/INDEX.md" in r.output
