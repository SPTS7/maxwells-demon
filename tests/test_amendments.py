import json
import sys

import pytest

from maxwells_demon import cache, gitutil
from maxwells_demon.checks import run_checks
from maxwells_demon.lock import lock_amendment, lock_study, prereg_hash
from maxwells_demon.model.run import RunMetadata
from maxwells_demon.new import PREREG_HEADINGS, new_study
from maxwells_demon.runs import RunError, run_study

SCRIPT = (
    "import os, pathlib\n"
    "pathlib.Path(os.environ['COUNTER']).open('a').write('x')\n"
    "d = pathlib.Path(os.environ['DEMON_RUN_DIR'])\n"
    "d.joinpath('out.txt').write_text('r')\n"
)
CMD = [sys.executable, "-c", SCRIPT]


@pytest.fixture
def counter(tmp_path, monkeypatch):
    c = tmp_path / "counter.txt"
    monkeypatch.setenv("COUNTER", str(c))
    return c


def _count(c):
    return len(c.read_text()) if c.exists() else 0


@pytest.fixture
def locked(project):
    sdir = new_study(project, "demo", "Q-01")
    body = "\n".join(f"## {h}\n\nx = 1 within 0.1 ({h})\n" for h in PREREG_HEADINGS)
    (sdir / "prereg.md").write_text(body, encoding="utf-8", newline="\n")
    gitutil.commit(project.root, [sdir], "fill prereg", {})
    lock_study(project, "S-001")
    return sdir


def _amend(project, sdir, n=1, text="we now predict more\n"):
    f = sdir / "amendments" / f"A-{n:02d}-2026-12-09.md"
    f.write_text(text, encoding="utf-8", newline="\n")
    lock_amendment(project, "S-001", f, results_seen=False)
    return f


def test_run_records_locked_amendments(project, locked, counter):
    f = _amend(project, locked)
    meta = run_study(project, "S-001", CMD)
    assert meta.amendments == [f"A-01:{prereg_hash(f)}"]
    stored = json.loads((locked / "runs" / meta.run_id / "metadata.json").read_text())
    assert stored["amendments"] == meta.amendments


def test_exploratory_run_records_no_amendments(project, locked, counter):
    _amend(project, locked)
    assert run_study(project, "S-001", CMD, exploratory=True).amendments == []


def test_amendment_changes_cache_key(project, locked, counter):
    first = run_study(project, "S-001", CMD)
    _amend(project, locked)
    second = run_study(project, "S-001", CMD)
    assert _count(counter) == 2
    assert second.cache_hit_of is None and second.cache_key != first.cache_key
    third = run_study(project, "S-001", CMD)
    assert _count(counter) == 2 and third.cache_hit_of == second.run_id


def test_edited_locked_amendment_blocks_run(project, locked, counter):
    f = _amend(project, locked)
    f.write_text("quietly changed\n", encoding="utf-8", newline="\n")
    gitutil.commit(project.root, [f], "edit amendment", {})
    with pytest.raises(RunError, match=r"amendment A-01 changed since lock"):
        run_study(project, "S-001", CMD)
    assert _count(counter) == 0


def test_missing_locked_amendment_blocks_run(project, locked, counter):
    f = _amend(project, locked)
    f.unlink()
    gitutil.commit(project.root, [f], "rm amendment", {})
    with pytest.raises(RunError, match=r"amendment A-01 changed since lock"):
        run_study(project, "S-001", CMD)


def test_cache_hit_with_other_amendments_is_discarded(project, locked, counter):
    first = run_study(project, "S-001", CMD)
    cache.record(project, first.model_copy(update={"run_id": "R-forged",
                                                   "amendments": ["A-01:abc"]}))
    second = run_study(project, "S-001", CMD)
    assert _count(counter) == 2 and second.cache_hit_of is None  # forged hit discarded
    assert second.amendments == []


def test_old_metadata_without_amendments_loads():
    data = dict(run_id="R-1", study="S-001", mode="exploratory", command=["x"],
                commit="c", dirty=False, env_hash="e", cache_key="k",
                started="s", finished="f", exit_code=0)
    assert RunMetadata(**data).amendments == []


def test_run_with_unknown_amendment_flagged(project, locked, counter):
    meta = run_study(project, "S-001", CMD)
    mpath = locked / "runs" / meta.run_id / "metadata.json"
    data = json.loads(mpath.read_text())
    data["amendments"] = ["A-09:deadbeef"]
    mpath.write_text(json.dumps(data), encoding="utf-8")
    msgs = [f.message for f in run_checks(project, fast=True) if f.rule == "run-metadata"]
    assert f"run {meta.run_id} records amendments the study does not have" in msgs


def test_run_with_prefix_of_amendments_ok(project, locked, counter):
    run_study(project, "S-001", CMD)
    _amend(project, locked)
    assert not [f for f in run_checks(project, fast=True) if f.rule == "run-metadata"]
