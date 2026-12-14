"""`demon export`: a reviewed paper leaves the repo as a standalone, tag-free folder."""
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from paperkit import approved_claim, closed_study, commit_all, l2_review, make_paper
from typer.testing import CliRunner

from maxwells_demon import __version__, cache, gitutil
from maxwells_demon.checks.records import study_dirs
from maxwells_demon.cli import app
from maxwells_demon.export import (
    MANIFEST, ExportError, build_export, export_paper, library_closure)
from maxwells_demon.figures import make_figure
from maxwells_demon.frontmatter import read_yaml
from maxwells_demon.new import new_study

pytestmark = pytest.mark.slow

# Concatenates the bytes of every listed output (runs in declared order, files sorted).
SCRIPT = (
    "import json, os, pathlib\n"
    "inp = json.loads(pathlib.Path(os.environ['DEMON_FIGURE_INPUTS'])"
    ".read_text(encoding='utf-8'))\n"
    "data = b''\n"
    "for ref, run in inp['runs'].items():\n"
    "    for rel, path in sorted(run['outputs'].items()):\n"
    "        data += pathlib.Path(path).read_bytes()\n"
    "pathlib.Path(os.environ['DEMON_FIGURE_OUT']).write_bytes(data)\n"
)


def _paper(project, *, outputs=None, extra=None, manuscript=None, review=True):
    """One closed study, one approved claim quoted in main.md, one made figure, and
    (by default) a passed L2 review — all committed."""
    sid, rid = closed_study(project, outputs=outputs)
    cid = approved_claim(project, sid, rid)
    files = {"manuscript/main.md": manuscript or (
                 f"# Title\n\nWe find x = 1.234 [{cid}] in the toy model.\n\n"
                 "![one](../figures/fig1.txt)\n"),
             "figures/fig1.py": SCRIPT}
    files.update(extra or {})
    rec = make_paper(project, studies=[sid], claims=[cid], title="A toy paper",
                     venue="Toy Letters",
                     figures={"fig1": {"output": "figures/fig1.txt",
                                       "script": "figures/fig1.py",
                                       "runs": [f"{sid}/{rid}"]}},
                     figure_command=[sys.executable], files=files)
    make_figure(project, rec.slug, "fig1")
    commit_all(project, "figure: fig1")
    rv = l2_review(project, rec.slug) if review else None
    return rec, sid, rid, cid, rv


def _folder(project, sid) -> str:
    return study_dirs(project)[sid].name


def _files(out: Path) -> dict[str, bytes]:
    return {p.relative_to(out).as_posix(): p.read_bytes()
            for p in sorted(out.rglob("*")) if p.is_file()}


def _manifest(out: Path) -> dict:
    return json.loads((out / MANIFEST).read_text(encoding="utf-8"))


def _write(project, rel: str, text: str) -> None:
    p = project.root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")


# ---------------------------------------------------------------- layout and manifest

def test_export_layout_and_manifest_hashes(project, tmp_path):
    rec, sid, rid, cid, _ = _paper(project)
    out = tmp_path / "companion"
    export_paper(project, rec.slug, out)
    man = _manifest(out)
    on_disk = _files(out)
    assert set(on_disk) == set(man["files"]) | {MANIFEST}
    for rel, digest in man["files"].items():
        assert cache.file_sha256(out / rel) == digest, rel
    folder = _folder(project, sid)
    for rel in ("manuscript/main.md", "figures/fig1.py", "figures/fig1.txt",
                "figures/fig1.prov.json", "figures/fig1.inputs.json",
                f"studies/{folder}/study.yaml", f"studies/{folder}/prereg.md",
                f"studies/{folder}/runs/{rid}/metadata.json",
                f"studies/{folder}/runs/{rid}/outputs/x.txt",
                f"claims/{cid}.md", "CLAIMS.md", "PROVENANCE.md"):
        assert rel in man["files"], rel
    assert not any(r.startswith("papers/") for r in on_disk)
    assert man["paper"] == rec.slug and man["title"] == "A toy paper"
    assert man["studies"] == [sid] and man["claims"] == [cid]
    assert man["runs"] == [f"{sid}/{rid}"] and man["missing_outputs"] == []
    assert man["toolkit_version"] == __version__
    raw = (out / MANIFEST).read_text(encoding="utf-8")
    assert raw == json.dumps(man, indent=2, sort_keys=True) + "\n"
    inputs = json.loads((out / "figures" / "fig1.inputs.json").read_text(encoding="utf-8"))
    assert inputs["runs"][f"{sid}/{rid}"]["outputs"] == {
        "x.txt": f"studies/{folder}/runs/{rid}/outputs/x.txt"}
    assert list(inputs["claims"]) == [cid]
    prov = (out / "PROVENANCE.md").read_text(encoding="utf-8")
    assert len(prov.splitlines()) <= 40
    assert "Toy Letters" in prov and "supported" in prov
    assert ("Library modules were selected by static import analysis; a module loaded "
            "dynamically is not included.") in prov


def test_manifest_pins_head_commit_and_review(project, tmp_path):
    rec, *_, rv = _paper(project)
    head = gitutil.head(project.root)
    plan = build_export(project, rec.slug, tmp_path / "o")
    assert plan.manifest["source_commit"] == head
    assert plan.manifest["review"] == rv
    assert not (tmp_path / "o").exists()  # build writes nothing
    export_paper(project, rec.slug, tmp_path / "o")
    prov = (tmp_path / "o" / "PROVENANCE.md").read_text(encoding="utf-8")
    assert head in prov and rv in prov


def test_tags_stripped_and_mapped(project, tmp_path):
    rec, sid, rid, cid, _ = _paper(project)
    out = tmp_path / "o"
    export_paper(project, rec.slug, out)
    text = (out / "manuscript" / "main.md").read_text(encoding="utf-8")
    assert "[C-" not in text
    assert "We find x = 1.234 in the toy model." in text
    src = (rec.dir / "manuscript" / "main.md").read_text(encoding="utf-8")
    assert text == src.replace(f" [{cid}]", "")
    claims_md = (out / "CLAIMS.md").read_text(encoding="utf-8")
    assert "| claim | statement | values | units | status | study | run | commit |" \
        in claims_md
    assert f"| {cid} | x equals 1.234 |" in claims_md and rid in claims_md
    assert "| file | line | quoted | claim |" in claims_md
    assert f"| manuscript/main.md | 3 | 1.234 | {cid} |" in claims_md


def test_strip_keeps_crlf_and_copies_binary_unchanged(project, tmp_path):
    # A -text manuscript keeps its CRLF blob (the scaffold normalises everything else).
    with (project.root / ".gitattributes").open("a", encoding="utf-8", newline="\n") as f:
        f.write("papers/paper-a/manuscript/crlf.md -text\n")
    commit_all(project, "attrs: crlf manuscript")
    crlf = "Intro\r\n\r\nWe find x = 1.234 [C-0001] here.\r\nEnd\r\n"
    pdf = b"%PDF-1.4\r\n1.234 [C-0001]\r\n\x00\xff\xfe binary\n"
    tex = "x = 1.234 [C-0001]\r\n"
    rec, *_ = _paper(project, extra={"manuscript/crlf.md": crlf})
    (rec.dir / "manuscript" / "draft.pdf").write_bytes(pdf)
    (rec.dir / "manuscript" / "old.tex").write_bytes(tex.encode())
    with (project.root / ".gitattributes").open("a", encoding="utf-8", newline="\n") as f:
        f.write("papers/paper-a/manuscript/old.tex -text\n")
    with (rec.dir / "manuscript" / "main.md").open("a", encoding="utf-8", newline="\n") as f:
        f.write("\n!include crlf.md\n")
    commit_all(project, "manuscript: binaries")
    l2_review(project, rec.slug)
    assert gitutil.is_clean(project.root)
    out = tmp_path / "o"
    export_paper(project, rec.slug, out)
    got = (out / "manuscript" / "crlf.md").read_bytes()
    assert got == b"Intro\r\n\r\nWe find x = 1.234 here.\r\nEnd\r\n"
    assert (out / "manuscript" / "draft.pdf").read_bytes() == pdf
    assert (out / "manuscript" / "old.tex").read_bytes() == tex.encode()  # not Markdown


def test_study_reviews_and_notes_not_exported(project, tmp_path):
    rec, sid, *_ = _paper(project)
    folder = _folder(project, sid)
    _write(project, f"studies/{folder}/notes/thoughts.md", "a note\n")
    commit_all(project, "notes")
    assert list((project.root / "studies" / folder / "reviews").glob("RV-*.md"))
    out = tmp_path / "o"
    export_paper(project, rec.slug, out)
    files = _files(out)
    assert not any(f"studies/{folder}/reviews/" in r for r in files)
    assert not any(f"studies/{folder}/notes/" in r for r in files)
    assert f"studies/{folder}/study.yaml" in files


def test_only_listed_studies_exported(project, tmp_path):
    other, _ = closed_study(project, "other")
    rec, sid, *_ = _paper(project)
    out = tmp_path / "o"
    export_paper(project, rec.slug, out)
    files = _files(out)
    assert any(r.startswith(f"studies/{_folder(project, sid)}/") for r in files)
    assert not any(r.startswith(f"studies/{_folder(project, other)}/") for r in files)


# ---------------------------------------------------------------- library closure

LIB = {
    "library/__init__.py": "",
    "library/a.py": '"""A."""\nimport library.b\nfrom pkg.sub import g\n\n\ndef f():\n'
                    '    """f."""\n    return g()\n',
    "library/b.py": '"""B."""\nfrom . import c\n',
    "library/c.py": '"""C."""\nimport os\nimport numpy\n',
    "library/pkg/__init__.py": "",
    "library/pkg/sub.py": '"""Sub."""\n\n\ndef g():\n    """g."""\n    return 1\n',
    "library/unused.py": '"""Unused."""\n',
}


def test_library_closure_transitive(project, tmp_path):
    for rel, text in LIB.items():
        _write(project, rel, text)
    rec, sid, *_ = _paper(project)
    folder = _folder(project, sid)
    _write(project, f"studies/{folder}/analysis.py", "import library.a\n")
    commit_all(project, "analysis")
    want = ["library/__init__.py", "library/a.py", "library/b.py", "library/c.py",
            "library/pkg/__init__.py", "library/pkg/sub.py"]
    assert library_closure(project, [project.root / "studies" / folder / "analysis.py"]) \
        == want
    out = tmp_path / "o"
    export_paper(project, rec.slug, out)
    assert _manifest(out)["library"] == want
    for rel in want:
        assert (out / rel).read_bytes() == (project.root / rel).read_bytes()
    assert not (out / "library" / "unused.py").exists()


def test_library_import_without_prefix_resolved(project, tmp_path):
    _write(project, "library/a.py", '"""A."""\n\n\ndef f():\n    """f."""\n    return 1\n')
    rec, sid, *_ = _paper(project)
    folder = _folder(project, sid)
    _write(project, f"studies/{folder}/analysis.py", "from a import f\nimport json\n")
    commit_all(project, "analysis")
    entry = project.root / "studies" / folder / "analysis.py"
    assert library_closure(project, [entry]) == ["library/a.py"]


def test_unparsable_script_is_error(project, tmp_path):
    rec, sid, *_ = _paper(project)
    folder = _folder(project, sid)
    _write(project, f"studies/{folder}/broken.py", "def f(:\n")
    commit_all(project, "broken")
    with pytest.raises(ExportError, match="broken.py"):
        build_export(project, rec.slug, tmp_path / "o")
    assert not (tmp_path / "o").exists()


# ---------------------------------------------------------------- run outputs

def test_stored_only_output_copied_into_export(project, tmp_path):
    project.config.large_file_bytes = 10
    big = "0123456789abcdef"
    rec, sid, rid, *_ = _paper(project, outputs={"big.txt": big, "x.txt": "1.234"})
    folder = _folder(project, sid)
    rdir = study_dirs(project)[sid] / "runs" / rid
    assert not (rdir / "outputs" / "big.txt").exists()
    out = tmp_path / "o"
    export_paper(project, rec.slug, out)
    assert (out / "studies" / folder / "runs" / rid / "outputs" / "big.txt").read_bytes() \
        == big.encode()
    inputs = json.loads((out / "figures" / "fig1.inputs.json").read_text(encoding="utf-8"))
    assert inputs["runs"][f"{sid}/{rid}"]["outputs"]["big.txt"] == \
        f"studies/{folder}/runs/{rid}/outputs/big.txt"


def test_missing_store_object_refused_nothing_written(project, tmp_path):
    project.config.large_file_bytes = 10
    rec, sid, rid, *_ = _paper(project, outputs={"big.txt": "0123456789abcdef",
                                                 "x.txt": "1.234"})
    out = tmp_path / "o"
    export_paper(project, rec.slug, out)
    before = _files(out)
    meta = json.loads((study_dirs(project)[sid] / "runs" / rid / "metadata.json")
                      .read_text(encoding="utf-8"))
    cache.object_path(project, meta["outputs"]["big.txt"]).unlink()
    with pytest.raises(ExportError) as e:
        export_paper(project, rec.slug, out)
    assert f"{sid}/{rid}" in str(e.value) and "big.txt" in str(e.value)
    assert _files(out) == before
    fresh = tmp_path / "fresh"
    with pytest.raises(ExportError):
        export_paper(project, rec.slug, fresh)
    assert not fresh.exists()
    plan = export_paper(project, rec.slug, fresh, allow_missing=True)
    assert plan.missing == [f"{sid}/{rid}/outputs/big.txt"]
    assert _manifest(fresh)["missing_outputs"] == plan.missing
    assert not (fresh / "studies" / _folder(project, sid) / "runs" / rid / "outputs"
                / "big.txt").exists()


# ---------------------------------------------------------------- refusals

def test_refused_without_l2(project, tmp_path):
    rec, *_ = _paper(project, review=False)
    with pytest.raises(ExportError, match="no passed L2 review"):
        build_export(project, rec.slug, tmp_path / "o")


def test_refused_when_manuscript_changed_after_review(project, tmp_path):
    rec, *_ = _paper(project)
    p = rec.dir / "manuscript" / "main.md"
    p.write_text(p.read_text(encoding="utf-8") + "\nOne more sentence.\n", encoding="utf-8")
    commit_all(project, "manuscript: edit")
    with pytest.raises(ExportError, match="no passed L2 review"):
        build_export(project, rec.slug, tmp_path / "o")


def test_refused_on_dirty_tree(project, tmp_path):
    rec, *_ = _paper(project)
    (project.root / "scratch.txt").write_text("x", encoding="utf-8")
    with pytest.raises(ExportError, match="not clean"):
        build_export(project, rec.slug, tmp_path / "o")


def test_refused_when_checks_fail(project, tmp_path):
    rec, *_ = _paper(project)
    (rec.dir / "figures" / "fig1.py").write_text(SCRIPT + "# changed\n", encoding="utf-8")
    commit_all(project, "figure: script edited, figure not remade")
    with pytest.raises(ExportError, match="figures"):
        build_export(project, rec.slug, tmp_path / "o")


def test_refused_inside_project(project, tmp_path):
    rec, *_ = _paper(project)
    with pytest.raises(ExportError, match="inside the project"):
        build_export(project, rec.slug, project.root / "export")
    with pytest.raises(ExportError, match="inside the project"):
        build_export(project, rec.slug, project.root)


def test_refused_unknown_or_dropped_paper(project, tmp_path):
    make_paper(project, "gone", status="dropped")
    with pytest.raises(ExportError, match="dropped"):
        build_export(project, "gone", tmp_path / "o")
    with pytest.raises(ExportError, match="unknown paper"):
        build_export(project, "nope", tmp_path / "o")


def test_existing_companion_repo_survives(project, tmp_path):
    rec, *_ = _paper(project)
    _write(project, "extra/deep/notes.txt", "dropped later\n")
    _write(project, "extra/keep.txt", "kept\n")
    commit_all(project, "extra files")
    out = tmp_path / "o"
    export_paper(project, rec.slug, out, include=["extra/**"])
    assert (out / "extra" / "deep" / "notes.txt").is_file()
    (out / ".git").mkdir()
    (out / ".git" / "HEAD").write_bytes(b"ref: refs/heads/main\n")
    (out / "README.md").write_bytes(b"# Companion\r\nHand-written.\r\n")
    export_paper(project, rec.slug, out, include=["extra/keep.txt"])
    assert not (out / "extra" / "deep").exists()
    assert (out / "extra" / "keep.txt").is_file()
    assert (out / ".git" / "HEAD").read_bytes() == b"ref: refs/heads/main\n"
    assert (out / "README.md").read_bytes() == b"# Companion\r\nHand-written.\r\n"
    assert "extra/deep/notes.txt" not in _manifest(out)["files"]


def test_refused_to_overwrite_unmanaged_file(project, tmp_path):
    rec, *_ = _paper(project)
    _write(project, "README.md", "project readme\n")
    commit_all(project, "readme")
    out = tmp_path / "o"
    export_paper(project, rec.slug, out)
    (out / "README.md").write_bytes(b"mine\n")
    before = _files(out)
    with pytest.raises(ExportError, match="README.md"):
        export_paper(project, rec.slug, out, include=["README.md"])
    assert _files(out) == before


def test_refused_into_foreign_nonempty_dir(project, tmp_path):
    rec, *_ = _paper(project)
    out = tmp_path / "o"
    out.mkdir()
    (out / "thesis.md").write_bytes(b"mine\n")
    with pytest.raises(ExportError, match="not empty"):
        export_paper(project, rec.slug, out)
    assert _files(out) == {"thesis.md": b"mine\n"}
    empty = tmp_path / "empty"
    empty.mkdir()
    export_paper(project, rec.slug, empty)  # an empty folder is fine
    assert (empty / MANIFEST).is_file()


def test_refused_into_other_papers_export(project, tmp_path):
    rec, *_ = _paper(project)
    out = tmp_path / "o"
    out.mkdir()
    (out / MANIFEST).write_text(json.dumps({"paper": "paper-b", "files": {}}),
                                encoding="utf-8")
    before = _files(out)
    with pytest.raises(ExportError, match="paper-b"):
        export_paper(project, rec.slug, out)
    assert _files(out) == before


# ---------------------------------------------------------------- determinism, include

def test_export_twice_is_byte_identical(project, tmp_path):
    rec, *_ = _paper(project)
    a, b = tmp_path / "a", tmp_path / "b"
    export_paper(project, rec.slug, a)
    first = _files(a)
    export_paper(project, rec.slug, a)
    assert _files(a) == first
    export_paper(project, rec.slug, b)
    assert _files(b) == first


def test_include_glob_adds_tracked_file(project, tmp_path):
    rec, *_ = _paper(project)
    _write(project, "data/table.csv", "a,b\n1,2\n")
    _write(project, "data/other.txt", "no\n")
    commit_all(project, "data")
    out = tmp_path / "o"
    export_paper(project, rec.slug, out, include=["data/*.csv"])
    assert (out / "data" / "table.csv").read_bytes() == b"a,b\n1,2\n"
    assert not (out / "data" / "other.txt").exists()
    assert "data/table.csv" in _manifest(out)["files"]


def test_exported_figure_regenerates(project, tmp_path):
    rec, *_ = _paper(project)
    out = tmp_path / "o"
    export_paper(project, rec.slug, out)
    exported = (out / "figures" / "fig1.txt").read_bytes()
    (out / "figures" / "fig1.txt").unlink()
    line = next(ln for ln in (out / "PROVENANCE.md").read_text(encoding="utf-8")
                .splitlines() if "DEMON_FIGURE_INPUTS=" in ln)
    words = shlex.split(line.strip().strip("`"))
    env = dict(os.environ)
    while "=" in words[0] and words[0].split("=", 1)[0].startswith("DEMON_"):
        k, v = words.pop(0).split("=", 1)
        env[k] = v
    assert env["DEMON_FIGURE_INPUTS"] == "figures/fig1.inputs.json"
    subprocess.run(words, cwd=out, env=env, check=True)
    assert (out / "figures" / "fig1.txt").read_bytes() == exported


def test_cli_reports_and_does_not_commit(project, tmp_path, monkeypatch):
    rec, *_ = _paper(project)
    head = gitutil.head(project.root)
    monkeypatch.chdir(project.root)
    out = tmp_path / "o"
    r = CliRunner().invoke(app, ["export", rec.slug, "--out", str(out)])
    assert r.exit_code == 0, r.output
    n = len(_manifest(out)["files"])
    assert f"exported {rec.slug} at {head[:7]} to {out}: {n} files (0 library modules)" \
        in r.output
    assert "Not pushed; the companion repository is yours to commit." in r.output
    assert gitutil.head(project.root) == head and gitutil.is_clean(project.root)
    r = CliRunner().invoke(app, ["export", "nope", "--out", str(tmp_path / "x")])
    assert r.exit_code == 1 and "error: " in r.output


# ---------------------------------------------------------------- review round 1

def test_library_closure_from_library_import_and_bare_import(project):
    _write(project, "library/__init__.py", '"""Lib."""\n')
    _write(project, "library/x.py", '"""X."""\n')
    _write(project, "library/y.py", '"""Y."""\n')
    _write(project, "studies/s1.py", "from library import x\n")
    _write(project, "studies/s2.py", "import library\n")
    commit_all(project, "lib")
    root = project.root
    assert library_closure(project, [root / "studies" / "s1.py"]) == \
        ["library/__init__.py", "library/x.py"]
    assert library_closure(project, [root / "studies" / "s2.py"]) == \
        ["library/__init__.py"]


def test_python_run_outputs_do_not_feed_closure(project, tmp_path):
    _write(project, "library/a.py", '"""A."""\n')
    commit_all(project, "lib")
    rec, sid, rid, *_ = _paper(project, outputs={"x.txt": "1.234", "gen.py": "import a\n"})
    out = tmp_path / "o"
    export_paper(project, rec.slug, out)
    folder = _folder(project, sid)
    assert (out / "studies" / folder / "runs" / rid / "outputs" / "gen.py").is_file()
    assert _manifest(out)["library"] == []


def test_stored_python_output_outside_project_store(project, tmp_path):
    project.config.store = str(tmp_path / "ext-store")
    project.config.large_file_bytes = 10
    rec, sid, rid, *_ = _paper(project, outputs={"x.txt": "1.234",
                                                 "big.py": "import a  # " + "x" * 20})
    out = tmp_path / "o"
    export_paper(project, rec.slug, out)
    assert (out / "studies" / _folder(project, sid) / "runs" / rid / "outputs"
            / "big.py").is_file()
    assert _manifest(out)["library"] == []


def test_include_colliding_with_generated_refused(project, tmp_path):
    rec, *_ = _paper(project)
    _write(project, "CLAIMS.md", "mine\n")
    commit_all(project, "claims md")
    with pytest.raises(ExportError, match="CLAIMS.md"):
        build_export(project, rec.slug, tmp_path / "o", include=["CLAIMS.md"])


def test_tracked_inputs_file_colliding_with_generated_refused(project, tmp_path):
    rec, *_ = _paper(project)
    (rec.dir / "figures" / "fig1.inputs.json").write_text("{}\n", encoding="utf-8")
    commit_all(project, "stray inputs")
    l2_review(project, rec.slug)
    with pytest.raises(ExportError, match="fig1.inputs.json"):
        build_export(project, rec.slug, tmp_path / "o")


def test_corrupt_store_object_refused(project, tmp_path):
    project.config.large_file_bytes = 10
    rec, sid, rid, *_ = _paper(project, outputs={"big.txt": "0123456789abcdef",
                                                 "x.txt": "1.234"})
    meta = json.loads((study_dirs(project)[sid] / "runs" / rid / "metadata.json")
                      .read_text(encoding="utf-8"))
    cache.object_path(project, meta["outputs"]["big.txt"]).write_bytes(b"tampered!!!!!!!")
    with pytest.raises(ExportError, match="corrupt"):
        build_export(project, rec.slug, tmp_path / "o")


@pytest.mark.parametrize("hostile", ["../x", ".git/HEAD", ".GIT/HEAD", "/abs",
                                     "a/../../x", "C:/x", "..\\x"])
def test_hostile_previous_manifest_never_followed(project, tmp_path, hostile):
    rec, *_ = _paper(project)
    out = tmp_path / "box" / "o"
    export_paper(project, rec.slug, out)
    (out / ".git").mkdir()
    (out / ".git" / "HEAD").write_bytes(b"head\n")
    (tmp_path / "box" / "x").write_bytes(b"outside\n")
    man = _manifest(out)
    man["files"][hostile] = "0" * 64
    (out / MANIFEST).write_text(json.dumps(man), encoding="utf-8")
    plan = export_paper(project, rec.slug, out)
    assert hostile not in plan.remove
    assert (out / ".git" / "HEAD").read_bytes() == b"head\n"
    assert (tmp_path / "box" / "x").read_bytes() == b"outside\n"


def test_removal_through_symlinked_parent_refused(project, tmp_path):
    rec, *_ = _paper(project)
    _write(project, "extra/notes.txt", "n\n")
    commit_all(project, "extra")
    out = tmp_path / "o"
    export_paper(project, rec.slug, out, include=["extra/**"])
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "notes.txt").write_bytes(b"precious\n")
    shutil.rmtree(out / "extra")
    try:
        (out / "extra").symlink_to(elsewhere, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks not available")
    with pytest.raises(ExportError, match="symlink"):
        export_paper(project, rec.slug, out)
    assert (elsewhere / "notes.txt").read_bytes() == b"precious\n"


def _add_ref(project, monkeypatch) -> str:
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, ["refs", "add", "--title", "A toy reference",
                                 "--author", "Smith, Ann", "--year", "2020",
                                 "--why", "background",
                                 "--url", "https://example.org/toy"])
    assert r.exit_code == 0, r.output
    r = CliRunner().invoke(app, ["refs"])
    assert r.exit_code == 0, r.output
    commit_all(project, "refs: add")
    return next(iter(read_yaml(project.root / "literature" / "refs.yaml")))


def test_references_bib_only_when_cited(project, tmp_path, monkeypatch):
    key = _add_ref(project, monkeypatch)
    assert (project.root / "literature" / "references.bib").is_file()
    rec, *_ = _paper(project)
    plan = build_export(project, rec.slug, tmp_path / "o")
    assert "references.bib" not in plan.copies
    p = rec.dir / "manuscript" / "main.md"
    p.write_text(p.read_text(encoding="utf-8") + f"\nAs in [@{key}].\n", encoding="utf-8")
    commit_all(project, "cite")
    l2_review(project, rec.slug)
    plan = build_export(project, rec.slug, tmp_path / "o")
    assert plan.copies["references.bib"] == project.root / "literature" / "references.bib"


def test_provenance_truncated_to_40_lines(project, tmp_path):
    sid, rid = closed_study(project)
    figs = {f"f{i:02d}": {"output": f"figures/f{i:02d}.txt", "script": "figures/fig.py",
                          "runs": [f"{sid}/{rid}"]} for i in range(45)}
    rec = make_paper(project, studies=[sid], figures=figs,
                     figure_command=[sys.executable],
                     files={"manuscript/main.md": "# t\n", "figures/fig.py": SCRIPT})
    for name in figs:
        make_figure(project, rec.slug, name)
    commit_all(project, "figures")
    l2_review(project, rec.slug)
    plan = build_export(project, rec.slug, tmp_path / "o")
    lines = plan.texts["PROVENANCE.md"].splitlines()
    assert len(lines) <= 40
    assert any("more" in ln for ln in lines)
    assert any("POSIX shell" in ln for ln in lines)
    assert plan.texts["PROVENANCE.md"].endswith(
        "a module loaded dynamically is not included.\n")


RUN_CODE = ("import os, pathlib\n"
            "pathlib.Path(os.environ['DEMON_RUN_DIR'], 'x.txt').write_text('1.234')\n")


def test_run_code_exported_from_command(project, tmp_path):
    """Code named on a run's command line (a script path or `-m` module) is exported,
    with the library modules it imports; untracked run code is a warning."""
    _write(project, "scripts/sim.py", RUN_CODE)
    _write(project, "library/__init__.py", "")
    _write(project, "library/helper.py", '"""Helper."""\n')
    _write(project, "library/sim.py", "import library.helper\n" + RUN_CODE)
    _write(project, "scripts/conf.ini", "[x]\n")
    commit_all(project, "run code")
    s1, r1 = closed_study(project, "one",
                          command=[sys.executable, "scripts/sim.py", "scripts/conf.ini"])
    s2, r2 = closed_study(project, "two", command=[sys.executable, "-m", "library.sim"])
    c1, c2 = approved_claim(project, s1, r1), approved_claim(project, s2, r2)
    rec = make_paper(project, studies=[s1, s2], claims=[c1, c2], files={
        "manuscript/main.md": f"# t\n\nx = 1.234 [{c1}] and 1.234 [{c2}].\n"})
    l2_review(project, rec.slug)
    plan = build_export(project, rec.slug, tmp_path / "o")
    for rel in ("scripts/sim.py", "library/sim.py",
                "library/helper.py", "library/__init__.py"):
        assert rel in plan.manifest["files"], rel
    assert {"library/helper.py", "library/sim.py"} <= set(plan.manifest["library"])
    # only .py files, library/ and the listed studies' folders: conf.ini is named, not copied
    assert "scripts/conf.ini" not in plan.manifest["files"]
    assert plan.warnings == [
        "run code not exported (only .py files, library/ and the listed studies' folders "
        f"are; excluded paths never are): scripts/conf.ini ({s1}/{r1})"]


def test_untracked_run_code_warns(project, tmp_path):
    _write(project, "scripts/sim.py", RUN_CODE)
    commit_all(project, "run code")
    sid, rid = closed_study(project, command=[sys.executable, "scripts/sim.py"])
    cid = approved_claim(project, sid, rid)
    gitutil.git(project.root, "rm", "-q", "--cached", "scripts/sim.py")
    _write(project, ".gitignore", "scripts/\n")
    commit_all(project, "untrack the script")
    rec = make_paper(project, studies=[sid], claims=[cid], files={
        "manuscript/main.md": f"# t\n\nx = 1.234 [{cid}].\n"})
    l2_review(project, rec.slug)
    plan = build_export(project, rec.slug, tmp_path / "o")
    assert "scripts/sim.py" not in plan.manifest["files"]
    assert plan.warnings == [f"run code not exported (not a tracked file): "
                             f"scripts/sim.py ({sid}/{rid})"]


def _one_run_paper(project, command, after=None):
    """A closed study whose run used `command`, an approved claim, an L2-reviewed paper;
    `after(folder)` writes more files before the paper is made."""
    sid, rid = closed_study(project, command=command)
    cid = approved_claim(project, sid, rid)
    if after:
        after(_folder(project, sid))
        commit_all(project, "more files")
    rec = make_paper(project, studies=[sid], claims=[cid], files={
        "manuscript/main.md": f"# t\n\nx = 1.234 [{cid}].\n"})
    l2_review(project, rec.slug)
    return rec, sid, rid


def test_symlinked_run_code_and_include_not_copied(project, tmp_path):
    outside = tmp_path / "outside.py"
    outside.write_text("SECRET = 1\n", encoding="utf-8")
    link = project.root / "library" / "ext.py"
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not available")
    _write(project, "scripts/sim.py", RUN_CODE)
    commit_all(project, "run code and a link")
    assert gitutil.git(project.root, "ls-files", "-s", "library/ext.py").startswith("120000")
    rec, *_ = _one_run_paper(project, [sys.executable, "scripts/sim.py", "library/ext.py"])
    plan = build_export(project, rec.slug, tmp_path / "o", include=["library/**"])
    assert "library/ext.py" not in plan.copies
    assert "library/ext.py" not in plan.manifest["files"]
    assert "library/ext.py" not in plan.manifest["library"]
    assert ("not exported (a symlink, or outside the project): library/ext.py"
            in plan.warnings)


def test_secret_named_on_command_or_included_not_copied(project, tmp_path):
    _write(project, "scripts/sim.py", RUN_CODE)
    _write(project, ".env", "TOKEN=x\n")
    _write(project, "keys/server.pem", "-----\n")
    commit_all(project, "run code and secrets")
    rec, sid, rid = _one_run_paper(
        project, [sys.executable, "scripts/sim.py", "--env", ".env"])
    plan = build_export(project, rec.slug, tmp_path / "o", include=["keys/**", ".env"])
    files = plan.manifest["files"]
    assert ".env" not in files and "keys/server.pem" not in files
    assert "scripts/sim.py" in files
    assert ("not exported (a secret-looking name): .env, keys/server.pem"
            in plan.warnings)


@pytest.mark.parametrize("name, secret", [
    (".env", True), (".env.local", True), ("a/b.pem", True), ("tls.KEY", True),
    ("id_rsa", True), ("id_ed25519.pub", True), ("aws_credentials.json", True),
    ("my-secret.txt", True), ("sim.py", False), ("keyboard.py", False),
    ("environment.yml", False)])
def test_secret_names(name, secret):
    from maxwells_demon.export import secret_name
    assert secret_name(name) is secret


def test_run_code_respects_exclusions(project, tmp_path):
    def more(folder):
        _write(project, f"studies/{folder}/notes/n.py", "x = 1\n")
        _write(project, f"studies/{folder}/reviews/r.py", "x = 1\n")
    _write(project, "scripts/sim.py", RUN_CODE)
    _write(project, "CLAIMS.md", "# mine\n")
    commit_all(project, "run code")
    folder = "S-001-toy"
    rec, sid, rid = _one_run_paper(project, [
        sys.executable, "scripts/sim.py", f"studies/{folder}/notes/n.py",
        f"studies/{folder}/reviews/r.py", "CLAIMS.md",
        "papers/paper-a/manuscript/main.md"], after=more)
    assert _folder(project, sid) == folder
    plan = build_export(project, rec.slug, tmp_path / "o")
    for rel in (f"studies/{folder}/notes/n.py", f"studies/{folder}/reviews/r.py",
                "papers/paper-a/manuscript/main.md"):
        assert rel not in plan.manifest["files"], rel
    assert plan.copies.get("CLAIMS.md") is None  # the generated one is kept
    [w] = [w for w in plan.warnings if w.startswith("run code")]
    for rel in (f"studies/{folder}/notes/n.py", f"studies/{folder}/reviews/r.py",
                "CLAIMS.md", "papers/paper-a/manuscript/main.md"):
        assert rel in w, rel


def test_run_code_never_from_any_notes_or_reviews(project, tmp_path):
    other = new_study(project, "other", "Q-01")  # S-001, never listed by the paper
    _write(project, f"studies/{other.name}/notes/n.py", "x = 1\n")
    _write(project, "scripts/sim.py", RUN_CODE)
    make_paper(project, "other")
    _write(project, "papers/other/reviews/x.py", "x = 1\n")
    commit_all(project, "notes of an unlisted study")
    unlisted = f"studies/{other.name}/notes/n.py"
    rec, sid, rid = _one_run_paper(project, [
        sys.executable, "scripts/sim.py", unlisted, "papers/other/reviews/x.py"])
    assert sid != "S-001"
    plan = build_export(project, rec.slug, tmp_path / "o")
    files = plan.manifest["files"]
    assert unlisted not in files and "papers/other/reviews/x.py" not in files
    [w] = [w for w in plan.warnings if w.startswith("run code")]
    assert unlisted in w and "papers/other/reviews/x.py" in w


def test_symlinked_library_import_warned(project, tmp_path):
    outside = tmp_path / "outside.py"
    outside.write_text("X = 1\n", encoding="utf-8")
    link = project.root / "library" / "ext.py"
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not available")
    commit_all(project, "a linked library module")
    rec, sid, *_ = _paper(project)
    _write(project, f"studies/{_folder(project, sid)}/analysis.py", "import library.ext\n")
    commit_all(project, "analysis")
    l2_review(project, rec.slug)
    plan = build_export(project, rec.slug, tmp_path / "o")
    assert "library/ext.py" not in plan.manifest["files"]
    assert "library/ext.py" not in plan.manifest["library"]
    assert ("not exported (a symlink, or outside the project): library/ext.py"
            in plan.warnings)


def test_not_tracked_warning_skips_interpreter_and_directories(project):
    from maxwells_demon.export import run_code
    root = project.root
    (root / "venv" / "bin").mkdir(parents=True)
    (root / "venv" / "bin" / "python").write_text("", encoding="utf-8")
    (root / "data").mkdir()
    (root / "loose.py").write_text("", encoding="utf-8")
    found, other = run_code(root, ["venv/bin/python", "data", "loose.py", "-m", "data.mod"],
                            set())
    assert found == [] and other == ["loose.py", "data.mod"]


def test_absolute_figure_command_warns(project, tmp_path, monkeypatch):
    rec, *_ = _paper(project)  # figure_command is [sys.executable], an absolute path
    plan = build_export(project, rec.slug, tmp_path / "o")
    # the LaTeX draft also warns about the .txt figure (papers/.../manuscript/main.md:5)
    assert [w for w in plan.warnings if not w.startswith("papers/")] == [f"figure_command {sys.executable} is absolute: the absolute "
                             "interpreter path will be published in PROVENANCE.md"]
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, ["export", rec.slug, "--out", str(tmp_path / "p")])
    assert r.exit_code == 0 and "warning: figure_command" in r.output


def test_non_utf8_manuscript_refused(project, tmp_path):
    rec, *_ = _paper(project)
    (rec.dir / "manuscript" / "x.md").write_bytes(b"caf\xe9\n")
    commit_all(project, "latin-1")
    with pytest.raises(ExportError, match="not UTF-8"):
        build_export(project, rec.slug, tmp_path / "o")


def test_claims_md_without_bare_tags_has_no_bare_section(project, tmp_path):
    rec, *_ = _paper(project)
    text = build_export(project, rec.slug, tmp_path / "o").texts["CLAIMS.md"]
    assert "without a number" not in text


def test_bare_tags_listed_in_claims_md(project, tmp_path):
    sid, rid = closed_study(project)
    cid = approved_claim(project, sid, rid)
    rec = make_paper(project, studies=[sid], claims=[cid],
                     files={"manuscript/main.md":
                            f"# t\n\nx = 1.234 [{cid}].\n\nAs shown [{cid}].\n"})
    l2_review(project, rec.slug)
    plan = build_export(project, rec.slug, tmp_path / "o")
    text = plan.texts["CLAIMS.md"]
    assert text.count("without a number") == 1
    assert "Claim tags without a number (removed on export):" in text
    tail = text.split("tags without a number", 1)[1]
    assert f"| manuscript/main.md | 5 | {cid} |" in tail
    assert "| 3 |" not in tail


def test_companion_starter_folder_accepted(project, tmp_path):
    rec, *_ = _paper(project)
    out = tmp_path / "o"
    (out / ".git").mkdir(parents=True)
    (out / ".git" / "HEAD").write_bytes(b"h\n")
    (out / "README.md").write_bytes(b"r\n")
    (out / "LICENSE").write_bytes(b"l\n")
    (out / ".gitignore").write_bytes(b"g\n")
    export_paper(project, rec.slug, out)
    assert (out / MANIFEST).is_file()
    for n, b in ((".git/HEAD", b"h\n"), ("README.md", b"r\n"), ("LICENSE", b"l\n"),
                 (".gitignore", b"g\n")):
        assert (out / n).read_bytes() == b
    assert "README.md" not in _manifest(out)["files"]


def test_companion_starter_collision_refused(project, tmp_path):
    rec, *_ = _paper(project)
    _write(project, "LICENSE", "project licence\n")
    commit_all(project, "licence")
    out = tmp_path / "o"
    out.mkdir()
    (out / "LICENSE").write_bytes(b"mine\n")
    with pytest.raises(ExportError, match="LICENSE"):
        export_paper(project, rec.slug, out, include=["LICENSE"])
    assert _files(out) == {"LICENSE": b"mine\n"}


def test_starter_files_never_removed(project, tmp_path):
    rec, *_ = _paper(project)
    _write(project, "README.md", "project readme\n")
    commit_all(project, "readme")
    out = tmp_path / "o"
    export_paper(project, rec.slug, out, include=["README.md"])
    plan = export_paper(project, rec.slug, out)
    assert "README.md" not in plan.remove
    assert (out / "README.md").read_bytes() == b"project readme\n"


# ---------------------------------------------------------------- review round 2

def test_reexport_with_included_readme_updates_it(project, tmp_path):
    rec, *_ = _paper(project)
    _write(project, "README.md", "v1\n")
    commit_all(project, "readme v1")
    out = tmp_path / "o"
    export_paper(project, rec.slug, out, include=["README.md"])
    _write(project, "README.md", "v2\n")
    commit_all(project, "readme v2")
    export_paper(project, rec.slug, out, include=["README.md"])
    assert (out / "README.md").read_bytes() == b"v2\n"


@pytest.mark.parametrize("name, ok", [
    ("README", True), ("readme.MD", True), ("README.txt", True), ("README.rst", True),
    ("LICENSE", True), ("License.md", True), ("LICENSE.txt", True), ("COPYING", True),
    (".gitignore", True), (".git", True), (".GIT/HEAD", True),
    ("README-draft.md", False), ("LICENCE", False), ("readme/x.md", False),
    ("notes.md", False)])
def test_starter_allowlist(name, ok):
    from maxwells_demon.export import _starter
    assert _starter(name) is ok


def test_starter_collision_error_names_it(project, tmp_path):
    rec, *_ = _paper(project)
    _write(project, "COPYING", "project\n")
    commit_all(project, "copying")
    out = tmp_path / "o"
    out.mkdir()
    (out / "COPYING").write_bytes(b"mine\n")
    with pytest.raises(ExportError, match="starter file"):
        export_paper(project, rec.slug, out, include=["COPYING"])


# ---------------------------------------------------------------- every blocker at once (A-10)

def _broken(project, tmp_path):
    """No L2 review, a failing check (an unknown claim tag) and a dirty tree."""
    rec, *_ = _paper(project, review=False,
                     manuscript="# T\n\nWe find x = 1.0 [C-0999] here.\n")
    (project.root / "scratch.txt").write_text("x", encoding="utf-8")
    return rec


def test_export_collects_every_blocker(project, tmp_path):
    rec = _broken(project, tmp_path)
    with pytest.raises(ExportError) as e:
        build_export(project, rec.slug, tmp_path / "o")
    kinds = e.value.blockers
    assert len(kinds) == 3
    assert "not clean" in kinds[0]
    assert kinds[1].startswith("demon check has ") and "C-0999" in kinds[1]
    assert "no passed L2 review" in kinds[2]
    assert str(e.value).startswith("export blocked by 3 problems:\n  1. ")


def test_export_cli_prints_all_blockers_and_dry_run_does_too(project, tmp_path, monkeypatch):
    rec = _broken(project, tmp_path)
    monkeypatch.chdir(project.root)
    for extra in ([], ["--dry-run"]):
        out = tmp_path / "o"
        r = CliRunner().invoke(app, ["export", rec.slug, "--out", str(out), *extra])
        assert r.exit_code == 1
        assert "blocked by 3 problems" in r.output and "C-0999" in r.output
        assert "no passed L2 review" in r.output and "not clean" in r.output
        assert not out.exists()


def test_export_dry_run_lists_files_and_writes_nothing(project, tmp_path, monkeypatch):
    rec, *_ = _paper(project)
    monkeypatch.chdir(project.root)
    out = tmp_path / "o"
    r = CliRunner().invoke(app, ["export", rec.slug, "--out", str(out), "--dry-run"])
    assert r.exit_code == 0, r.output
    assert r.output.startswith(f"would export {rec.slug} at ")
    assert "  manuscript/main.md" in r.output and "dry run: nothing written." in r.output
    assert not out.exists()


def test_export_strips_legacy_tags_from_manuscript_and_latex(project, tmp_path):
    from maxwells_demon.frontmatter import read_md, write_md, write_yaml
    from maxwells_demon.new import new_claim
    rec, *_ = _paper(project, manuscript="# T\n\nA value 0.5 [L 2.65] is kept.\n",
                     review=False)
    data = read_yaml(rec.dir / "paper.yaml")
    data["legacy_tags"] = {"pattern": r"\[(L [\d.]+)\]"}
    write_yaml(rec.dir / "paper.yaml", data)
    p = new_claim(project, "legacy")
    meta, body = read_md(p)
    meta = dict(meta)
    meta.update(aliases=["L 2.65"], values={"x": 0.5})
    write_md(p, meta, body)
    commit_all(project, "claim: legacy")
    l2_review(project, rec.slug)
    out = tmp_path / "o"
    r = build_export(project, rec.slug, out)
    assert r.texts["manuscript/main.md"] == "# T\n\nA value 0.5 is kept.\n"
    assert "[L 2.65]" not in r.texts["latex/main.tex"] and "0.5 is kept" in r.texts["latex/main.tex"]
