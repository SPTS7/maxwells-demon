"""`demon figure`: run-scoped inputs, provenance sidecars and the `figures` rule."""
import json
import os
import sys
import time

import pytest
from pydantic import ValidationError
from paperkit import approved_claim, closed_study, commit_all, make_paper
from typer.testing import CliRunner

from maxwells_demon import cache, figures, gitutil
from maxwells_demon.checks import run_checks
from maxwells_demon.checks.records import study_dirs
from maxwells_demon.cli import app
from maxwells_demon.figures import FigureError, make_figure
from maxwells_demon.frontmatter import read_yaml, write_yaml
from maxwells_demon.model.paper import Figure, PaperMeta
from maxwells_demon.new import new_claim
from maxwells_demon.papers import get_paper
from maxwells_demon.runs import RunError, run_study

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
FAIL = "import sys\nsys.exit(3)\n"
NOTHING = "print('no figure today')\n"


def _fig(ref, script="figures/fig1.py", output="figures/fig1.txt"):
    return {"output": output, "script": script, "runs": [ref]}


def _setup(project, *, script=SCRIPT, outputs=None, manuscript=None, extra=None,
           figs=None, claims=()):
    sid, rid = closed_study(project, outputs=outputs)
    ref = f"{sid}/{rid}"
    files = {"manuscript/main.md": manuscript or "# t\n\n![one](../figures/fig1.txt)\n",
             "figures/fig1.py": script}
    files.update(extra or {})
    rec = make_paper(project, studies=[sid], claims=list(claims),
                     figures=figs or {"fig1": _fig(ref)},
                     figure_command=[sys.executable], files=files)
    return rec, sid, rid


def _rule(project):
    return [f for f in run_checks(project, fast=True) if f.rule == "figures"]


def _errors(project):
    return [f for f in _rule(project) if f.level == "error"]


# ---------------------------------------------------------------- make_figure

def test_make_figure_writes_output_and_sidecar(project):
    rec, sid, rid = _setup(project)
    out = make_figure(project, "paper-a", "fig1")
    assert out == rec.dir / "figures" / "fig1.txt"
    assert out.read_bytes() == b"1.234"
    side = rec.dir / "figures" / "fig1.prov.json"
    assert figures.prov_path(rec, "fig1") == side
    prov = json.loads(side.read_text(encoding="utf-8"))
    run_meta = json.loads((study_dirs(project)[sid] / "runs" / rid / "metadata.json")
                          .read_text(encoding="utf-8"))
    assert prov == {
        "figure": "fig1", "output": "figures/fig1.txt",
        "output_sha256": cache.file_sha256(out),
        "script": "figures/fig1.py",
        "script_sha256": cache.file_sha256(rec.dir / "figures" / "fig1.py"),
        "command": [sys.executable],
        "runs": {f"{sid}/{rid}": {"commit": run_meta["commit"],
                                  "outputs": run_meta["outputs"]}},
    }
    assert side.read_text(encoding="utf-8") == json.dumps(prov, indent=2,
                                                           sort_keys=True) + "\n"


def test_inputs_hold_only_declared_runs_and_listed_claims(project):
    sid, rid = closed_study(project)
    cid = approved_claim(project, sid, rid)
    other = new_claim(project, "y is 2").stem
    commit_all(project, "claim: other")
    cmd = [sys.executable, "-c",
           "import os,pathlib;pathlib.Path(os.environ['DEMON_RUN_DIR'],'x.txt')"
           ".write_text('9')"]
    rid2 = run_study(project, sid, cmd).run_id
    assert rid2 != rid
    rec = make_paper(project, studies=[sid], claims=[cid],
                     figures={"fig1": _fig(f"{sid}/{rid}")},
                     figure_command=[sys.executable],
                     files={"manuscript/main.md": "# t\n", "figures/fig1.py": SCRIPT})
    inp = figures.figure_inputs(project, rec, "fig1")
    assert inp["figure"] == "fig1"
    assert list(inp["runs"]) == [f"{sid}/{rid}"]
    assert set(inp["runs"][f"{sid}/{rid}"]) == {"params", "outputs"}
    assert list(inp["runs"][f"{sid}/{rid}"]["outputs"]) == ["x.txt"]
    assert list(inp["claims"]) == [cid] and other not in inp["claims"]
    assert inp["claims"][cid]["values"] == {"x": 1.234}
    assert inp["claims"][cid]["units"] == {}


def test_inputs_paths_relative_to_project_root(project):
    rec, sid, rid = _setup(project)
    inp = figures.figure_inputs(project, rec, "fig1")
    path = inp["runs"][f"{sid}/{rid}"]["outputs"]["x.txt"]
    assert not path.startswith("/") and "\\" not in path
    assert path == f"{study_dirs(project)[sid].relative_to(project.root).as_posix()}" \
                   f"/runs/{rid}/outputs/x.txt"
    assert (project.root / path).read_bytes() == b"1.234"


def test_same_state_same_sidecar_bytes(project):
    rec, _, _ = _setup(project)
    make_figure(project, "paper-a", "fig1")
    first = figures.prov_path(rec, "fig1").read_bytes()
    make_figure(project, "paper-a", "fig1")
    assert figures.prov_path(rec, "fig1").read_bytes() == first


def _good_then(project, rec, script: str):
    make_figure(project, "paper-a", "fig1")
    out, side = rec.dir / "figures" / "fig1.txt", figures.prov_path(rec, "fig1")
    before = out.read_bytes(), side.read_bytes()
    (rec.dir / "figures" / "fig1.py").write_text(script, encoding="utf-8")
    return out, side, before


def test_failing_script_keeps_previous_figure(project):
    rec, _, _ = _setup(project)
    out, side, before = _good_then(project, rec, FAIL)
    with pytest.raises(FigureError, match="status 3"):
        make_figure(project, "paper-a", "fig1")
    assert (out.read_bytes(), side.read_bytes()) == before


NOISY = ("import sys\nfor i in range(30):\n    print(f'line {i}', flush=True)\n"
         "print('boom: no matplotlib', file=sys.stderr, flush=True)\nsys.exit(3)\n")


def test_failing_script_output_captured_last_20_lines(project, capfd):
    rec, _, _ = _setup(project)
    _good_then(project, rec, NOISY)
    capfd.readouterr()
    with pytest.raises(FigureError) as e:
        make_figure(project, "paper-a", "fig1")
    assert capfd.readouterr() == ("", "")  # nothing reaches the terminal directly
    msg = str(e.value)
    assert "status 3" in msg and "boom: no matplotlib" in msg
    tail = msg.splitlines()[-20:]
    assert tail[0] == "  line 11" and tail[-1] == "  boom: no matplotlib"
    assert "line 10" not in msg


def test_script_that_writes_nothing_is_error(project):
    rec, _, _ = _setup(project)
    out, side, before = _good_then(project, rec, NOTHING)
    with pytest.raises(FigureError, match="DEMON_FIGURE_OUT") as e:
        make_figure(project, "paper-a", "fig1")
    assert "  no figure today" in str(e.value)
    assert (out.read_bytes(), side.read_bytes()) == before


def test_unexecutable_command_is_error(project):
    sid, rid = closed_study(project)
    rec = make_paper(project, studies=[sid], figures={"fig1": _fig(f"{sid}/{rid}")},
                     figure_command=[str(project.root / "no-such-interpreter")],
                     files={"manuscript/main.md": "# t\n", "figures/fig1.py": SCRIPT})
    with pytest.raises(FigureError, match="cannot execute"):
        make_figure(project, "paper-a", "fig1")
    assert not (rec.dir / "figures" / "fig1.txt").exists()
    assert not figures.prov_path(rec, "fig1").exists()


def test_large_output_read_from_store(project):
    project.config.large_file_bytes = 10
    big = "0123456789abcdef"
    rec, sid, rid = _setup(project, outputs={"big.txt": big})
    rdir = study_dirs(project)[sid] / "runs" / rid
    assert not (rdir / "outputs" / "big.txt").exists()
    inp = figures.figure_inputs(project, rec, "fig1")
    h = json.loads((rdir / "metadata.json").read_text(encoding="utf-8"))["outputs"]["big.txt"]
    assert inp["runs"][f"{sid}/{rid}"]["outputs"]["big.txt"] == \
        cache.object_path(project, h).relative_to(project.root).as_posix()
    out = make_figure(project, "paper-a", "fig1")
    assert out.read_bytes() == big.encode()


def test_missing_store_object_is_error_before_running(project):
    project.config.large_file_bytes = 10
    marker = "import pathlib\npathlib.Path('MARKER').write_text('ran')\n"
    rec, sid, rid = _setup(project, outputs={"big.txt": "0123456789abcdef"},
                           script=marker + SCRIPT)
    meta = json.loads((study_dirs(project)[sid] / "runs" / rid / "metadata.json")
                      .read_text(encoding="utf-8"))
    cache.object_path(project, meta["outputs"]["big.txt"]).unlink()
    with pytest.raises(FigureError) as e:
        make_figure(project, "paper-a", "fig1")
    assert f"{sid}/{rid}" in str(e.value) and "big.txt" in str(e.value)
    assert "not in the store" in str(e.value)
    assert not (project.root / "MARKER").exists()
    assert not (rec.dir / "figures" / "fig1.txt").exists()


def test_run_of_unlisted_study_refused(project):
    sid, rid = closed_study(project)
    sid2, _ = closed_study(project, "other")
    make_paper(project, studies=[sid2], figures={"fig1": _fig(f"{sid}/{rid}")},
               figure_command=[sys.executable],
               files={"manuscript/main.md": "# t\n", "figures/fig1.py": SCRIPT})
    with pytest.raises(FigureError, match=f"{sid}/{rid}"):
        make_figure(project, "paper-a", "fig1")
    assert any(f"{sid}/{rid}" in f.message for f in _errors(project))


def test_exploratory_and_failed_runs_refused(project):
    sid, rid = closed_study(project)
    ok = [sys.executable, "-c",
          "import os,pathlib;pathlib.Path(os.environ['DEMON_RUN_DIR'],'x.txt')"
          ".write_text('1')"]
    explo = run_study(project, sid, ok, exploratory=True).run_id
    with pytest.raises(RunError, match="status 3"):
        run_study(project, sid, [sys.executable, "-c", "import sys; sys.exit(3)"])
    failed = sorted(p.name for p in (study_dirs(project)[sid] / "runs").iterdir()
                    if p.name not in (rid, explo))[-1]
    rec = make_paper(project, studies=[sid],
                     figures={"ex": _fig(f"{sid}/{explo}", output="figures/ex.txt"),
                              "bad": _fig(f"{sid}/{failed}", output="figures/bad.txt")},
                     figure_command=[sys.executable],
                     files={"manuscript/main.md": "# t\n", "figures/fig1.py": SCRIPT})
    with pytest.raises(FigureError, match="exploratory"):
        figures.resolve_runs(project, rec, "ex")
    with pytest.raises(FigureError, match="failed"):
        figures.resolve_runs(project, rec, "bad")
    msgs = " ".join(f.message for f in _errors(project))
    assert explo in msgs and failed in msgs


def test_schematic_cannot_be_made(project):
    make_paper(project, figures={"sketch": {"output": "figures/sketch.svg",
                                            "schematic": True}},
               files={"manuscript/main.md": "# t\n", "figures/sketch.svg": "<svg/>"})
    with pytest.raises(FigureError, match="schematic"):
        make_figure(project, "paper-a", "sketch")
    with pytest.raises(FigureError, match="no figure"):
        make_figure(project, "paper-a", "nope")


def test_output_never_outside_figures(project):
    _setup(project)
    assert gitutil.is_clean(project.root)
    make_figure(project, "paper-a", "fig1")
    status = gitutil.git(project.root, "status", "--porcelain", "-uall").splitlines()
    paths = [ln[3:] for ln in status]
    assert paths and all(p.startswith("papers/paper-a/figures/") for p in paths), paths


# ---------------------------------------------------------------- the rule

def test_rule_undeclared_reference(project):
    _setup(project, manuscript="# t\n\n![one](../figures/fig1.txt)\n\n"
                           "![two](../figures/fig2.png)\n")
    make_figure(project, "paper-a", "fig1")
    errs = _errors(project)
    assert len(errs) == 1
    assert errs[0].path == "papers/paper-a/manuscript/main.md"
    assert errs[0].message == "line 5: figure figures/fig2.png is not declared in paper.yaml"


def test_rule_reference_matches_exact_path_with_or_without_extension(project):
    rec, _, _ = _setup(project, manuscript="# t\n\n![one](../figures/fig1)\n\n"
                                           "![two](fig1.txt)\n")
    assert figures.match_ref("figures/fig1", rec) == "fig1"
    assert figures.match_ref("figures/fig1.txt", rec) == "fig1"
    assert figures.match_ref("manuscript/fig1", rec) is None  # no bare-name fallback
    assert figures.match_ref("img/fig1.txt", rec) is None
    assert figures.match_ref("figures/fig2", rec) is None
    make_figure(project, "paper-a", "fig1")
    errs = _errors(project)
    assert [e.message for e in errs] == [
        "line 5: figure manuscript/fig1.txt is not declared in paper.yaml"]


def test_rule_script_naming_unlisted_study(project):
    rec, _, _ = _setup(project, script="# also see S-077\n" + SCRIPT)
    make_figure(project, "paper-a", "fig1")
    errs = _errors(project)
    assert [e.message for e in errs] == [
        "figures/fig1.py names S-077, which this paper does not list"]
    assert errs[0].path == "papers/paper-a/figures/fig1.py"


def _stale(project) -> bool:
    return any(e.message == "figure fig1 is missing or stale; run: demon figure paper-a fig1"
               for e in _errors(project))


def test_rule_stale_after_script_edit(project):
    rec, _, _ = _setup(project)
    make_figure(project, "paper-a", "fig1")
    assert not _stale(project)
    (rec.dir / "figures" / "fig1.py").write_text(SCRIPT + "# tweak\n", encoding="utf-8")
    assert _stale(project)


def test_rule_stale_after_figure_file_replaced(project):
    rec, _, _ = _setup(project)
    make_figure(project, "paper-a", "fig1")
    (rec.dir / "figures" / "fig1.txt").write_bytes(b"hand-drawn")
    assert _stale(project)


def test_rule_missing_sidecar(project):
    rec, _, _ = _setup(project)
    assert _stale(project)  # never made
    make_figure(project, "paper-a", "fig1")
    figures.prov_path(rec, "fig1").unlink()
    assert _stale(project)
    figures.prov_path(rec, "fig1").write_text("{not json", encoding="utf-8")
    assert _stale(project)


def test_rule_schematic_needs_no_provenance(project):
    make_paper(project, figures={"sketch": {"output": "figures/sketch.svg",
                                            "schematic": True}},
               files={"manuscript/main.md": "# t\n\n![s](../figures/sketch.svg)\n",
                      "figures/sketch.svg": "<svg/>"})
    assert _rule(project) == []


def test_rule_undeclared_image_warns(project):
    _setup(project, extra={"figures/old.png": "png", "figures/notes.txt": "n"})
    make_figure(project, "paper-a", "fig1")
    warns = [f for f in _rule(project) if f.level == "warning"]
    assert len(warns) == 1 and "figures/old.png" in warns[0].message


def test_rule_no_runs_warns(project):
    make_paper(project, figures={"f": {"output": "figures/f.txt",
                                       "script": "figures/f.py"}},
               figure_command=[sys.executable],
               files={"manuscript/main.md": "# t\n", "figures/f.py": SCRIPT})
    make_figure(project, "paper-a", "f")
    found = _rule(project)
    assert [f.level for f in found] == ["warning"]
    assert "declare its runs or mark it schematic" in found[0].message


def test_rule_missing_script(project):
    sid, rid = closed_study(project)
    make_paper(project, studies=[sid], figures={"fig1": _fig(f"{sid}/{rid}")},
               files={"manuscript/main.md": "# t\n"})
    assert any("figures/fig1.py" in e.message and "does not exist" in e.message
               for e in _errors(project))


def test_rule_skips_dropped_paper(project):
    rec, _, _ = _setup(project, manuscript="# t\n\n![x](../figures/nope.png)\n")
    text = (rec.dir / "paper.yaml").read_text(encoding="utf-8")
    (rec.dir / "paper.yaml").write_text(text.replace("status: draft", "status: dropped"),
                                        encoding="utf-8")
    assert get_paper(project, "paper-a").model.status == "dropped"
    assert _rule(project) == []


def test_rule_clean_after_make_figure(project):
    _setup(project)
    make_figure(project, "paper-a", "fig1")
    assert _rule(project) == []
    commit_all(project, "paper: figure")
    assert _rule(project) == []


def test_cli_makes_all_and_reports_failures(project, monkeypatch):
    sid, rid = closed_study(project)
    ref = f"{sid}/{rid}"
    make_paper(project, studies=[sid], figure_command=[sys.executable],
               figures={"a": _fig(ref, "figures/a.py", "figures/a.txt"),
                        "b": _fig(ref, "figures/b.py", "figures/b.txt"),
                        "s": {"output": "figures/s.svg", "schematic": True}},
               files={"manuscript/main.md": "# t\n", "figures/a.py": FAIL,
                      "figures/b.py": SCRIPT, "figures/s.svg": "<svg/>"})
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, ["figure", "paper-a"])
    assert r.exit_code == 1, r.output
    assert "error:" in r.output and "wrote papers/paper-a/figures/b.txt" in r.output
    assert "s.svg" not in r.output
    r = CliRunner().invoke(app, ["figure", "paper-a", "b"])
    assert r.exit_code == 0, r.output
    assert r.output.strip() == "wrote papers/paper-a/figures/b.txt"
    r = CliRunner().invoke(app, ["figure", "no-such-paper"])
    assert r.exit_code == 1 and "error:" in r.output


def test_modified_committed_output_is_error_before_running(project):
    marker = "import pathlib\npathlib.Path('MARKER').write_text('ran')\n"
    rec, sid, rid = _setup(project, script=marker + SCRIPT)
    (study_dirs(project)[sid] / "runs" / rid / "outputs" / "x.txt").write_text("9.999")
    with pytest.raises(FigureError) as e:
        make_figure(project, "paper-a", "fig1")
    assert str(e.value) == f"{sid}/{rid}: output x.txt does not match its recorded hash"
    assert not (project.root / "MARKER").exists()
    assert not (rec.dir / "figures" / "fig1.txt").exists()


def test_modified_store_object_is_error(project):
    project.config.large_file_bytes = 10
    rec, sid, rid = _setup(project, outputs={"big.txt": "0123456789abcdef"})
    meta = json.loads((study_dirs(project)[sid] / "runs" / rid / "metadata.json")
                      .read_text(encoding="utf-8"))
    obj = cache.object_path(project, meta["outputs"]["big.txt"])
    obj.chmod(0o644)
    obj.write_text("tampered!!!!!!!!")
    with pytest.raises(FigureError, match="big.txt does not match its recorded hash"):
        figures.figure_inputs(project, rec, "fig1")


def test_script_hashed_before_it_runs(project):
    # A script that rewrites itself: the sidecar records the bytes that ran.
    selfedit = ("import pathlib, sys\n"
                "p = pathlib.Path(sys.argv[0])\n"
                "p.write_text(p.read_text() + '# edited\\n')\n")
    rec, _, _ = _setup(project, script=selfedit + SCRIPT)
    ran = cache.file_sha256(rec.dir / "figures" / "fig1.py")
    make_figure(project, "paper-a", "fig1")
    prov = json.loads(figures.prov_path(rec, "fig1").read_text(encoding="utf-8"))
    assert prov["script_sha256"] == ran
    assert cache.file_sha256(rec.dir / "figures" / "fig1.py") != ran


def test_timeout_is_clean_error(project):
    rec, _, _ = _setup(project, script="import time\ntime.sleep(30)\n")
    data = read_yaml(rec.dir / "paper.yaml")
    data["figure_timeout"] = 1
    write_yaml(rec.dir / "paper.yaml", data)
    assert PaperMeta.model_fields["figure_timeout"].default == 600
    with pytest.raises(FigureError, match="timed out after 1 s"):
        make_figure(project, "paper-a", "fig1")
    assert not (rec.dir / "figures" / "fig1.txt").exists()


@pytest.mark.parametrize("fig", [
    {"output": "figures/fig1.py", "script": "figures/fig1.py"},
    {"output": "figures/fig1.prov.json", "script": "figures/fig1.py"},
    {"output": "figures/a.txt", "script": "figures/a.prov.json"},
])
def test_output_colliding_with_script_or_sidecar_refused(fig):
    with pytest.raises(ValidationError):
        Figure.model_validate(fig)


def test_output_equal_to_another_figures_script_refused():
    with pytest.raises(ValidationError, match="script"):
        PaperMeta.model_validate({"slug": "p", "figures": {
            "a": {"output": "figures/b.py", "script": "figures/a.py"},
            "b": {"output": "figures/b.txt", "script": "figures/b.py"}}})


def test_rule_loads_runs_once(project, monkeypatch):
    _setup(project)
    make_figure(project, "paper-a", "fig1")
    calls = []
    real = figures.load_runs
    monkeypatch.setattr(figures, "load_runs", lambda p: calls.append(1) or real(p))
    from maxwells_demon.checks import figures as rule
    assert rule.figures_rule(project) == []
    assert len(calls) == 1


@pytest.mark.skipif(os.name == "nt", reason="POSIX process groups")
def test_timeout_kills_the_whole_process_tree(project, tmp_path):
    pidfile = tmp_path / "grandchild.pid"
    script = ("import subprocess, sys, time, pathlib\n"
              "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
              f"pathlib.Path({str(pidfile)!r}).write_text(str(p.pid))\n"
              "time.sleep(60)\n")
    rec, _, _ = _setup(project, script=script)
    data = read_yaml(rec.dir / "paper.yaml")
    data["figure_timeout"] = 2
    write_yaml(rec.dir / "paper.yaml", data)
    with pytest.raises(FigureError, match="timed out"):
        make_figure(project, "paper-a", "fig1")
    pid = int(pidfile.read_text())
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            break
        time.sleep(0.1)
    else:
        os.kill(pid, 9)
        pytest.fail("grandchild survived the timeout")


@pytest.mark.parametrize("figs", [
    {"a": {"output": "figures/x.txt", "script": "figures/a.py"},
     "b": {"output": "figures/x.txt", "script": "figures/b.py"}},
    {"a": {"output": "figures/a.inputs.json", "script": "figures/a.py"}},
    {"a": {"output": "figures/a.txt", "script": "figures/a.inputs.json"}},
])
def test_duplicate_outputs_and_inputs_json_refused(figs):
    with pytest.raises(ValidationError):
        PaperMeta.model_validate({"slug": "p", "figures": figs})


# --- F-10: reproducible figure bytes ----------------------------------------

EPOCH_SCRIPT = ("import os, pathlib\n"
                "pathlib.Path(os.environ['DEMON_FIGURE_OUT']).write_text("
                "os.environ.get('SOURCE_DATE_EPOCH', 'unset'), encoding='utf-8')\n")


def _commit_time(project, sha):
    return gitutil.git(project.root, "show", "-s", "--format=%ct", sha)


def test_f10_figure_is_byte_reproducible(project, monkeypatch):
    monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)
    rec, sid, rid = _setup(project, script=EPOCH_SCRIPT)
    dest = make_figure(project, "paper-a", "fig1")
    first = dest.read_bytes()
    assert first != b"unset"
    time.sleep(1.1)
    assert make_figure(project, "paper-a", "fig1").read_bytes() == first


def test_f10_epoch_is_run_commit_committer_time(project, monkeypatch):
    monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)
    rec, sid, rid = _setup(project, script=EPOCH_SCRIPT)
    dest = make_figure(project, "paper-a", "fig1")
    run = figures.runs_by_ref(project)[f"{sid}/{rid}"]
    assert dest.read_text(encoding="utf-8") == _commit_time(project, run.model.commit)


def test_f10_users_source_date_epoch_is_kept(project, monkeypatch):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "12345")
    rec, sid, rid = _setup(project, script=EPOCH_SCRIPT)
    assert make_figure(project, "paper-a", "fig1").read_text(encoding="utf-8") == "12345"
