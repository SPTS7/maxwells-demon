"""The whole life cycle, end to end, through the CLI."""
import sys

from typer.testing import CliRunner

from maxwells_demon import gitutil
from maxwells_demon.approve import approve
from maxwells_demon.cli import app
from maxwells_demon.frontmatter import read_md, write_md, read_yaml
from maxwells_demon.model.study import StudyMeta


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

    # confirmatory run
    toy = ("import os,pathlib; "
           "pathlib.Path(os.environ['DEMON_RUN_DIR'], 'x.txt').write_text('1.234')")
    demon("run", "S-001", "--", sys.executable, "-c", toy)
    run_id = next((sdir / "runs").glob("R-*")).name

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

    # number quoted in a paper
    (project.root / "papers").mkdir(exist_ok=True)
    (project.root / "papers" / "demo.md").write_text(
        "We measure x = 1.23 [C-0001].\n", encoding="utf-8", newline="\n")
    demon("index")
    _commit_all(project, "paper: demo")
    out = demon("check")
    assert "0 errors" in out

    # tampering with the locked prediction is caught
    prereg.write_text(prereg.read_text() + "\nx = 9.99 after all\n", encoding="utf-8", newline="\n")
    out = demon("check", expect=1)
    assert "prereg-integrity" in out
    assert StudyMeta(**read_yaml(sdir / "study.yaml")).lock_hash is not None
