import json
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from maxwells_demon import cache, gitutil
from maxwells_demon.cli import app
from maxwells_demon.frontmatter import read_yaml
from maxwells_demon.lock import lock_study
from maxwells_demon.new import PREREG_HEADINGS, new_study
from maxwells_demon.runs import RunError, explore, run_study

SCRIPT = (
    "import os, pathlib\n"
    "pathlib.Path(os.environ['COUNTER']).open('a').write('x')\n"
    "d = pathlib.Path(os.environ['DEMON_RUN_DIR'])\n"
    "d.joinpath('out.txt').write_text(pathlib.Path(os.environ['DEMON_PARAMS']).read_text())\n"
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
def study(project):
    sdir = new_study(project, "demo", "Q-01")
    body = "\n".join(f"## {h}\n\nx = 1 within 0.1 ({h})\n" for h in PREREG_HEADINGS)
    (sdir / "prereg.md").write_text(body, encoding="utf-8", newline="\n")
    gitutil.commit(project.root, [sdir], "fill prereg", {})
    return sdir


@pytest.fixture
def locked(project, study):
    lock_study(project, "S-001")
    return study


def test_confirmatory_requires_lock(project, study, counter):
    with pytest.raises(RunError, match="lock"):
        run_study(project, "S-001", CMD)
    assert _count(counter) == 0


def test_confirmatory_requires_clean_tree(project, locked, counter):
    (project.root / "stray.txt").write_text("x")
    with pytest.raises(RunError, match="clean"):
        run_study(project, "S-001", CMD)
    assert _count(counter) == 0


def test_prereg_edit_after_lock_blocks(project, locked, counter):
    with (locked / "prereg.md").open("a", encoding="utf-8") as f:
        f.write(" ")
    gitutil.commit(project.root, [locked / "prereg.md"], "edit", {})
    with pytest.raises(RunError, match="amendment"):
        run_study(project, "S-001", CMD)
    assert _count(counter) == 0


def test_run_writes_metadata_and_trailer(project, locked, counter):
    meta = run_study(project, "S-001", CMD)
    found = gitutil.commits_with_trailer(project.root, "Demon-Run", meta.run_id)
    assert len(found) == 1
    assert meta.seed == 0 and meta.params["seed"] == 0
    assert meta.mode == "confirmatory" and meta.exit_code == 0 and not meta.dirty
    assert meta.lock_hash == read_yaml(locked / "study.yaml")["lock_hash"]
    assert set(meta.outputs) == {"out.txt"}
    rdir = locked / "runs" / meta.run_id
    assert (rdir / "metadata.json").is_file()
    assert (rdir / "outputs" / "out.txt").is_file()
    assert meta.commit != found[0]
    assert read_yaml(locked / "study.yaml")["status"] == "running"
    assert gitutil.is_clean(project.root)
    changed = gitutil.git(project.root, "show", "--name-only", "--format=", found[0])
    assert "study.yaml" in changed  # status bump rides in the single run commit


def test_second_identical_run_is_cache_hit(project, locked, counter, capsys):
    first = run_study(project, "S-001", CMD)
    second = run_study(project, "S-001", CMD)
    assert _count(counter) == 1
    assert second.cache_hit_of == first.run_id
    assert second.run_id != first.run_id
    assert second.outputs == first.outputs
    assert (locked / "runs" / second.run_id / "outputs" / "out.txt").is_file()
    assert "cache hit: reusing " + first.run_id in capsys.readouterr().out
    third = run_study(project, "S-001", CMD, no_cache=True)
    assert _count(counter) == 2 and third.cache_hit_of is None


def test_exploratory_cache_does_not_satisfy_confirmatory(project, study, counter):
    ex = run_study(project, "S-001", CMD, exploratory=True)
    assert ex.mode == "exploratory" and ex.lock_hash is None
    lock_study(project, "S-001")
    conf = run_study(project, "S-001", CMD)
    assert _count(counter) == 2
    assert conf.cache_hit_of is None and conf.mode == "confirmatory"
    assert conf.cache_key != ex.cache_key


def test_confirmatory_ignores_record_with_foreign_provenance(project, locked, counter):
    first = run_study(project, "S-001", CMD)
    forged = first.model_copy(update={"run_id": "R-forged", "lock_hash": None,
                                      "mode": "exploratory"})
    cache.record(project, forged)
    second = run_study(project, "S-001", CMD)
    assert _count(counter) == 2 and second.cache_hit_of is None


def test_exploratory_allows_dirty(project, study, counter):
    (project.root / "stray.txt").write_text("x")
    meta = run_study(project, "S-001", CMD, exploratory=True)
    assert meta.dirty is True
    assert (project.root / "stray.txt").exists()


def test_large_output_stays_in_store(project, locked, counter):
    project.config.large_file_bytes = 10
    big = [sys.executable, "-c",
           "import os,pathlib;pathlib.Path(os.environ['DEMON_RUN_DIR'],'big.bin')"
           ".write_bytes(b'x'*100)"]
    meta = run_study(project, "S-001", big)
    assert meta.stored_only == ["big.bin"] and "big.bin" in meta.outputs
    assert not (locked / "runs" / meta.run_id / "outputs" / "big.bin").exists()
    assert cache.object_path(project, meta.outputs["big.bin"]).is_file()
    hit = run_study(project, "S-001", big)
    assert hit.cache_hit_of == meta.run_id and hit.stored_only == ["big.bin"]


def test_failed_run_not_cached(project, locked, counter):
    bad = [sys.executable, "-c", "import sys; sys.exit(3)"]
    with pytest.raises(RunError):
        run_study(project, "S-001", bad)
    runs = [p for p in (locked / "runs").iterdir() if p.name.startswith("R-")]
    assert len(runs) == 1
    assert gitutil.commits_with_trailer(project.root, "Demon-Run", runs[0].name)
    assert '"exit_code": 3' in (runs[0] / "metadata.json").read_text()
    again = run_study(project, "S-001", CMD)
    assert again.cache_hit_of is None


def test_cli(project, locked, counter, monkeypatch):
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, ["run", "S-001", "--", *CMD])
    assert r.exit_code == 0, r.output
    r = CliRunner().invoke(app, ["run", "S-009", "--", *CMD])
    assert r.exit_code == 1 and "error:" in r.output


def test_other_study_never_hits_this_studys_cache(project, counter):
    ids = []
    for slug in ("one", "two"):
        sdir = new_study(project, slug, "Q-01")
        body = "\n".join(f"## {h}\n\nx = 1 within 0.1, same\n" for h in PREREG_HEADINGS)
        (sdir / "prereg.md").write_text(body, encoding="utf-8", newline="\n")
        gitutil.commit(project.root, [sdir], f"fill {slug}", {})
    lock_study(project, "S-001")
    first = run_study(project, "S-001", CMD)
    lock_study(project, "S-002")
    second = run_study(project, "S-002", CMD)
    assert _count(counter) == 2
    assert second.cache_hit_of is None and second.study == "S-002"
    assert first.cache_key != second.cache_key


def test_dirty_exploratory_never_uses_cache(project, study, counter):
    script = project.root / "s.py"
    script.write_text("import os,pathlib\npathlib.Path(os.environ['COUNTER']).open('a').write('x')\n")
    cmd = [sys.executable, "s.py"]
    run_study(project, "S-001", cmd, exploratory=True)
    script.write_text("import os,pathlib\npathlib.Path(os.environ['COUNTER']).open('a').write('xy')\n")
    meta = run_study(project, "S-001", cmd, exploratory=True)
    assert _count(counter) == 3 and meta.cache_hit_of is None and meta.dirty
    assert cache.lookup(project, meta.cache_key) is None


def test_commit_failure_rolls_back_but_keeps_outputs(project, locked, counter, monkeypatch):
    real_commit = gitutil.commit

    def failing(*a, **k):
        raise gitutil.GitError("simulated commit failure")

    monkeypatch.setattr(gitutil, "commit", failing)
    before = (locked / "study.yaml").read_bytes()
    with pytest.raises(RunError, match="failed-R-") as exc:
        run_study(project, "S-001", CMD)
    assert (locked / "study.yaml").read_bytes() == before
    assert [p for p in (locked / "runs").iterdir() if p.name.startswith("R-")] == []
    kept = [p for p in project.store_dir.iterdir()]
    assert len(kept) == 1 and kept[0].name.startswith("failed-R-")
    assert (kept[0] / "out.txt").is_file()
    assert str(kept[0]) in str(exc.value)
    assert gitutil.is_clean(project.root)
    assert not (project.root / ".demon" / "cache" / "index.jsonl").exists()
    monkeypatch.setattr(gitutil, "commit", real_commit)
    assert run_study(project, "S-001", CMD).cache_hit_of is None


def test_run_commit_skips_hooks(project, locked, counter):
    hook = project.root / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    meta = run_study(project, "S-001", CMD)
    assert (locked / "runs" / meta.run_id / "metadata.json").is_file()


def test_preflight_refuses_without_executing(project, study, counter):
    bad = project.root / "claims" / "C-0001.md"
    bad.parent.mkdir(exist_ok=True)
    bad.write_text("---\nid: C-0001\nstatus: nonsense\n---\n", encoding="utf-8")
    with pytest.raises(RunError, match="schema"):
        run_study(project, "S-001", CMD, exploratory=True)
    assert _count(counter) == 0
    assert not project.store_dir.exists() or list(project.store_dir.iterdir()) == []
    assert [p for p in (study / "runs").iterdir() if p.name.startswith("R-")] == []


def test_cli_preflight_prints_findings(project, study, counter, monkeypatch):
    monkeypatch.chdir(project.root)
    bad = project.root / "claims" / "C-0001.md"
    bad.write_text("---\nid: C-0001\nstatus: nonsense\n---\n", encoding="utf-8")
    r = CliRunner().invoke(app, ["run", "S-001", "--exploratory", "--", *CMD])
    assert r.exit_code == 1
    assert "ERROR schema claims/C-0001.md" in r.output
    assert _count(counter) == 0


def test_missing_executable_clean_error(project, study, monkeypatch):
    monkeypatch.chdir(project.root)
    r = CliRunner().invoke(app, ["run", "S-001", "--exploratory", "--",
                                 "definitely-not-a-real-program-xyz"])
    assert r.exit_code == 1, r.output
    assert "error:" in r.output and "definitely-not-a-real-program-xyz" in r.output
    assert "Traceback" not in r.output and isinstance(r.exception, SystemExit)
    assert not project.store_dir.exists() or list(project.store_dir.iterdir()) == []
    assert [p for p in (study / "runs").iterdir() if p.name.startswith("R-")] == []


RANDOM_BIG = [sys.executable, "-c",
              "import os,pathlib;pathlib.Path(os.environ['DEMON_RUN_DIR'],'big.bin')"
              ".write_bytes(os.urandom(100))"]


def test_no_cache_rerun_never_loses_referenced_large_output(project, locked, counter):
    import hashlib
    project.config.large_file_bytes = 10
    first = run_study(project, "S-001", RANDOM_BIG)
    second = run_study(project, "S-001", RANDOM_BIG, no_cache=True)
    h1, h2 = first.outputs["big.bin"], second.outputs["big.bin"]
    assert h1 != h2  # non-deterministic output
    for h in (h1, h2):
        obj = cache.object_path(project, h)
        assert obj.is_file() and hashlib.sha256(obj.read_bytes()).hexdigest() == h
    # the cache still serves the newest successful run with intact objects
    assert run_study(project, "S-001", RANDOM_BIG).cache_hit_of == second.run_id


def test_failed_command_keeps_outputs(project, locked, counter):
    project.config.large_file_bytes = 10
    bad = [sys.executable, "-c",
           "import os,pathlib,sys;pathlib.Path(os.environ['DEMON_RUN_DIR'],'big.bin')"
           ".write_bytes(b'y'*100);sys.exit(4)"]
    with pytest.raises(RunError, match="status 4") as exc:
        run_study(project, "S-001", bad)
    kept = [p for p in project.store_dir.iterdir() if p.name.startswith("failed-R-")]
    assert len(kept) == 1 and (kept[0] / "big.bin").read_bytes() == b"y" * 100
    assert str(kept[0]) in str(exc.value)
    assert not [p for p in project.store_dir.iterdir() if ".tmp-" in p.name]


def test_interrupted_command_parks_outputs(project, locked, counter, monkeypatch, capsys):
    from maxwells_demon import runs as runs_mod

    def interrupted(cmd, cwd, env, **streams):
        streams["stdout"].write(b"last words\n")
        Path(env["DEMON_RUN_DIR"], "partial.txt").write_text("half")
        raise KeyboardInterrupt

    from types import SimpleNamespace
    monkeypatch.setattr(runs_mod, "subprocess",
                        SimpleNamespace(run=interrupted, STDOUT=-2))
    with pytest.raises(KeyboardInterrupt):
        run_study(project, "S-001", CMD)
    kept = [p for p in project.store_dir.iterdir() if p.name.startswith("interrupted-")]
    assert len(kept) == 1 and (kept[0] / "partial.txt").read_text() == "half"
    assert (kept[0] / "console.log").read_bytes() == b"last words\n"
    assert str(kept[0]) in capsys.readouterr().err
    assert not [p for p in project.store_dir.iterdir() if ".tmp-" in p.name]


def test_file_sha256_streams(tmp_path):
    import hashlib
    f = tmp_path / "x"
    f.write_bytes(b"ab" * (3 << 20))
    assert cache.file_sha256(f) == hashlib.sha256(f.read_bytes()).hexdigest()


def _run_outputs(project):
    from maxwells_demon.checks import run_checks
    return [f for f in run_checks(project, fast=True) if f.rule == "run-outputs"]


def test_run_outputs_rule_flags_modified_missing_and_extra(project, locked, counter):
    meta = run_study(project, "S-001", CMD)
    out = locked / "runs" / meta.run_id / "outputs"
    assert _run_outputs(project) == []
    (out / "out.txt").write_text("tampered\n")
    gitutil.commit(project.root, [out], "edit output", {})
    f = _run_outputs(project)
    assert len(f) == 1 and f[0].level == "error" and "out.txt" in f[0].message
    (out / "out.txt").unlink()
    (out / "extra.txt").write_text("x")
    msgs = " ".join(x.message for x in _run_outputs(project))
    assert "missing" in msgs and "extra.txt" in msgs


def test_run_outputs_bytes_are_exact_in_git(project, locked, counter):
    crlf = [sys.executable, "-c",
            "import os,pathlib;pathlib.Path(os.environ['DEMON_RUN_DIR'],'o.txt')"
            ".write_bytes(b'a\\r\\nb\\r\\n')"]
    meta = run_study(project, "S-001", crlf)
    rel = (locked / "runs" / meta.run_id / "outputs" / "o.txt").relative_to(project.root)
    assert gitutil.show_bytes(project.root, "HEAD", rel.as_posix()) == b"a\r\nb\r\n"
    assert "studies/*/runs/** -text" in (project.root / ".gitattributes").read_text()
    assert _run_outputs(project) == []


def test_dirty_tree_error_lists_paths(project, locked, counter):
    for i in range(12):
        (project.root / f"stray{i:02d}.txt").write_text("x")
    with pytest.raises(RunError) as exc:
        run_study(project, "S-001", CMD)
    msg = str(exc.value)
    assert "stray00.txt" in msg and "stray09.txt" in msg
    assert "stray10.txt" not in msg and "2 more" in msg


# --- F-07: demon run --verify ---------------------------------------------------

DET_CMD = [sys.executable, "-c",
           "import os, pathlib\n"
           "d = pathlib.Path(os.environ['DEMON_RUN_DIR'])\n"
           "d.joinpath('a.txt').write_text('same')\n"
           "d.joinpath('sub').mkdir(); d.joinpath('sub', 'b.txt').write_text('also')\n"]
RAND_CMD = [sys.executable, "-c",
            "import os, pathlib, time\n"
            "pathlib.Path(os.environ['DEMON_RUN_DIR'], 'a.txt').write_text(str(time.time_ns()))\n"]


def _commits(project):
    return int(gitutil.git(project.root, "rev-list", "--count", "HEAD"))


def _verify(project, *args, monkeypatch=None):
    import os
    old = os.getcwd()
    os.chdir(project.root)
    try:
        return CliRunner().invoke(app, ["run", *args])
    finally:
        os.chdir(old)


def _run_dirs(locked):
    return sorted(p.name for p in (locked / "runs").iterdir())


def test_f07_verify_reproduces(project, locked):
    meta = run_study(project, "S-001", DET_CMD)
    n, dirs = _commits(project), _run_dirs(locked)
    store = sorted(p.name for p in project.store_dir.rglob("*"))
    res = _verify(project, "--verify", meta.run_id)
    assert res.exit_code == 0, res.output
    assert "ok a.txt" in res.output and "ok sub/b.txt" in res.output
    assert f"{meta.run_id} reproduces: 2/2 outputs identical" in res.output
    assert _commits(project) == n and _run_dirs(locked) == dirs
    assert sorted(p.name for p in project.store_dir.rglob("*")) == store
    assert gitutil.is_clean(project.root)


def test_f07_verify_detects_difference(project, locked):
    meta = run_study(project, "S-001", RAND_CMD)
    n = _commits(project)
    res = _verify(project, "--verify", meta.run_id)
    assert res.exit_code == 1
    assert "differs a.txt" in res.output and "does not reproduce" in res.output
    assert _commits(project) == n


def test_f07_verify_leaves_dirty_tree_untouched(project, locked, counter):
    meta = run_study(project, "S-001", CMD)
    stray = project.root / "stray.txt"
    stray.write_text("x")
    tracked = locked / "params.yaml"
    tracked.write_text(tracked.read_text() + "edited: 1\n", encoding="utf-8")
    before = gitutil.git(project.root, "status", "--porcelain")
    res = _verify(project, "--verify", meta.run_id)
    assert res.exit_code == 0, res.output
    assert "reproduces" in res.output
    assert stray.read_text() == "x" and "edited: 1" in tracked.read_text()
    assert gitutil.git(project.root, "status", "--porcelain") == before
    assert _count(counter) == 2


def _worktrees(project):
    return gitutil.git(project.root, "worktree", "list").splitlines()


def test_f11_verify_after_later_commits(project, locked):
    meta = run_study(project, "S-001", DET_CMD)
    other = project.root / "notes.txt"
    other.write_text("unrelated")
    gitutil.commit(project.root, [other], "unrelated change", {})
    params = locked / "params.yaml"
    params.write_text(params.read_text() + "extra: 1\n", encoding="utf-8")
    gitutil.commit(project.root, [params], "change params", {})
    n, dirs = _commits(project), _run_dirs(locked)
    res = _verify(project, "--verify", meta.run_id)
    assert res.exit_code == 0, res.output
    assert f"{meta.run_id} reproduces: 2/2 outputs identical" in res.output
    assert "note:" not in res.output
    assert _commits(project) == n and _run_dirs(locked) == dirs
    assert len(_worktrees(project)) == 1


def test_f11_verify_uses_params_of_the_run_commit(project, locked, counter):
    meta = run_study(project, "S-001", CMD)
    params = locked / "params.yaml"
    params.write_text(params.read_text() + "extra: 1\n", encoding="utf-8")
    gitutil.commit(project.root, [params], "change params", {})
    res = _verify(project, "--verify", meta.run_id)
    assert res.exit_code == 0, res.output  # out.txt is a copy of the params at the run commit


def test_f11_verify_leaves_no_worktree(project, locked):
    meta = run_study(project, "S-001", DET_CMD)
    assert _verify(project, "--verify", meta.run_id).exit_code == 0
    assert len(_worktrees(project)) == 1
    bad = run_study(project, "S-001", DET_CMD, no_cache=True)
    mpath = locked / "runs" / bad.run_id / "metadata.json"
    data = json.loads(mpath.read_text())
    data["command"] = [sys.executable, "-c", "raise SystemExit(3)"]
    mpath.write_text(json.dumps(data))
    gitutil.commit(project.root, [mpath], "tamper", {})
    res = _verify(project, "--verify", bad.run_id)
    assert res.exit_code == 1 and "does not reproduce" in res.output
    assert len(_worktrees(project)) == 1


def test_f11_verify_notes_env_difference(project, locked, monkeypatch):
    meta = run_study(project, "S-001", DET_CMD)
    monkeypatch.setattr(cache, "env_hash", lambda p: "f" * 64)
    res = _verify(project, "--verify", meta.run_id)
    assert res.exit_code == 0, res.output
    assert f"note: environment differs from the run's ({meta.env_hash[:8]} vs ffffffff)" \
        in res.output
    assert "note: inputs at" in res.output
    assert "reproduces" in res.output
    assert len(_worktrees(project)) == 1


def test_f11_verify_missing_commit_refused(project, locked, counter):
    meta = run_study(project, "S-001", CMD)
    mpath = locked / "runs" / meta.run_id / "metadata.json"
    data = json.loads(mpath.read_text())
    data["commit"] = "0" * 40
    mpath.write_text(json.dumps(data))
    gitutil.commit(project.root, [mpath], "tamper", {})
    res = _verify(project, "--verify", meta.run_id)
    assert res.exit_code == 1
    assert (f"{'0' * 40} is not in this repository; fetch the full history "
            f"(git fetch --unshallow) to verify {meta.run_id}") in res.output
    assert _count(counter) == 1
    assert len(_worktrees(project)) == 1


@pytest.mark.parametrize("extra", [["--exploratory"], ["--no-cache"], ["S-001"],
                                   ["S-001", "--", "echo", "hi"]])
def test_f07_verify_argument_combinations(project, locked, extra):
    res = _verify(project, "--verify", "R-x", *extra)
    assert res.exit_code == 1 and "--verify takes only a run ID" in res.output


# --- console.log: what the command printed -------------------------------------

PRINTS = [sys.executable, "-c",
          "import sys\nfor i in range(60): print(f'line {i:02d}')\n"
          "print('\u03c3 on stderr', file=sys.stderr)"]


def _printed(rdir):
    return (rdir / "console.log").read_bytes().decode("utf-8").splitlines()


def test_run_saves_console_log_and_shows_the_tail(project, locked, capsys):
    meta = run_study(project, "S-001", PRINTS)
    rdir = locked / "runs" / meta.run_id
    assert _printed(rdir) == [f"line {i:02d}" for i in range(60)] + ["\u03c3 on stderr"]
    assert meta.outputs == {} and gitutil.is_clean(project.root)
    shown = capsys.readouterr().out.splitlines()
    assert "line 21" in shown and "line 20" not in shown  # the last 40 lines
    assert str(rdir / "console.log") in shown[-1]


def test_terminal_run_shows_all_output(project, locked, capsys, monkeypatch):
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    run_study(project, "S-001", PRINTS)
    shown = capsys.readouterr().out.splitlines()
    assert shown.count("line 00") == 1 and shown.count("line 59") == 1


def test_failed_run_keeps_its_console_log(project, locked, capsys):
    bad = [sys.executable, "-c", "print('why it failed'); raise SystemExit(3)"]
    with pytest.raises(RunError, match="status 3"):
        run_study(project, "S-001", bad)
    (rdir,) = [p for p in (locked / "runs").iterdir() if p.name.startswith("R-")]
    assert _printed(rdir) == ["why it failed"]
    assert "why it failed" in capsys.readouterr().out


def test_large_console_log_is_not_committed(project, locked, capsys):
    project.config.large_file_bytes = 10
    meta = run_study(project, "S-001", PRINTS)
    assert not (locked / "runs" / meta.run_id / "console.log").exists()
    kept = project.store_dir / f"console-{meta.run_id}.log"
    assert b"line 00" in kept.read_bytes() and str(kept) in capsys.readouterr().out
    assert gitutil.is_clean(project.root)


@pytest.mark.parametrize("large", [False, True])
def test_explore_saves_console_log(project, capsys, large):
    if large:
        project.config.large_file_bytes = 10
    meta = explore(project, PRINTS)
    log = (project.store_dir / f"console-{meta.run_id}.log" if large
           else project.root / "explore" / meta.run_id / "console.log")
    assert b"line 59" in log.read_bytes() and str(log) in capsys.readouterr().out
    tracked = gitutil.git(project.root, "ls-files", "explore")
    assert ("console.log" in tracked) is not large
