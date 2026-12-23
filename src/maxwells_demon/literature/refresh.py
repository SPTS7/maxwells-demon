"""What `demon refs` does: file dropped PDFs, settle statuses, regenerate the record."""
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from maxwells_demon import gitutil
from maxwells_demon.literature import pdfs
from maxwells_demon.literature.render import render_bib, render_wanted
from maxwells_demon.literature.store import (
    RefsError,
    load_refs,
    pdf_dir,
    save_refs,
    settle_status,
)
from maxwells_demon.literature.summaries import load_summaries, render_summaries_index
from maxwells_demon.project import Project

GENERATED = ("literature/WANTED.md", "literature/references.bib",
             "literature/summaries/INDEX.md")
REFS = "literature/refs.yaml"
SUMMARIES = "literature/summaries"
STATUSES = ("wanted", "have", "summarized")
SUBJECT = "refs: update literature record"
TRAILER = "Demon-Refs"


class RefsCommitError(Exception):
    """The literature record cannot be committed."""


@dataclass
class RefsReport:
    renamed: list[tuple[str, str, str]] = field(default_factory=list)
    unmatched: list[tuple[str, str]] = field(default_factory=list)
    status_changes: list[tuple[str, str, str]] = field(default_factory=list)
    to_summarize: list[str] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)
    wanted_high: int = 0
    written: list[str] = field(default_factory=list)


def _full_text(project: Project) -> dict[str, str]:
    """key -> `read` of each parseable summary."""
    return {k: rec.model.read for k, rec in load_summaries(project).items()
            if rec.model is not None}


def _write_if_changed(path: Path, text: str) -> bool:
    data = text.encode("utf-8")
    if path.is_file() and path.read_bytes() == data:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return True


def refresh(project: Project, extract: Callable[[Path], str] | None = None) -> RefsReport:
    refs = load_refs(project)  # a RefsError stops everything before any rename or write
    pdf_dir(project).mkdir(parents=True, exist_ok=True)  # where the user drops PDFs
    got = pdfs.intake(project, refs, extract)  # None -> pdfs.first_pages, looked up now
    reads = _full_text(project)
    report = RefsReport(renamed=got.renamed, unmatched=got.unmatched)
    for key in sorted(refs):
        old = refs[key].status
        new = settle_status(old, key in got.present, reads.get(key))
        if new != old:
            report.status_changes.append((key, old, new))
            refs[key] = refs[key].model_copy(update={"status": new})
    outputs = {GENERATED[0]: render_wanted(refs), GENERATED[1]: render_bib(refs),
               GENERATED[2]: render_summaries_index(project, refs)}
    # Generated files first: if one cannot be written, refs.yaml keeps its old statuses
    # and the next run settles them again.
    report.written = [rel for rel, text in outputs.items()
                      if _write_if_changed(project.root / rel, text)]
    if report.status_changes:
        save_refs(project, refs)
    report.counts = {s: sum(r.status == s for r in refs.values()) for s in STATUSES}
    report.wanted_high = sum(r.status == "wanted" and r.priority == "high"
                             for r in refs.values())
    report.to_summarize = sorted(k for k, r in refs.items() if r.status == "have")
    return report


LITERATURE_RULES = ("literature", "literature-generated", "citations")


def _literature_errors(project: Project) -> list[str]:
    """Errors from the literature rules only: an unrelated problem elsewhere in the
    project must not block committing the literature record."""
    from maxwells_demon.checks import RULES, Finding, _load_rules
    _load_rules()
    found: list[Finding] = []
    for name, _fast, fn in RULES:
        if name not in LITERATURE_RULES:
            continue
        try:
            found.extend(fn(project))
        except Exception as e:  # report like run_checks, never a traceback
            found.append(Finding("error", "rule-crash", "", f"{name}: {e}"))
    return [f"{f.level.upper()} {f.rule} {f.path}: {f.message}"
            for f in found if f.level == "error"]


def commit(project: Project, report: RefsReport) -> str | None:
    """Commit refs.yaml and the generated files that differ from HEAD; None if none do.

    The commit skips the pre-commit hook (an unrelated error elsewhere would block it),
    so the literature rules run here first and an error from them refuses it."""
    root = project.root
    rels = [rel for rel in (REFS, *GENERATED) if (root / rel).is_file()]
    if not rels:
        return None
    changed = set(gitutil.porcelain_paths(root, "--", *rels))
    paths = [root / rel for rel in rels if rel in changed]
    if not paths:
        return None
    # A `summarized` status or INDEX.md row for a summary not in HEAD breaks every clone.
    pending = [p for p in gitutil.porcelain_paths(root, "--", SUMMARIES)
               if p != GENERATED[2]]
    if pending:
        raise RefsCommitError(f"commit these summaries first: {', '.join(sorted(pending))}")
    errors = _literature_errors(project)
    if errors:
        raise RefsCommitError("literature checks fail; fix these first, nothing "
                              "committed:\n" + "\n".join(errors))
    c = report.counts
    counts = f"{c.get('wanted', 0)}/{c.get('have', 0)}/{c.get('summarized', 0)}"
    return gitutil.commit(root, paths, SUBJECT, {TRAILER: counts}, verify=False)


def status_line(project: Project) -> str | None:
    """One cheap line for `demon status` (no PDF is read), or None when nothing is due.
    Never raises: it is part of `demon status` and the session-start context."""
    try:
        return _status_line(project)
    except RefsError:
        return "literature: refs.yaml is unreadable — run demon check"
    except (OSError, ValueError) as e:
        return f"literature: cannot read the literature folder ({' '.join(str(e).split())})"


def literature_counts(project: Project) -> dict[str, int] | None:
    """wanted, high (wanted at high priority), due (to summarise) and new (unfiled files
    in literature/refs); None if the literature record cannot be read. Never raises."""
    try:
        return _counts(project)
    except (RefsError, OSError, ValueError):
        return None


def _counts(project: Project) -> dict[str, int]:
    refs = load_refs(project)
    wanted = [r for r in refs.values() if r.status == "wanted"]
    high = sum(r.priority == "high" for r in wanted)
    if any(r.status == "have" for r in refs.values()):
        reads = _full_text(project)
        due = sum(r.status == "have" and reads.get(k) != "full-text" for k, r in refs.items())
    else:
        due = 0
    folder = pdf_dir(project)
    known = {f"{k}.pdf" for k in refs}
    new = (sum(1 for p in folder.iterdir()
               if p.is_file() and not p.name.startswith(".") and p.name not in known)
           if folder.is_dir() else 0)
    return {"wanted": len(wanted), "high": high, "due": due, "new": new}


def _status_line(project: Project) -> str | None:
    c = _counts(project)
    wanted, high, due, new = c["wanted"], c["high"], c["due"], c["new"]
    parts = []
    if wanted:
        parts.append(f"{wanted} wanted{f', {high} high' if high else ''} "
                     "(literature/WANTED.md)")
    if due:
        parts.append(f"{due} to summarise (demon new summary)")
    if new:  # dropped but not filed: unmatched, or demon refs not run yet
        parts.append(f"{new} unmatched file(s) in literature/refs (see demon refs)")
    if not parts:
        return None
    return f"literature: {', '.join(parts)}"

