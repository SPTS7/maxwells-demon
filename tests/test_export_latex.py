"""`demon export` writes a LaTeX draft to `latex/` and refuses to overwrite hand edits."""
import shutil
import subprocess
import sys

import pytest
from paperkit import approved_claim, closed_study, commit_all, l2_review, make_paper
from test_export import SCRIPT, _add_ref, _files, _manifest, _paper

from maxwells_demon import cache
from maxwells_demon.export import LATEX_README, ExportError, build_export, export_paper
from maxwells_demon.figures import make_figure

pytestmark = pytest.mark.slow


def test_latex_draft_written_and_hashed(project, tmp_path):
    rec, *_ = _paper(project)
    out = tmp_path / "o"
    export_paper(project, rec.slug, out)
    assert (out / "latex" / "main.tex").is_file()
    assert (out / "latex" / "README.md").read_text(encoding="utf-8") == LATEX_README
    files = _manifest(out)["files"]
    for rel in ("latex/main.tex", "latex/README.md"):
        assert files[rel] == cache.file_sha256(out / rel), rel
    prov = (out / "PROVENANCE.md").read_text(encoding="utf-8")
    assert "latexmk -pdf main.tex" in prov
    assert f"    {files['latex/main.tex']}  latex/main.tex" in prov.splitlines()
    main = (out / "latex" / "main.tex").read_text(encoding="utf-8")
    assert "\\includegraphics[width=\\linewidth]{figures/fig1.txt}" in main
    assert "[C-" not in main


def test_macros_and_bib_copied(project, tmp_path, monkeypatch):
    key = _add_ref(project, monkeypatch)
    rec, *_ = _paper(project, extra={"manuscript/macros.tex": "\\newcommand{\\toy}{T}\n"})
    p = rec.dir / "manuscript" / "main.md"
    p.write_text(p.read_text(encoding="utf-8") + f"\nAs in [@{key}].\n", encoding="utf-8")
    commit_all(project, "cite")
    l2_review(project, rec.slug)
    out = tmp_path / "o"
    export_paper(project, rec.slug, out)
    assert (out / "latex" / "macros.tex").read_bytes() == \
        (rec.dir / "manuscript" / "macros.tex").read_bytes()
    assert (out / "latex" / "references.bib").read_bytes() == \
        (project.root / "literature" / "references.bib").read_bytes()
    main = (out / "latex" / "main.tex").read_text(encoding="utf-8")
    assert "\\input{macros}" in main and "\\bibliography{references}" in main


def test_reexport_refused_when_latex_edited(project, tmp_path):
    rec, *_ = _paper(project)
    out = tmp_path / "o"
    export_paper(project, rec.slug, out)
    with (out / "latex" / "main.tex").open("a", encoding="utf-8", newline="\n") as f:
        f.write("% mine\n")
    snap = _files(out)
    with pytest.raises(ExportError) as e:
        export_paper(project, rec.slug, out)
    assert "latex/main.tex (changed)" in str(e.value) and "move or delete" in str(e.value)
    assert _files(out) == snap


def test_reexport_refused_when_latex_file_missing(project, tmp_path):
    rec, *_ = _paper(project)
    out = tmp_path / "o"
    export_paper(project, rec.slug, out)
    (out / "latex" / "README.md").unlink()
    snap = _files(out)
    with pytest.raises(ExportError, match=r"latex/README\.md \(missing\)"):
        export_paper(project, rec.slug, out)
    assert _files(out) == snap


def test_reexport_refused_on_extra_latex_file(project, tmp_path):
    rec, *_ = _paper(project)
    out = tmp_path / "o"
    export_paper(project, rec.slug, out)
    (out / "latex" / "notes.tex").write_text("mine\n", encoding="utf-8")
    snap = _files(out)
    with pytest.raises(ExportError, match=r"latex/notes\.tex \(not written by demon\)"):
        export_paper(project, rec.slug, out)
    assert _files(out) == snap


def test_reexport_after_latex_folder_deleted(project, tmp_path):
    rec, *_ = _paper(project)
    out = tmp_path / "o"
    export_paper(project, rec.slug, out)
    first = _files(out)
    shutil.rmtree(out / "latex")
    export_paper(project, rec.slug, out)
    assert _files(out) == first


def test_reexport_unchanged_latex_ok(project, tmp_path):
    rec, *_ = _paper(project)
    out = tmp_path / "o"
    export_paper(project, rec.slug, out)
    first = _files(out)
    export_paper(project, rec.slug, out)
    assert _files(out) == first


_BUILD = ["main.aux", "main.log", "main.out", "main.fls", "main.fdb_latexmk", "main.pdf",
          "main.toc", "main.lof", "main.lot", "main.bbl", "main.blg", "main.synctex.gz",
          "main.bcf", "main.run.xml", "main.nav", "main.snm", "main.vrb", "main.xdv",
          "main.dvi", "sub/deep/part.aux", "sub/part.pdf"]


def test_reexport_ignores_latex_build_products(project, tmp_path):
    rec, *_ = _paper(project)
    out = tmp_path / "o"
    export_paper(project, rec.slug, out)
    for rel in _BUILD:
        f = out / "latex" / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"built " + rel.encode())
    export_paper(project, rec.slug, out)
    for rel in _BUILD:  # left in place, untouched
        assert (out / "latex" / rel).read_bytes() == b"built " + rel.encode()


def test_reexport_still_refuses_edit_next_to_build_products(project, tmp_path):
    rec, *_ = _paper(project)
    out = tmp_path / "o"
    export_paper(project, rec.slug, out)
    (out / "latex" / "main.aux").write_text("x", encoding="utf-8")
    with (out / "latex" / "main.tex").open("a", encoding="utf-8") as f:
        f.write("% mine\n")
    with pytest.raises(ExportError, match=r"latex/main\.tex \(changed\)") as e:
        export_paper(project, rec.slug, out)
    assert "main.aux" not in str(e.value)


@pytest.mark.parametrize("name", ["notes.txt", "extra.tex", "main.pdf.bak", "fig.png",
                                  "sub/x.aux.tex"])
def test_reexport_refuses_unknown_file_among_build_products(project, tmp_path, name):
    rec, *_ = _paper(project)
    out = tmp_path / "o"
    export_paper(project, rec.slug, out)
    (out / "latex" / "main.aux").write_text("x", encoding="utf-8")
    f = out / "latex" / name
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("mine\n", encoding="utf-8")
    with pytest.raises(ExportError, match=rf"latex/{name} \(not written by demon\)"):
        export_paper(project, rec.slug, out)


def test_no_markdown_no_latex_folder(project, tmp_path):
    rec, *_ = _paper(project, extra={"manuscript/main.tex": "\\documentclass{article}\n"},
                     review=False)
    (rec.dir / "manuscript" / "main.md").unlink()
    commit_all(project, "tex only")
    l2_review(project, rec.slug)
    out = tmp_path / "o"
    export_paper(project, rec.slug, out)
    assert not (out / "latex").exists()
    assert not any(k.startswith("latex/") for k in _manifest(out)["files"])


def test_unplaced_figure_warns(project, tmp_path):
    sid, rid = closed_study(project)
    cid = approved_claim(project, sid, rid)
    figs = {n: {"output": f"figures/{n}.txt", "script": "figures/fig.py",
                "runs": [f"{sid}/{rid}"]} for n in ("fig1", "fig2")}
    rec = make_paper(project, studies=[sid], claims=[cid], figures=figs,
                     figure_command=[sys.executable],
                     files={"manuscript/main.md": f"# T\n\nx = 1.234 [{cid}].\n\n"
                                                  "![one](../figures/fig1.txt)\n",
                            "figures/fig.py": SCRIPT})
    for name in figs:
        make_figure(project, rec.slug, name)
    commit_all(project, "figures")
    l2_review(project, rec.slug)
    plan = build_export(project, rec.slug, tmp_path / "o")
    hits = [w for w in plan.warnings if "never placed" in w]
    assert len(hits) == 1 and "fig2" in hits[0]


def test_export_refused_on_unconvertible_markdown(project, tmp_path):
    rec, *_ = _paper(project, review=False)
    p = rec.dir / "manuscript" / "main.md"
    p.write_text(p.read_text(encoding="utf-8") + "\n<div>\n", encoding="utf-8")
    commit_all(project, "html")
    l2_review(project, rec.slug)
    with pytest.raises(ExportError, match="latex papers/paper-a/manuscript/main.md: line"):
        build_export(project, rec.slug, tmp_path / "o")
    assert not (tmp_path / "o").exists()


@pytest.mark.slow
@pytest.mark.skipif(shutil.which("latexmk") is None, reason="needs latexmk")
def test_latex_draft_compiles(project, tmp_path):
    sid, rid = closed_study(project)
    cid = approved_claim(project, sid, rid)
    text = (f"# A toy paper\n\nWe find $x$ [{cid}] in the model, see @eq:e and @tab:t.\n\n"
            "$$\nE = m c^{n}\n$$ {#eq:e}\n\n"
            "| a | b |\n|:--|--:|\n| alpha ± beta | µ° |\n\nTable: Values {#tab:t}\n\n"
            "- one\n  - two — Å\n- three “quoted” …\n")
    rec = make_paper(project, studies=[sid], claims=[cid], title="A toy paper",
                     figures={"fig1": {"output": "figures/fig1.txt",
                                       "script": "figures/fig1.py",
                                       "runs": [f"{sid}/{rid}"]}},
                     figure_command=[sys.executable],
                     files={"manuscript/main.md": text, "figures/fig1.py": SCRIPT})
    make_figure(project, rec.slug, "fig1")
    commit_all(project, "figure: fig1")
    l2_review(project, rec.slug)
    out = tmp_path / "o"
    export_paper(project, rec.slug, out)
    r = subprocess.run(["latexmk", "-pdf", "-interaction=nonstopmode", "-halt-on-error",
                        "main.tex"], cwd=out / "latex", capture_output=True, text=True,
                       check=False)
    assert r.returncode == 0, r.stdout[-3000:]
