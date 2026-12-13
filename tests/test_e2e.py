"""The whole life cycle, end to end, through the CLI."""
import json
import sys

import pytest

from typer.testing import CliRunner

from maxwells_demon import gitutil
from maxwells_demon.approve import approve
from maxwells_demon.checks.claims import claim_approved
from maxwells_demon.cli import app
from maxwells_demon.frontmatter import read_md, read_yaml, write_md
from maxwells_demon.lock import prereg_hash

pytestmark = pytest.mark.slow


class FakeTTY:
    def isatty(self):
        return True


def _commit_all(project, msg="wip"):
    gitutil.git(project.root, "add", "-A")
    gitutil.git(project.root, "commit", "-q", "-m", msg)


def test_full_cycle(project, monkeypatch):
    monkeypatch.chdir(project.root)
    runner = CliRunner()

    def demon(*args, expect=0):
        r = runner.invoke(app, list(args))
        assert r.exit_code == expect, f"demon {' '.join(args)} -> {r.exit_code}\n{r.output}"
        return r.output

    # plan question Q-01 comes from the fixture; study + locked prediction
    demon("new", "study", "toy", "--question", "Q-01")
    sdir = next((project.root / "studies").glob("S-001-*"))
    prereg = sdir / "prereg.md"
    prereg.write_text(
        "## Hypothesis\n\nx is 1.234.\n\n## Measured quantity\n\nx\n\n"
        "## Predictions\n\nx = 1.23 +- 0.01\n\n## Falsification criterion\n\n"
        "x outside 1.20-1.26\n\n## Analysis plan\n\nread x\n\n## Stopping rules\n\nsingle run\n",
        encoding="utf-8", newline="\n")
    _commit_all(project, "study: toy prereg")
    demon("lock", "S-001")

    # a locked amendment before any result
    amend = sdir / "amendments" / "A-01-2026-12-09.md"
    amend.parent.mkdir(exist_ok=True)
    amend.write_text("Read x to four digits.\n", encoding="utf-8", newline="\n")
    demon("lock", "S-001", "--amendment", str(amend))

    # confirmatory run: records the amendment it ran under
    toy = ("import os,pathlib; "
           "pathlib.Path(os.environ['DEMON_RUN_DIR'], 'x.txt').write_text('1.234')")
    demon("run", "S-001", "--", sys.executable, "-c", toy)
    run_id = next((sdir / "runs").glob("R-*")).name
    run_meta = json.loads((sdir / "runs" / run_id / "metadata.json").read_text())
    assert run_meta["amendments"] == [f"A-01:{prereg_hash(amend)}"]

    # claim backed by the run
    demon("new", "claim", "x equals 1.234")
    cpath = project.root / "claims" / "C-0001.md"
    meta, body = read_md(cpath)
    meta["status"] = "measured"
    meta["values"] = {"x": 1.234}
    meta["source"] = {"study": "S-001", "run": run_id}
    write_md(cpath, meta, body)
    _commit_all(project, "claim: C-0001")  # allowed: pending

    # review, then human approval
    demon("new", "review", "C-0001", "--level", "L1")
    rpath = next((sdir / "reviews").glob("RV-*-C-0001.md"))
    rmeta, rbody = read_md(rpath)
    rmeta["result"] = "passed"
    write_md(rpath, rmeta, rbody)
    _commit_all(project, "review: C-0001 passed")
    approve(project, "C-0001", stdin=FakeTTY(), input_fn=lambda _: "yes")
    assert claim_approved(project, "C-0001")

    # number quoted in a paper
    (project.root / "papers").mkdir(exist_ok=True)
    (project.root / "papers" / "demo.md").write_text(
        "We measure x = 1.23 [C-0001].\n", encoding="utf-8", newline="\n")
    demon("index")
    _commit_all(project, "paper: demo")
    out = demon("check")
    assert "0 errors" in out

    # close the study: verdict, review, close, human approval
    (sdir / "verdict.md").write_text("# Verdict\n\nSupported: x = 1.234 as predicted.\n",
                                     encoding="utf-8", newline="\n")
    _commit_all(project, "study: toy verdict")
    demon("study", "analysed", "S-001", "--verdict", "supported")
    demon("new", "review", "S-001", "--level", "L1")
    srv = next((sdir / "reviews").glob("RV-*-S-001.md"))
    smeta, sbody = read_md(srv)
    smeta["result"] = "passed"
    write_md(srv, smeta, sbody)
    _commit_all(project, "review: S-001 passed")
    demon("study", "reviewed", "S-001")
    assert "demon approve S-001" in demon("study", "close", "S-001")
    approve(project, "S-001", stdin=FakeTTY(), input_fn=lambda _: "yes")
    study = read_yaml(sdir / "study.yaml")
    assert study["status"] == "closed" and study["verdict"] == "supported"
    out = demon("check")
    assert "0 errors" in out and "promotion" not in out

    # tampering with the locked prediction is caught
    prereg.write_text(prereg.read_text() + "\nx = 9.99 after all\n", encoding="utf-8", newline="\n")
    out = demon("check", expect=1)
    assert "prereg-integrity" in out


def test_full_cycle_with_real_hook(project, monkeypatch):
    import os
    import shutil
    from pathlib import Path

    import pytest

    from maxwells_demon.scaffold import install_git_hook

    bindir = Path(sys.executable).parent
    if shutil.which("demon", path=str(bindir)) is None:
        pytest.skip("demon console script not installed next to the interpreter")
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ.get('PATH', '')}")
    if not install_git_hook(project):
        pytest.skip("hook not installable here (shared core.hooksPath?)")
    monkeypatch.chdir(project.root)
    runner = CliRunner()

    def demon(*args):
        r = runner.invoke(app, list(args))
        assert r.exit_code == 0, f"demon {' '.join(args)} -> {r.exit_code}\n{r.output}"
        return r.output

    def commit(msg):  # a user commit: goes through the real hook
        gitutil.git(project.root, "add", "-A")
        gitutil.git(project.root, "commit", "-q", "-m", msg)

    demon("new", "study", "toy", "--question", "Q-01")
    sdir = next((project.root / "studies").glob("S-001-*"))
    (sdir / "prereg.md").write_text(
        "## Hypothesis\n\nh\n\n## Measured quantity\n\nx\n\n## Predictions\n\n1\n\n"
        "## Falsification criterion\n\nf = 1 fails\n\n## Analysis plan\n\na\n\n## Stopping rules\n\ns\n",
        encoding="utf-8", newline="\n")
    commit("study: toy")
    demon("lock", "S-001")
    toy = ("import os,pathlib; "
           "pathlib.Path(os.environ['DEMON_RUN_DIR'], 'x.txt').write_text('1.5')")
    demon("run", "S-001", "--", sys.executable, "-c", toy)
    run_id = next((sdir / "runs").glob("R-*")).name

    (project.root / "scratch.txt").write_text("dirty", encoding="utf-8")
    demon("run", "S-001", "--exploratory", "--", sys.executable, "-c", toy)
    (project.root / "scratch.txt").unlink()
    assert len(list((sdir / "runs").glob("R-*"))) == 2

    demon("new", "claim", "x is 1.5")
    cpath = project.root / "claims" / "C-0001.md"
    meta, body = read_md(cpath)
    meta.update(status="measured", values={"x": 1.5}, source={"study": "S-001", "run": run_id})
    write_md(cpath, meta, body)
    demon("index")
    commit("claim: C-0001")
    demon("new", "review", "C-0001", "--level", "L1")
    rpath = next((sdir / "reviews").glob("RV-*-C-0001.md"))
    rmeta, rbody = read_md(rpath)
    rmeta["result"] = "passed"
    write_md(rpath, rmeta, rbody)
    commit("review: C-0001 passed")
    approve(project, "C-0001", stdin=FakeTTY(), input_fn=lambda _: "yes")
    assert claim_approved(project, "C-0001")
    assert all((d / "metadata.json").is_file() for d in (sdir / "runs").glob("R-*"))
    assert gitutil.is_clean(project.root)
    assert "0 errors" in demon("check")
