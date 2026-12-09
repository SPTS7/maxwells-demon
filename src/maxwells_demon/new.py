import datetime
import re
import shutil
from collections.abc import Callable, Sequence
from pathlib import Path

from pydantic import ValidationError

from maxwells_demon import gitutil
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
    write_yaml(d / "params.yaml", {"seed": 0})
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


def new_claim(project: Project, statement: str) -> Path:
    cid = next_id(project, "claim")
    project.claims_dir.mkdir(parents=True, exist_ok=True)
    path = project.claims_dir / f"{cid}.md"
    write_md(path, Claim(id=cid, statement=statement, status="open").model_dump(mode="json"),
             f"\n{statement}\n")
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


def new_review(project: Project, target: str, level: str) -> Path:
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
    rid = next_id(project, "review")
    reviewer = gitutil.user_name(project.root)
    review = _build(Review, id=rid, target=target, level=level, reviewer=reviewer,
                    reviewed_commit=gitutil.head(project.root), result="blocked")
    rdir.mkdir(exist_ok=True)
    path = rdir / f"{rid}-{target}.md"
    write_md(path, review.model_dump(mode="json"), "\n## Findings\n")
    return path
