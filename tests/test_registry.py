from typer.testing import CliRunner

from maxwells_demon.checks import run_checks
from maxwells_demon.cli import app
from maxwells_demon.registry import render_registry, routines, unparsable, write_registry


def _lib(project, rel, text):
    p = project.root / "library" / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")
    return p


def _lib_findings(project):
    return [f for f in run_checks(project) if f.rule == "library"]


def _gen(project):
    return [f for f in run_checks(project) if f.rule == "generated-current"
            and f.path == "library/REGISTRY.md"]


def test_registry_lists_public_routines_only(project):
    _lib(project, "m.py", 'def f():\n    """Do f."""\ndef _helper():\n    pass\nclass K:\n    pass\n')
    _lib(project, "test_x.py", "def test_y():\n    pass\n")
    names = [(r.name, r.kind) for r in routines(project)]
    assert names == [("f", "function"), ("K", "class")]
    out = render_registry(project)
    assert "m.f" in out and "_helper" not in out and "test_y" not in out


def test_summary_is_first_docstring_line(project):
    _lib(project, "m.py", 'def f():\n    """First line.\n\n    More.\n    """\ndef g():\n    pass\n')
    out = render_registry(project)
    assert "| m.f | function | First line. |" in out
    assert "| m.g | function | (no docstring) |" in out


def test_stale_registry_is_error(project):
    _lib(project, "m.py", 'def f():\n    """x"""\n')
    write_registry(project)
    assert _gen(project) == []
    _lib(project, "n.py", 'def g():\n    """y"""\n')
    f = _gen(project)
    assert f and f[0].level == "error" and f[0].message == "run demon index"


def test_missing_registry_with_routines_warns(project):
    _lib(project, "m.py", 'def f():\n    """x"""\n')
    f = _gen(project)
    assert f and f[0].level == "warning"


def test_empty_library_needs_no_registry(project):
    assert _gen(project) == []


def test_undocumented_routine_warns(project):
    _lib(project, "m.py", "def f():\n    pass\n")
    msgs = [f.message for f in _lib_findings(project)]
    assert "m.f has no docstring (the registry line comes from it)" in msgs


def test_untested_routine_warns(project):
    _lib(project, "m.py", 'def f():\n    """x"""\n')
    assert any(f.message == "m.f has no test mentioning it" and f.level == "warning"
               for f in _lib_findings(project))
    (project.root / "tests" / "test_m.py").write_text("from m import f\n", encoding="utf-8")
    assert _lib_findings(project) == []


def test_syntax_error_file_is_error_not_crash(project):
    _lib(project, "bad.py", "def (:\n")
    assert unparsable(project) == ["library/bad.py"]
    f = _lib_findings(project)
    assert f and f[0].level == "error" and f[0].path == "library/bad.py"
    assert not [x for x in run_checks(project) if x.rule == "rule-crash"]


def test_cli_index_writes_registry(project, monkeypatch):
    _lib(project, "m.py", 'def f():\n    """x"""\n')
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, ["index"])
    assert r.exit_code == 0
    assert "INDEX.md" in r.output and "REGISTRY.md" in r.output
    assert (project.root / "library" / "REGISTRY.md").is_file()
