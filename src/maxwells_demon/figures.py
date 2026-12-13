"""`demon figure`: figures built only from declared confirmatory runs, with provenance.

A figure script gets its data through the inputs file named by `DEMON_FIGURE_INPUTS`
(run params, output paths relative to the project root, the paper's listed claims) and
writes the figure to `DEMON_FIGURE_OUT`, a temp path outside the project. On success the
file is moved to the figure's declared `output` and `figures/<name>.prov.json` records
what it was made from. Nothing is committed.

The sidecar's run entries come from each run's `metadata.json`: `commit` is
`metadata.commit` (the code commit the run was made from) and the output hashes are the
recorded ones, so the fast `figures` rule never re-hashes store objects."""
import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path, PurePosixPath

from maxwells_demon.cache import file_sha256, object_path
from maxwells_demon.gitutil import GitError, git
from maxwells_demon.checks.records import RunRecord, load_records, load_runs
from maxwells_demon.model.paper import Figure
from maxwells_demon.papers import PaperRecord, get_paper
from maxwells_demon.project import Project


class FigureError(RuntimeError):
    """A figure cannot be made from what is declared and on disk."""


def _figure(rec: PaperRecord, name: str) -> Figure:
    fig = rec.model.figures.get(name)
    if fig is None:
        known = ", ".join(sorted(rec.model.figures)) or "none"
        raise FigureError(f"paper {rec.slug} has no figure {name!r} (figures: {known})")
    return fig


RunIndex = dict[str, RunRecord]


def runs_by_ref(project: Project) -> RunIndex:
    """Every run in the project keyed `<study id>/<run id>` (load once, pass around)."""
    return {f"{r.study_id}/{r.run_dir.name}": r for r in load_runs(project)}


def resolve_runs(project: Project, rec: PaperRecord, name: str,
                 by_ref: RunIndex | None = None) -> dict[str, RunRecord]:
    """Run ref -> run record, in declared order; only passed confirmatory runs of the
    paper's own studies."""
    fig = _figure(rec, name)
    if by_ref is None:
        by_ref = runs_by_ref(project)
    out: dict[str, RunRecord] = {}
    for ref in fig.runs:
        sid = ref.split("/", 1)[0]
        if sid not in rec.model.studies:
            raise FigureError(f"{ref}: study {sid} is not in this paper's studies")
        r = by_ref.get(ref)
        if r is None:
            raise FigureError(f"{ref}: no such run")
        if r.error:
            raise FigureError(f"{ref}: {r.error}")
        if r.model.exit_code != 0:
            raise FigureError(f"{ref}: run failed (exit code {r.model.exit_code})")
        if r.model.mode != "confirmatory":
            raise FigureError(f"{ref}: run is {r.model.mode}; figures use confirmatory "
                              "runs only")
        out[ref] = r
    return out


def output_path(project: Project, run: RunRecord, rel_out: str) -> Path | None:
    """The committed copy of an output if present, else its store object, else None."""
    committed = run.run_dir / "outputs" / rel_out
    if committed.is_file():
        return committed
    digest = run.model.outputs.get(rel_out)
    if digest is not None:
        obj = object_path(project, digest)
        if obj.is_file():
            return obj
    return None


def _show(project: Project, p: Path) -> str:
    """Posix path relative to the project root; absolute when outside it."""
    try:
        return p.relative_to(project.root).as_posix()
    except ValueError:
        return p.absolute().as_posix()


def figure_inputs(project: Project, rec: PaperRecord, name: str,
                  by_ref: RunIndex | None = None) -> dict:
    """The inputs file. Every output must exist and still have its recorded hash."""
    runs: dict[str, dict] = {}
    for ref, r in resolve_runs(project, rec, name, by_ref).items():
        outs: dict[str, str] = {}
        for rel in sorted(r.model.outputs):
            p = output_path(project, r, rel)
            if p is None:
                raise FigureError(f"{ref}: output {rel} is not in the store "
                                  f"({project.store_dir})")
            if file_sha256(p) != r.model.outputs[rel]:
                raise FigureError(f"{ref}: output {rel} does not match its recorded hash")
            outs[rel] = _show(project, p)
        runs[ref] = {"params": r.model.params, "outputs": outs}
    claims: dict[str, dict] = {}
    listed = set(rec.model.claims)
    for c in load_records(project):
        if c.kind == "claim" and not c.error and c.model.id in listed:
            claims[c.model.id] = {"values": c.model.values, "units": c.model.units}
    ordered = {cid: claims[cid] for cid in rec.model.claims if cid in claims}
    return {"figure": name, "runs": runs, "claims": ordered}


def prov_path(rec: PaperRecord, name: str) -> Path:
    return rec.dir / "figures" / f"{name}.prov.json"


def _sha_or_none(p: Path) -> str | None:
    return file_sha256(p) if p.is_file() else None


def expected_prov(project: Project, rec: PaperRecord, name: str,
                  by_ref: RunIndex | None = None, *, script_sha256: str | None = None
                  ) -> dict:
    """The sidecar the current state would produce (no timestamp: stable bytes).
    `script_sha256` overrides the script hash (make_figure hashes it before running)."""
    fig = _figure(rec, name)
    runs = resolve_runs(project, rec, name, by_ref)
    if script_sha256 is None and fig.script:
        script_sha256 = _sha_or_none(rec.dir / fig.script)
    return {
        "figure": name,
        "output": fig.output,
        "output_sha256": _sha_or_none(rec.dir / fig.output),
        "script": fig.script,
        "script_sha256": script_sha256,
        "command": list(rec.model.figure_command),
        "runs": {ref: {"commit": r.model.commit, "outputs": dict(r.model.outputs)}
                 for ref, r in runs.items()},
    }


def prov_bytes(prov: dict) -> bytes:
    return (json.dumps(prov, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _inside(p: Path, folder: Path) -> bool:
    try:
        p.resolve().relative_to(folder.resolve())
        return True
    except ValueError:
        return False


# The script runs in its own process group so a timeout stops everything it started.
_GROUP: dict = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
                else {"start_new_session": True})


def _kill_tree(proc: subprocess.Popen) -> None:
    """Kill the script and every process it started, then reap it."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                       capture_output=True, check=False)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    try:
        proc.kill()
    except OSError:
        pass
    proc.wait()


_TAIL = 20


def _tail(log: Path) -> str:
    """The last _TAIL lines the script printed, indented, after a newline; or ''."""
    try:
        text = log.read_bytes().decode("utf-8", errors="replace")
    except OSError:
        return ""
    lines = text.splitlines()[-_TAIL:]
    return "".join(f"\n  {line}" for line in lines)


def _source_date_epoch(project: Project, runs: dict[str, RunRecord]) -> str | None:
    """Committer time (unix seconds) of the newest commit among `runs`: the same on
    every machine for the same inputs, so figure PDFs carry the same dates."""
    times = []
    for r in runs.values():
        try:
            times.append(int(git(project.root, "show", "-s", "--format=%ct",
                                 r.model.commit)))
        except (GitError, ValueError):
            continue
    return str(max(times)) if times else None


def make_figure(project: Project, slug: str, name: str) -> Path:
    rec = get_paper(project, slug)
    fig = _figure(rec, name)
    if fig.schematic:
        raise FigureError(f"figure {name} is schematic; there is nothing to make")
    fdir = rec.dir / "figures"
    dest = rec.dir / fig.output
    script = rec.dir / fig.script
    side = prov_path(rec, name)
    if not (_inside(dest, fdir) and _inside(script, fdir) and _inside(side, fdir)):
        raise FigureError(f"figure {name}: paths must stay inside {_show(project, fdir)}")
    if not script.is_file():
        raise FigureError(f"figure {name}: script {fig.script} does not exist")
    by_ref = runs_by_ref(project)
    # every output exists with its recorded hash before anything runs
    inputs = figure_inputs(project, rec, name, by_ref)
    script_sha = file_sha256(script)  # the bytes that run, whatever the script does

    tmp = Path(tempfile.mkdtemp(prefix="demon-figure-"))
    try:
        inputs_file = tmp / "inputs.json"
        inputs_file.write_text(json.dumps(inputs, indent=2, sort_keys=True) + "\n",
                               encoding="utf-8", newline="\n")
        out = tmp / f"figure{PurePosixPath(fig.output).suffix}"
        env = dict(os.environ, DEMON_FIGURE_INPUTS=str(inputs_file),
                   DEMON_FIGURE_OUT=str(out))
        if "SOURCE_DATE_EPOCH" not in os.environ:
            epoch = _source_date_epoch(project, resolve_runs(project, rec, name, by_ref))
            if epoch is not None:
                env["SOURCE_DATE_EPOCH"] = epoch
        cmd = [*rec.model.figure_command, str(script)]
        timeout = rec.model.figure_timeout
        log = tmp / "output.log"  # stdout and stderr; shown only on failure
        try:
            with log.open("wb") as sink:
                proc = subprocess.Popen(cmd, cwd=project.root, env=env, stdout=sink,
                                        stderr=subprocess.STDOUT,
                                        stdin=subprocess.DEVNULL, **_GROUP)
        except OSError as e:
            raise FigureError(f"figure {name}: cannot execute {cmd[0]!r}: "
                              f"{e.strerror or e}") from e
        try:
            code = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired as e:
            _kill_tree(proc)
            raise FigureError(f"figure {name}: script timed out after {timeout} s "
                              f"(figure_timeout in paper.yaml); {fig.output} left "
                              f"unchanged{_tail(log)}") from e
        except BaseException:  # Ctrl-C: the script runs in its own group, stop it too
            _kill_tree(proc)
            raise
        if code != 0:
            raise FigureError(f"figure {name}: script exited with status {code}; "
                              f"{fig.output} left unchanged{_tail(log)}")
        if not out.is_file():
            raise FigureError(f"figure {name}: script wrote nothing to DEMON_FIGURE_OUT; "
                              f"{fig.output} left unchanged{_tail(log)}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_name(f".{dest.name}.part")
        shutil.move(out, part)
        os.replace(part, dest)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    side.write_bytes(prov_bytes(expected_prov(project, rec, name, by_ref,
                                              script_sha256=script_sha)))
    return dest


def match_ref(ref: str, rec: PaperRecord) -> str | None:
    """The figure a manuscript reference points at. `ref` is the path as resolved from
    the manuscript file (posix, relative to the paper folder): it must equal a declared
    output, or equal it once the output's extension is added."""
    for name, fig in rec.model.figures.items():
        suffix = PurePosixPath(fig.output).suffix
        if ref == fig.output or ref + suffix == fig.output:
            return name
    return None


STUDY_ID = re.compile(r"\bS-\d{3,}\b")
