"""Run a study command with provenance, going through the content-addressed cache."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from maxwells_demon import cache, gitutil
from maxwells_demon.checks import run_checks
from maxwells_demon.frontmatter import read_yaml, write_yaml
from maxwells_demon.lock import prereg_hash
from maxwells_demon.model.run import RunMetadata
from maxwells_demon.model.study import StudyMeta
from maxwells_demon.project import Project

TRAILER = "Demon-Run"
CONSOLE_LOG = "console.log"
TAIL_LINES = 40
TAIL_BYTES = 16384  # bounds a tail made of very long lines


class RunError(RuntimeError):
    """A run precondition failed, or the command failed."""


def _study_dir(project: Project, study_id: str) -> Path:
    for d in sorted(project.studies_dir.glob(f"{study_id}-*")):
        if d.is_dir():
            return d
    raise RunError(f"no study folder for {study_id}")


def _hash_outputs(out_dir: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for f in sorted(out_dir.rglob("*")):
        if f.is_file():
            result[f.relative_to(out_dir).as_posix()] = cache.file_sha256(f)
    return result


def _emit(data: bytes) -> None:
    """Pass the command's bytes on unchanged; the console encoding never matters."""
    sys.stdout.flush()
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()


def _execute(command: list[str], cwd: Path, env: dict[str, str], log: Path) -> int:
    """Run `command` with stdout and stderr together in `log`; on a terminal also show
    them as they arrive. A file, not a pipe: a child left running cannot hang the run."""
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("PYTHONUNBUFFERED", "1")
    done = threading.Event()
    with log.open("wb") as out, log.open("rb") as back:
        def echo() -> None:
            while True:
                last = done.is_set()
                if data := back.read():
                    _emit(data)
                if last:
                    return
                done.wait(0.1)

        live = threading.Thread(target=echo, daemon=True) if sys.stdout.isatty() else None
        if live is not None:
            live.start()
        try:
            return subprocess.run(command, cwd=cwd, env=env, stdout=out,
                                  stderr=subprocess.STDOUT).returncode
        finally:
            done.set()
            if live is not None:
                live.join()


def _file_log(project: Project, log: Path, rdir: Path, run_id: str) -> Path:
    """The log goes into the run folder, or into the store when too large for git."""
    big = log.stat().st_size > project.config.large_file_bytes
    dest = project.store_dir / f"console-{run_id}.log" if big else rdir / CONSOLE_LOG
    if dest != log:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(log, dest)
    return dest


def _report_log(project: Project, log: Path) -> None:
    """Off a terminal (an agent), show the last lines and where the whole log is."""
    size = log.stat().st_size
    big = size > project.config.large_file_bytes
    note = " (over large_file_bytes, not committed)" if big else ""
    if not sys.stdout.isatty():
        with log.open("rb") as f:
            f.seek(max(0, size - TAIL_BYTES))
            tail = b"".join(f.read().splitlines(keepends=True)[-TAIL_LINES:])
        if tail and not tail.endswith(b"\n"):
            tail += b"\n"
        _emit(tail)
    elif not big:
        return  # already shown live, and the log sits in the run folder
    print(f"console output: {log}{note}")


def _park_interrupted(project: Project, tmp: Path, key: str) -> Path | None:
    """The command was interrupted: drop an empty output dir, else keep it and say where."""
    if not any(tmp.iterdir()):
        shutil.rmtree(tmp, ignore_errors=True)
        return None
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    dest = project.store_dir / f"interrupted-{stamp}-{key[:6]}"
    n = 1
    while dest.exists():
        dest = project.store_dir / f"interrupted-{stamp}-{key[:6]}-{n}"
        n += 1
    tmp.rename(dest)
    print(f"run interrupted; partial outputs kept in {dest}", file=sys.stderr)
    return dest


def _new_run_id(sdir: Path, key: str) -> str:
    t = datetime.now(timezone.utc)
    while True:
        rid = f"R-{t.strftime('%Y%m%d-%H%M%S')}-{key[:6]}"
        if not (sdir / "runs" / rid).exists():
            return rid
        t += timedelta(seconds=1)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def run_study(project: Project, study_id: str, command: list[str],
              exploratory: bool = False, no_cache: bool = False) -> RunMetadata:
    sdir = _study_dir(project, study_id)
    root = project.root
    meta_path = sdir / "study.yaml"
    study = StudyMeta(**read_yaml(meta_path))
    if not command:
        raise RunError("no command given")

    lock_hash: str | None = None
    amendments: list[str] = []
    if exploratory:
        dirty = not gitutil.is_clean(root)
    else:
        if study.lock_hash is None:
            raise RunError(f"{study_id} is not locked; run `demon lock {study_id}` first")
        if study.mode != "confirmatory":
            raise RunError(f"{study_id} is an exploratory study; use --exploratory")
        if prereg_hash(sdir / "prereg.md") != study.lock_hash:
            raise RunError("prereg.md changed since lock — write an amendment")
        for a in study.amendments:
            files = sorted((sdir / "amendments").glob(f"{a.id}-*.md"))
            if len(files) != 1 or prereg_hash(files[0]) != a.hash:
                raise RunError(f"amendment {a.id} changed since lock — write a new amendment")
            amendments.append(f"{a.id}:{a.hash}")
        status = gitutil.git(root, "status", "--porcelain")
        if status:
            lines = status.splitlines()
            shown = "\n".join(f"  {ln}" for ln in lines[:10])
            more = f"\n  ... and {len(lines) - 10} more" if len(lines) > 10 else ""
            raise RunError("working tree is not clean; commit or stash before a "
                           f"confirmatory run:\n{shown}{more}")
        lock_hash = study.lock_hash
        dirty = False

    # Preflight: the run commit skips the pre-commit hook, so refuse up front (before
    # anything executes) if the tree would fail it; finished results are never at risk.
    errors = [f for f in run_checks(project, fast=True) if f.level == "error"]
    if errors:
        lines = "\n".join(f"{f.level.upper()} {f.rule} {f.path}: {f.message}" for f in errors)
        raise RunError("`demon check --fast` fails; fix these before running "
                       "(nothing was executed):\n" + lines)

    params_path = sdir / "params.yaml"
    params = read_yaml(params_path) if params_path.is_file() else {}
    seed = params.get("seed")
    code_commit = gitutil.head(root)
    env_digest = cache.env_hash(project)
    key = cache.cache_key(project, command, params, lock_hash, study_id, env_digest,
                          amendments)
    mode = "exploratory" if exploratory else "confirmatory"
    large = project.config.large_file_bytes
    started = _now()

    # A dirty tree can't be keyed reliably (untracked files, binary edits): never
    # look up or record; a false hit is worse than a rerun.
    use_cache = not no_cache and not dirty
    hit = cache.lookup(project, key) if use_cache else None
    # Defence in depth: provenance must match whatever the key says, and the
    # stored bytes must still be the ones that were recorded.
    if hit is not None and (hit.lock_hash != lock_hash or hit.mode != mode
                            or hit.amendments != amendments
                            or hit.study != study_id
                            or not cache.objects_intact(project, hit.outputs)):
        hit = None

    exit_code = 0
    tmp: Path | None = None
    log: Path | None = None  # what the command printed; None on a cache hit
    if hit is not None:
        print(f"cache hit: reusing {hit.run_id}")
        outputs = dict(hit.outputs)
        sources = {rel: cache.object_path(project, h) for rel, h in outputs.items()}
    else:
        project.store_dir.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix=f"{key}.tmp-", dir=project.store_dir))
        env = dict(os.environ, DEMON_PARAMS=str(params_path.resolve()),
                   DEMON_RUN_DIR=str(tmp.resolve()), DEMON_STUDY=study_id)
        fd, name = tempfile.mkstemp(prefix=f"{key}.log-", suffix=".log", dir=project.store_dir)
        os.close(fd)
        log = Path(name)
        try:
            exit_code = _execute(command, root, env, log)
        except OSError as e:  # missing or non-executable program: nothing ran
            shutil.rmtree(tmp, ignore_errors=True)
            log.unlink(missing_ok=True)
            raise RunError(f"cannot execute {command[0]!r}: {e.strerror or e}") from e
        except BaseException:  # Ctrl-C or another interruption: keep what was written
            printed = None
            if log.stat().st_size:  # moved in first, so it is parked with the outputs
                own = tmp / CONSOLE_LOG  # never overwrite an output of the same name
                printed = tmp / ("demon-console.log" if own.exists() else CONSOLE_LOG)
                shutil.move(log, printed)
            log.unlink(missing_ok=True)
            parked = _park_interrupted(project, tmp, key)
            if printed is not None and parked is not None:
                _report_log(project, parked / printed.name)
            raise
        outputs = _hash_outputs(tmp)
        sources = {rel: tmp / rel for rel in outputs}

    big = sorted(rel for rel in outputs if sources[rel].stat().st_size > large)
    if exit_code != 0:
        # A failed run records only its small outputs; everything stays in failed-<run_id>/.
        outputs = {r: h for r, h in outputs.items() if r not in big}
        big = []

    run_id = _new_run_id(sdir, key)
    rdir = sdir / "runs" / run_id
    rdir.mkdir(parents=True)
    for rel in outputs:
        if rel in big:
            continue
        dest = rdir / "outputs" / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(sources[rel], dest)

    meta = RunMetadata(
        run_id=run_id, study=study_id, mode=mode, command=list(command), params=params,
        seed=seed if isinstance(seed, int) else None, commit=code_commit, dirty=dirty,
        env_hash=env_digest, lock_hash=lock_hash, amendments=amendments, cache_key=key,
        cache_hit_of=hit.run_id if hit is not None else None,
        started=started, finished=_now(), exit_code=exit_code,
        outputs=outputs, stored_only=big)
    (rdir / "metadata.json").write_text(
        json.dumps(meta.model_dump(mode="json"), indent=2) + "\n",
        encoding="utf-8", newline="\n")

    if log is not None:
        log = _file_log(project, log, rdir, run_id)
    paths = [rdir]
    original_study_yaml: bytes | None = None
    if not exploratory and study.status == "preregistered":
        original_study_yaml = meta_path.read_bytes()
        data = read_yaml(meta_path)
        data["status"] = "running"
        write_yaml(meta_path, data)
        paths.append(meta_path)
    try:
        # Preflighted above and only demon-generated paths: skip the hook.
        gitutil.commit(root, paths, f"run: {study_id} {run_id}", {TRAILER: run_id},
                       verify=False)
    except gitutil.GitError as e:
        if original_study_yaml is not None:
            meta_path.write_bytes(original_study_yaml)
        try:
            gitutil.git(root, "reset", "-q", "--", *[str(p) for p in paths])
        except gitutil.GitError:
            pass
        kept = ""
        if tmp is not None:
            # Never throw away a finished run's results: park them outside the cache.
            failed = project.store_dir / f"failed-{run_id}"
            tmp.rename(failed)
            kept = f"; outputs kept in {failed}"
        if log is not None:
            if log.parent == rdir:  # the run folder is about to go: keep it with the outputs
                own = failed / CONSOLE_LOG  # never overwrite an output of the same name
                dest = failed / ("demon-console.log" if own.exists() else CONSOLE_LOG)
                log = Path(shutil.move(log, dest))
            _report_log(project, log)
        shutil.rmtree(rdir, ignore_errors=True)
        raise RunError(f"could not commit run {run_id}: {e}{kept}") from e

    if log is not None:
        _report_log(project, log)
    if tmp is not None:
        if exit_code != 0:
            failed = project.store_dir / f"failed-{run_id}"
            tmp.rename(failed)
            raise RunError(f"command exited with status {exit_code} (run {run_id}); "
                           f"outputs kept in {failed}")
        # Every output goes into the content-addressed object store; existing
        # objects are never replaced or deleted, so no recorded run loses its bytes.
        for rel, h in outputs.items():
            cache.put_object(project, tmp / rel, h)
        shutil.rmtree(tmp, ignore_errors=True)
        if not dirty:  # a dirty run is never a cache entry
            cache.record(project, meta)
    return meta


def explore(project: Project, command: list[str]) -> RunMetadata:
    """Run `command` outside any study and record it in `explore/<run_id>/`: commit,
    uncommitted diff, untracked files, outputs. Nothing needs to be clean or locked, and
    no check lets such a run back a claim."""
    if not command:
        raise RunError("no command given")
    root = project.root
    rid_base = project.root / "explore"
    diff = gitutil.git(root, "diff", "HEAD", "--", ".", ":(exclude)explore")
    status = [p for p in gitutil.porcelain_paths(root) if not p.startswith("explore/")]
    started, env_digest = _now(), cache.env_hash(project)
    t = datetime.now(timezone.utc)
    while (rid_base / (run_id := f"E-{t.strftime('%Y%m%d-%H%M%S')}")).exists():
        t += timedelta(seconds=1)
    rdir = rid_base / run_id
    out = rdir / "outputs"
    out.mkdir(parents=True)
    env = dict(os.environ, DEMON_RUN_DIR=str(out.resolve()))
    log = rdir / CONSOLE_LOG
    try:
        code = _execute(command, root, env, log)
    except OSError as e:
        shutil.rmtree(rdir, ignore_errors=True)
        raise RunError(f"cannot execute {command[0]!r}: {e.strerror or e}") from e
    except BaseException:
        _report_log(project, log)
        raise
    outputs = _hash_outputs(out)
    big = sorted(r for r in outputs if (out / r).stat().st_size > project.config.large_file_bytes)
    for r in big:  # too large for git: kept in the store, named in the record
        cache.put_object(project, out / r, outputs[r])
    if diff:
        (rdir / "uncommitted.diff").write_text(diff + "\n", encoding="utf-8", newline="\n")
    meta = RunMetadata(run_id=run_id, study="", mode="exploratory", command=list(command),
                       commit=gitutil.head(root), dirty=bool(status), env_hash=env_digest,
                       cache_key="", started=started, finished=_now(), exit_code=code,
                       outputs=outputs, stored_only=big)
    data = {**meta.model_dump(mode="json"), "uncommitted_files": status}
    (rdir / "metadata.json").write_text(json.dumps(data, indent=2) + "\n",
                                        encoding="utf-8", newline="\n")
    log = _file_log(project, log, rdir, run_id)
    gitutil.commit(root, [rdir], f"explore: {run_id}", {TRAILER: run_id}, verify=False)
    _report_log(project, log)
    if code != 0:
        raise RunError(f"command exited with status {code} (recorded in explore/{run_id})")
    return meta


@dataclass
class VerifyResult:
    run_id: str
    lines: list[tuple[str, str]]  # (status, path): ok / differs / missing / extra
    exit_code: int
    notes: list[str] = field(default_factory=list)

    @property
    def reproduces(self) -> bool:
        return self.exit_code == 0 and all(st == "ok" for st, _ in self.lines)


def _find_run(project: Project, run_id: str) -> tuple[Path, RunMetadata]:
    for path in sorted(project.studies_dir.glob(f"S-*/runs/{run_id}/metadata.json")):
        return path.parents[2], RunMetadata(**json.loads(path.read_text(encoding="utf-8")))
    raise RunError(f"no recorded run {run_id}")


def _commit_present(root: Path, commit: str) -> bool:
    proc = gitutil._run(root, "cat-file", "-e", f"{commit}^{{commit}}")
    return proc.returncode == 0


def verify_run(project: Project, run_id: str) -> VerifyResult:
    """Re-execute a recorded run's command in a temporary detached worktree at the
    run's own commit and compare output hashes. Records nothing and never touches
    the current working tree."""
    sdir, meta = _find_run(project, run_id)
    root = project.root
    if meta.exit_code != 0:
        raise RunError(f"{run_id} failed (exit {meta.exit_code}); there is nothing to verify")
    if not _commit_present(root, meta.commit):
        raise RunError(f"{meta.commit} is not in this repository; fetch the full history "
                       f"(git fetch --unshallow) to verify {run_id}")
    study_rel = sdir.relative_to(root)
    scratch = Path(tempfile.mkdtemp(prefix="demon-verify-"))
    wt = scratch / "tree"
    out = scratch / "out"
    out.mkdir()
    added = False
    try:
        try:
            gitutil.git(root, "worktree", "add", "--detach", str(wt), meta.commit)
        except gitutil.GitError as e:
            raise RunError(f"cannot check out {meta.commit} to verify {run_id}: {e}") from e
        added = True
        try:
            wt_project = Project.find(wt)
        except Exception:  # no config at that commit: fall back to the current one
            wt_project = Project(wt, project.config)
        params_path = wt / study_rel / "params.yaml"
        params = read_yaml(params_path) if params_path.is_file() else {}
        env_now = cache.env_hash(wt_project)
        key = cache.cache_key(wt_project, meta.command, params, meta.lock_hash, meta.study,
                              env_now, meta.amendments)
        notes: list[str] = []
        if key != meta.cache_key:
            notes.append(f"inputs at {meta.commit} do not give the recorded cache key; "
                         "the environment or toolkit may differ")
        if env_now != meta.env_hash:
            notes.append(f"environment differs from the run's "
                         f"({meta.env_hash[:8]} vs {env_now[:8]})")
        env = dict(os.environ, DEMON_PARAMS=str(params_path.resolve()),
                   DEMON_RUN_DIR=str(out.resolve()), DEMON_STUDY=meta.study)
        try:
            code = subprocess.run(meta.command, cwd=wt, env=env).returncode
        except OSError as e:
            raise RunError(f"cannot execute {meta.command[0]!r}: {e.strerror or e}") from e
        got = _hash_outputs(out)
    finally:
        if added:
            try:
                gitutil.git(root, "worktree", "remove", "--force", str(wt))
            except gitutil.GitError:
                pass
        shutil.rmtree(scratch, ignore_errors=True)
        try:
            gitutil.git(root, "worktree", "prune")
        except gitutil.GitError:
            pass
    lines: list[tuple[str, str]] = []
    for rel in sorted(set(meta.outputs) | set(got)):
        if rel not in got:
            lines.append(("missing", rel))
        elif rel not in meta.outputs:
            lines.append(("extra", rel))
        else:
            lines.append(("ok" if got[rel] == meta.outputs[rel] else "differs", rel))
    return VerifyResult(run_id, lines, code, notes)
