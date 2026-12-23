"""Lock preregistrations and amendments. The lock commit is the proof of precedence."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from maxwells_demon import gitutil
from maxwells_demon.frontmatter import read_yaml, write_yaml
from maxwells_demon.model.study import Amendment, StudyMeta
from maxwells_demon.new import PREREG_HEADINGS
from maxwells_demon.project import Project

TRAILER = "Demon-Lock"
_AMENDMENT_NAME = re.compile(r"^(A-\d{2})-\d{4}-\d{2}-\d{2}\.md$")


class LockError(RuntimeError):
    """A lock precondition failed."""


def content_hash(data: bytes) -> str:
    """sha256 of text with CRLF normalised to LF, matching what git stores under
    `.gitattributes` eol=lf (so a CRLF working copy and a fresh clone agree)."""
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def prereg_hash(path: Path) -> str:
    return content_hash(Path(path).read_bytes())


def validate_prereg(text: str) -> list[str]:
    """Return required sections that are missing or empty."""
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in text.replace("\r\n", "\n").split("\n"):
        if line.startswith("## "):
            current = line[3:].strip()
            sections.setdefault(current, [])
        elif current is not None:
            sections[current].append(line)
    return [h for h in PREREG_HEADINGS
            if h not in sections or not "".join(sections[h]).strip()]


_FENCE = re.compile(r"^(```|~~~).*?^\1[^\n]*$", re.M | re.S)
_ID = re.compile(r"\b(?:RV|[SQCAR])-[0-9A-Za-z][0-9A-Za-z-]*")
_NUMBERED = ("Predictions", "Falsification criterion")


def prereg_weaknesses(text: str) -> list[str]:
    """Sections that must carry a number but do not, e.g. `Predictions: no number`.
    Fenced code is ignored, and so are digits inside IDs such as S-001 or Q-01."""
    text = _FENCE.sub("", text.replace("\r\n", "\n"))
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in text.split("\n"):
        if line.startswith("## "):
            current = line[3:].strip()
            sections.setdefault(current, [])
        elif current is not None:
            sections[current].append(line)
    return [f"{h}: no number" for h in _NUMBERED
            if not re.search(r"\d", _ID.sub("", "\n".join(sections.get(h, []))))]


def _study_dir(project: Project, study_id: str) -> Path:
    for d in sorted(project.studies_dir.glob(f"{study_id}-*")):
        if d.is_dir():
            return d
    raise LockError(f"no study folder for {study_id}")


def _load(sdir: Path) -> StudyMeta:
    return StudyMeta(**read_yaml(sdir / "study.yaml"))


def _require_clean_outside(project: Project, sdir: Path) -> None:
    rel = sdir.relative_to(project.root).as_posix()
    out = gitutil.git(project.root, "status", "--porcelain", "--", ".",
                      f":(exclude){rel}")
    if out:
        raise LockError("uncommitted changes outside the study folder:\n" + out)
    # The lock commit skips the pre-commit hook, so run its checks here instead.
    from maxwells_demon.checks import run_checks  # late: checks.prereg imports this module
    errors = [f for f in run_checks(project, fast=True) if f.level == "error"]
    if errors:
        raise LockError("`demon check --fast` fails; fix these before locking:\n" + "\n".join(
            f"{f.level.upper()} {f.rule} {f.path}: {f.message}" for f in errors))


def _commit_or_restore(project: Project, paths: list[Path], yaml_path: Path,
                       original: bytes, subject: str, trailers: dict[str, str]) -> str:
    """Commit; on failure restore study.yaml and unstage so no lock exists without a commit."""
    try:
        return gitutil.commit(project.root, paths, subject, trailers, verify=False)
    except gitutil.GitError as e:
        yaml_path.write_bytes(original)
        try:
            gitutil.git(project.root, "reset", "-q", "--", *[str(p) for p in paths])
        except gitutil.GitError:
            pass
        raise LockError(f"lock commit failed, nothing was locked: {e}") from e


def prereg_reviewed(project: Project, study_id: str) -> bool:
    """A committed, passed review of the study saw prereg.md exactly as it is now."""
    from maxwells_demon.checks.claims import committed_reviews  # late: it imports this module
    rel = (_study_dir(project, study_id) / "prereg.md").relative_to(project.root).as_posix()
    now = prereg_hash(project.root / rel)
    for rv in committed_reviews(project, study_id):
        seen = gitutil.show_bytes(project.root, rv.reviewed_commit, rel)
        if (rv.result == "passed" and not rv.findings.major
                and seen is not None and content_hash(seen) == now):
            return True
    return False


def lock_study(project: Project, study_id: str) -> str:
    sdir = _study_dir(project, study_id)
    meta = _load(sdir)
    if meta.lock_hash is not None or meta.status != "draft":
        raise LockError(f"{study_id} is already locked")
    text = (sdir / "prereg.md").read_text(encoding="utf-8")
    problems = validate_prereg(text)
    if problems:
        raise LockError("prereg.md incomplete: " + ", ".join(problems))
    if weak := prereg_weaknesses(text):
        raise LockError("prereg.md too vague to lock: " + "; ".join(weak))
    if project.config.review.prereg == "required" and not prereg_reviewed(project, study_id):
        raise LockError(f"{study_id} needs a committed, passed review of this prereg.md "
                        "(no open fatal or major finding) before the lock: "
                        f"demon new review {study_id}")
    _require_clean_outside(project, sdir)
    yaml_path = sdir / "study.yaml"
    original = yaml_path.read_bytes()
    data = read_yaml(yaml_path)
    data["lock_hash"] = prereg_hash(sdir / "prereg.md")
    data["status"] = "preregistered"
    write_yaml(yaml_path, data)
    # Only the demon-managed lock files: anything else in the study folder (data,
    # code) is the user's to commit through the normal, hook-checked path.
    return _commit_or_restore(project, [sdir / "prereg.md", yaml_path], yaml_path, original,
                              f"lock: preregister {study_id}", {TRAILER: study_id})


def lock_amendment(project: Project, study_id: str, amendment_file: Path,
                   results_seen: bool) -> str:
    sdir = _study_dir(project, study_id)
    meta = _load(sdir)
    if meta.lock_hash is None:
        raise LockError(f"{study_id} is not locked; lock it before amending")
    f = Path(amendment_file)
    if not f.is_absolute():
        f = Path.cwd() / f
    f = f.resolve()
    if f.parent != (sdir / "amendments").resolve():
        raise LockError("amendment file must be in the study's amendments/ folder")
    m = _AMENDMENT_NAME.match(f.name)
    if not m:
        raise LockError("amendment file must be named A-nn-YYYY-MM-DD.md")
    if not f.is_file():
        raise LockError(f"{f} does not exist")
    aid = m.group(1)
    if any(a.id == aid for a in meta.amendments):
        raise LockError(f"{aid} is already locked")
    _require_clean_outside(project, sdir)
    yaml_path = sdir / "study.yaml"
    original = yaml_path.read_bytes()
    data = read_yaml(yaml_path)
    amend = Amendment(id=aid, hash=prereg_hash(f), results_seen=results_seen)
    entries = list(data.get("amendments") or [])
    entries.append(amend.model_dump(mode="json"))
    data["amendments"] = entries
    write_yaml(yaml_path, data)
    return _commit_or_restore(project, [f, yaml_path], yaml_path, original,
                              f"lock: amend {study_id} {aid}",
                              {TRAILER: f"{study_id}/{aid}"})


def lock_commit(project: Project, study_id: str,
                amendment_id: str | None = None) -> str | None:
    value = study_id if amendment_id is None else f"{study_id}/{amendment_id}"
    found = gitutil.commits_with_trailer(project.root, TRAILER, value)
    return found[-1] if found else None
