import re

import pytest

from maxwells_demon.adopt import MAPPING_FILE, report
from maxwells_demon.adopt import start as st
from messy_repo import mapping_yaml
from test_adopt_apply import _g, applied  # noqa: F401


def test_report_ok_after_canonical_apply(applied):
    messy, proj, _ = applied
    r = report.build(proj)
    assert r.ok, report.render(r)
    assert r.errors == {}
    assert "promotion" not in r.warnings  # nothing is due until a paper quotes a claim
    assert not r.unmapped and not r.missing and not r.alias_problems
    assert any("papers/paper-x" in t for t in r.todo)
    assert "AGENTS.md: write the `## This project` block (demon adopt guide, step 7)" in r.todo
    assert not any("setup-project" in t for t in r.todo)
    assert any("S-001" in t and "on-hold" in t for t in r.todo)
    assert any("pending approval" in t and "measured" in t for t in r.todo)
    text = report.render(r)
    n = r.total
    assert f"coverage: {n}/{n} files (" in text
    assert text.splitlines()[-1] == "OK"
    assert len(text.splitlines()) <= 60
    assert f"{r.by_action['move']} moved" in text and f"{r.by_action['split']} split" in text


def test_uncovered_lines_of_ledger_reported(applied):
    _, proj, _ = applied
    r = report.build(proj)
    assert r.ok
    assert r.uncovered["LEDGER.md"]
    text = report.render(r)
    assert re.search(r"LEDGER\.md: \d+ lines in \d+ ranges? stay only in archive/", text)


def test_every_mapping_alias_resolves(applied):
    messy, proj, _ = applied
    assert report.build(proj).alias_problems == []
    _g(messy.root, "rm", "-q", "claims/C-0002.md")
    r = report.build(proj)
    assert any("ledger 4.2" in p for p in r.alias_problems)
    assert not r.ok


def test_missing_destination_reported(applied):
    messy, proj, _ = applied
    _g(messy.root, "rm", "-q", "papers/paper-x/manuscript/main.tex")
    r = report.build(proj)
    assert ("paper_x/main.tex", "papers/paper-x/manuscript/main.tex") in r.missing
    assert not r.ok
    assert "papers/paper-x/manuscript/main.tex" in report.render(r)


def test_report_before_apply_shows_unmapped(messy):
    proj = st.start(messy.root)
    r = report.build(proj)
    assert not r.ok
    assert r.total == len(r.unmapped) > 0
    assert r.missing == [] and r.errors == {} and r.todo == []
    assert report.render(r).splitlines()[-1].startswith("NOT OK: ")
    (messy.root / MAPPING_FILE).write_text(mapping_yaml(messy), encoding="utf-8", newline="\n")
    r = report.build(proj)
    assert r.unmapped == [] and not r.ok
    assert r.by_action["split"] == 3 and "LEDGER.md" in r.uncovered


def test_render_caps_long_lists():
    r = report.Report(total=40, by_action={"move": 5}, unmapped=[f"f{i}.md" for i in range(25)],
                      missing=[(f"o{i}", f"n{i}") for i in range(30)],
                      uncovered={"A.md": [(1, 2), (4, 5), (7, 8), (10, 11)]},
                      todo=[f"t{i}" for i in range(15)])
    text = report.render(r)
    assert len(text.splitlines()) <= 60
    assert "… 15 more" in text and "… 20 more" in text and "… 5 more" in text
    assert "A.md: 8 lines in 4 ranges stay only in archive/ (1-2, 4-5, 7-8)" in text
    assert text.splitlines()[-1].startswith("NOT OK: ")


def test_render_shrinks_to_sixty_lines():
    r = report.Report(total=500, by_action={"move": 5},
                      unmapped=[f"f{i}" for i in range(40)],
                      missing=[(f"o{i}", f"n{i}") for i in range(40)],
                      alias_problems=[f"a{i}" for i in range(40)],
                      errors={f"e{i}": 1 for i in range(40)},
                      warnings={f"w{i}": 1 for i in range(40)},
                      uncovered={f"F{i}.md": [(1, 2)] for i in range(40)},
                      todo=[f"t{i}" for i in range(40)])
    lines = report.render(r).splitlines()
    assert len(lines) <= 60
    assert lines[-1].startswith("NOT OK: ")


def test_alias_mapped_to_two_claims_is_a_problem(applied):
    messy, proj, _ = applied
    p = messy.root / "claims" / "C-0002.md"
    p.write_text(p.read_text(encoding="utf-8").replace("ledger 4.2", "ledger 4.1"),
                 encoding="utf-8", newline="\n")
    r = report.build(proj)
    assert any("ledger 4.1" in x and "2 claims" in x for x in r.alias_problems)
    assert not r.ok


@pytest.mark.slow
def test_paper_with_title_is_not_in_todo(applied):
    messy, proj, _ = applied
    f = messy.root / "papers" / "paper-x" / "paper.yaml"
    f.write_text("slug: paper-x\ntitle: A real title\n", encoding="utf-8", newline="\n")
    assert not any("papers/paper-x" in t for t in report.build(proj).todo)
    f.write_text("- not\n- a mapping\n", encoding="utf-8", newline="\n")
    assert any("papers/paper-x" in t for t in report.build(proj).todo)
    f.write_text("title: [unclosed\n", encoding="utf-8", newline="\n")
    assert any("papers/paper-x" in t for t in report.build(proj).todo)


def test_missing_kept_file_reported(applied):
    messy, proj, _ = applied
    _g(messy.root, "rm", "-q", "pyproject.toml")
    r = report.build(proj)
    assert ("pyproject.toml", "pyproject.toml") in r.missing
    assert not r.ok


def test_ignored_files_left_at_old_paths_are_listed_not_fatal(messy):
    from maxwells_demon.adopt import apply as ap
    from test_adopt_apply import ready
    root = messy.root
    left = ["docs/research/work/2025-01-decay/__pycache__/run.cpython-312.pyc",
            "docs/theory/scratch.pyc"]
    for rel in left:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(b"\0compiled")
    (root / "src" / "toymodel" / "sim.pyc").write_bytes(b"\0kept folder")
    proj = ready(messy)
    ap.apply(proj)
    r = report.build(proj)
    assert r.ok, report.render(r)
    assert r.left_behind == ["docs/research/work/2025-01-decay/__pycache__/",
                             "docs/theory/scratch.pyc"]
    text = report.render(r)
    assert "ignored files left at old paths:" in text
    assert "  docs/theory/scratch.pyc" in text and text.splitlines()[-1] == "OK"
