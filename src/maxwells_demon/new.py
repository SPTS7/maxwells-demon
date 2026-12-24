import datetime
import os
import re
import shutil
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from pydantic import ValidationError

from maxwells_demon import gitutil, story
from maxwells_demon.frontmatter import read_md, read_yaml, write_md, write_yaml
from maxwells_demon.ids import next_id
from maxwells_demon.index import write_claims_index
from maxwells_demon.model.claim import Claim
from maxwells_demon.model.decision import Decision
from maxwells_demon.model.paper import PaperMeta
from maxwells_demon.model.review import Review
from maxwells_demon.model.study import StudyMeta
from maxwells_demon.papers import PaperError, get_paper
from maxwells_demon.project import Project


class NewError(ValueError):
    """A record could not be created (bad input or project state)."""


SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def _check_slug(slug: str) -> None:
    if not SLUG.match(slug):
        raise NewError(f"invalid slug {slug!r}: use lowercase letters, digits and '-' "
                       "(must start with a letter or digit)")


def _build(model_cls, **kw):
    try:
        return model_cls(**kw)
    except ValidationError as e:
        msgs = "; ".join(f"{'.'.join(map(str, err['loc']))}: {err['msg']}"
                         for err in e.errors())
        raise NewError(msgs) from e


PREREG_HEADINGS = ["Hypothesis", "Measured quantity", "Predictions",
                   "Falsification criterion", "Analysis plan", "Stopping rules"]


def new_study(project: Project, slug: str, question: str) -> Path:
    _check_slug(slug)
    sid = next_id(project, "study")
    meta = _build(StudyMeta, id=sid, slug=slug, question=question, status="draft")
    d = project.study_dir(f"{sid}-{slug}")
    d.mkdir(parents=True)
    write_yaml(d / "study.yaml", meta.model_dump(mode="json"))
    (d / "study.md").write_text(f"# {sid} {slug}\n\nQuestion: {question}\n",
                                encoding="utf-8", newline="\n")
    body = "\n".join(f"## {h}\n\n" for h in PREREG_HEADINGS)
    (d / "prereg.md").write_text(body, encoding="utf-8", newline="\n")
    # JSON is YAML too, so a run script reads it with the standard library alone.
    (d / "params.yaml").write_text('{"seed": 0}\n', encoding="utf-8", newline="\n")
    for sub in ("amendments", "runs", "analysis", "reviews", "notes"):
        (d / sub).mkdir()
        (d / sub / ".gitkeep").write_text("", encoding="utf-8")
    try:
        # Only the folder just generated: nothing for the hook to judge yet.
        gitutil.commit(project.root, [d], f"new: study {sid}-{slug}",
                       {"Demon-New": sid}, verify=False)
    except gitutil.GitError as e:
        try:
            gitutil.git(project.root, "reset", "-q", "--", str(d))
        except gitutil.GitError:
            pass
        shutil.rmtree(d, ignore_errors=True)
        raise NewError(f"could not commit the new study, nothing was created: {e}") from e
    return d


def new_paper(project: Project, slug: str, title: str = "",
              studies: Sequence[str] = (),
              warn: Callable[[str], None] | None = None) -> Path:
    """Unknown studies are refused; a listed study that is not closed only warns (the
    paper may be started early; `demon check` reports it until the study closes)."""
    _check_slug(slug)
    d = project.root / "papers" / slug
    if d.exists():
        raise NewError(f"papers/{slug} already exists")
    meta = _build(PaperMeta, slug=slug, title=title, studies=list(studies))
    from maxwells_demon.checks.records import load_records
    known = {r.expected_id: r for r in load_records(project) if r.kind == "study"}
    for sid in dict.fromkeys(studies):
        r = known.get(sid)
        if r is None:
            listed = ", ".join(sorted(known)) or "none"
            raise NewError(f"unknown study {sid} (studies: {listed})")
        if warn is not None and not r.error and r.model.status != "closed":
            warn(f"{sid} is {r.model.status}; a paper draws only on closed studies "
                 "(demon check reports it until it is closed)")
    try:
        (d / "manuscript").mkdir(parents=True)
        write_yaml(d / "paper.yaml", meta.model_dump(mode="json"))
        (d / "manuscript" / "main.md").write_text(f"# {title or slug}\n",
                                                  encoding="utf-8", newline="\n")
        (d / "story.md").write_text(story.template(title or slug), encoding="utf-8",
                                    newline="\n")
        for sub in ("figures", "reviews"):
            (d / sub).mkdir()
            (d / sub / ".gitkeep").write_text("", encoding="utf-8")
        # Only the folder just generated: nothing for the hook to judge yet.
        gitutil.commit(project.root, [d], f"new: paper {slug}",
                       {"Demon-New": f"papers/{slug}"}, verify=False)
    except (OSError, gitutil.GitError) as e:
        try:
            gitutil.git(project.root, "reset", "-q", "--", str(d))
        except gitutil.GitError:
            pass
        shutil.rmtree(d, ignore_errors=True)
        raise NewError(f"could not create papers/{slug}, nothing was created: {e}") from e
    return d


_VALUE = re.compile(r"([A-Za-z_]\w*)=(.+?)(?:(?:\+-|\+/-|±)(.+?))?(?::([^:]+))?")
_HOW = ("write name=result.json#key+-err_key:unit (read from the run's output) or "
        "name=1.23+-0.04:unit; error and unit are optional")


def _claim_values(items: Sequence[str], read) -> tuple[dict, dict, dict]:
    """(values, units, addresses) from `--value` options. `read(address)` gives the number
    at an address in the run's outputs."""
    values: dict[str, float] = {}
    units: dict[str, str] = {}
    addresses: dict[str, str] = {}
    for item in items:
        m = _VALUE.fullmatch(item.strip())
        if m is None:
            raise NewError(f"--value {item!r}: {_HOW}")
        name, value, err, unit = m.groups()
        file = value.partition("#")[0] if "#" in value else None
        for key, raw in ((name, value), (f"{name}_err", err)):
            if raw is None:
                continue
            if file is not None and "#" not in raw:
                raw = f"{file}#{raw}"  # the error's key, in the same file
            if "#" in raw:
                values[key] = read(raw)
                addresses[key] = raw
                continue
            try:
                values[key] = float(raw)
            except ValueError:
                raise NewError(f"--value {item!r}: {_HOW}") from None
        if unit:
            units[name] = unit
    return values, units, addresses


def new_claim(project: Project, statement: str, run: str | None = None,
              values: Sequence[str] = ()) -> Path:
    """With `run`, a `measured` claim sourced from it; else an open one to fill in."""
    from maxwells_demon.checks.records import load_runs  # late: import cycle
    from maxwells_demon.outputs import OutputError, read_value
    source: dict = {}
    rec = None
    if run is not None:
        rec = next((r for r in load_runs(project) if r.run_dir.name == run and r.model), None)
        if rec is None:
            raise NewError(f"no run {run} in any study")
        source = {"study": rec.study_id, "run": run}

    def read(address: str) -> float:
        if rec is None:
            raise NewError(f"{address}: a value read from an output needs --run")
        try:
            return read_value(project, rec.run_dir, rec.model, address)
        except OutputError as e:
            raise NewError(str(e)) from e

    vals, units, addresses = _claim_values(values, read)
    if addresses:
        source["values"] = addresses
    cid = next_id(project, "claim")
    project.claims_dir.mkdir(parents=True, exist_ok=True)
    path = project.claims_dir / f"{cid}.md"
    claim = Claim(id=cid, statement=statement, status="measured" if source else "open",
                  values=vals, units=units, source=source)
    write_md(path, claim.model_dump(mode="json"), f"\n{statement}\n")
    write_claims_index(project)  # a new claim must not leave the index stale
    return path


def new_decision(project: Project, slug: str) -> Path:
    _check_slug(slug)
    did = next_id(project, "decision")
    project.decisions_dir.mkdir(parents=True, exist_ok=True)
    path = project.decisions_dir / f"{did}-{slug}.md"
    meta = Decision(id=did, date=datetime.date.today(), status="open")
    write_md(path, meta.model_dump(mode="json"),
             f"\n# {did} {slug}\n\n## Context\n\n## Options\n\n## Decision\n")
    return path


def _is_record_target(target: str) -> bool:
    """A claim (`C-…`) or study (`S-…`) ID; anything else names a paper by its slug."""
    return target.startswith(("C-", "S-"))


def _owning_study_dir(project: Project, target: str) -> Path:
    study_id = target
    if target.startswith("C-"):
        cpath = project.claims_dir / f"{target}.md"
        if not cpath.is_file():
            raise NewError(f"unknown claim {target}")
        meta, _ = read_md(cpath)
        study_id = (meta.get("source") or {}).get("study")
        if not study_id:
            raise NewError(f"claim {target} has no source.study")
    for d in sorted(project.studies_dir.glob(f"{study_id}-*")):
        if d.is_dir():
            return d
    if (project.studies_dir / study_id).is_dir():
        return project.studies_dir / study_id
    raise NewError(f"no study folder for {study_id}")


def _paper_review_dir(project: Project, slug: str) -> Path:
    """`papers/<slug>/reviews`, after checking every paper path is committed."""
    # checks.claims -> lock -> new: imported here to break the cycle
    from maxwells_demon.checks.paper_review import dirty_paths

    if not SLUG.match(slug) or not (project.root / "papers" / slug).is_dir():
        raise NewError(f"unknown target {slug}: expected a claim (C-nnnn), a study (S-nnn) "
                       "or a paper slug")
    try:
        rec = get_paper(project, slug)
    except PaperError as e:
        raise NewError(str(e)) from e
    dirty = dirty_paths(project, rec)
    if dirty:
        # reviewed_commit is HEAD: an uncommitted change would be reviewed unseen.
        more = f" (and {len(dirty) - 5} more)" if len(dirty) > 5 else ""
        raise NewError(f"commit {', '.join(dirty[:5])}{more} first; "
                       "a review covers the committed version")
    return rec.dir / "reviews"


def _author(project: Project, by: str | None, reviewer: str | None) -> tuple[str, str]:
    """(person|model, name). The git identity names the person at the keyboard, so it is
    never used for a review an agent writes."""
    if by is None:
        by = "model" if os.environ.get("CLAUDECODE") or not sys.stdin.isatty() else "person"
    if by not in ("person", "model"):
        raise NewError(f"--by must be person or model, not {by!r}")
    if not reviewer:
        reviewer = gitutil.user_name(project.root) if by == "person" else "unnamed model"
    return by, reviewer


def _follow_up(project: Project, slug: str) -> tuple[str | None, str]:
    """(previous review ID, review body): what changed since the paper's last committed
    review and what that review found, so a follow-up need not start over."""
    from maxwells_demon.checks.claims import committed_review_records
    from maxwells_demon.checks.paper_review import paper_paths

    prev = committed_review_records(project, slug)
    if not prev:
        return None, "\n## Findings\n"
    last = max(prev, key=lambda r: int(r.model.id.split("-")[1]))
    base = last.model.reviewed_commit
    rels = [p.relative_to(project.root).as_posix()
            for p in paper_paths(project, get_paper(project, slug))]
    try:
        changed = gitutil.git(project.root, "diff", "--name-only", base, "HEAD", "--",
                              *rels).splitlines()
    except gitutil.GitError:  # e.g. a shallow clone: review it all again
        return None, "\n## Findings\n"
    _, body = read_md(last.path)
    return last.model.id, (
        f"\n## Changed since {last.model.id}\n\n"
        + "".join(f"- {p}\n" for p in changed or ["nothing"])
        + f"\nSee `git diff {base[:12]} HEAD -- <path>`. A claim whose values, status or "
          "source changed is reviewed in full again.\n"
        + f"\n## Findings of {last.model.id} (mark each fixed, accepted or open)\n\n"
        + body.replace("## Findings", "").strip() + "\n\n## Findings\n")


def new_review(project: Project, target: str, level: str, by: str | None = None,
               reviewer: str | None = None) -> Path:
    follows, body = None, "\n## Findings\n"
    if _is_record_target(target):
        sdir = _owning_study_dir(project, target)
        tfile = (project.claims_dir / f"{target}.md" if target.startswith("C-")
                 else sdir / "study.yaml")
        if gitutil.git(project.root, "status", "--porcelain", "--", str(tfile)):
            # reviewed_commit is HEAD: an uncommitted target would be reviewed unseen.
            raise NewError(f"commit {tfile.relative_to(project.root).as_posix()} first; "
                           "a review covers the committed version")
        rdir = sdir / "reviews"
    else:
        rdir = _paper_review_dir(project, target)
        follows, body = _follow_up(project, target)
    rid = next_id(project, "review")
    by, reviewer = _author(project, by, reviewer)
    review = _build(Review, id=rid, target=target, level=level, reviewer=reviewer,
                    by=by, follows=follows,
                    reviewed_commit=gitutil.head(project.root), result="blocked")
    rdir.mkdir(exist_ok=True)
    path = rdir / f"{rid}-{target}.md"
    write_md(path, review.model_dump(mode="json"), body)
    return path
