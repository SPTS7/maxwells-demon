"""Literature: the refs.yaml record, its generated files, and citations that use it."""
import re

from maxwells_demon.checks import Finding, register
from maxwells_demon.checks.records import scan_ids
from maxwells_demon.literature.citations import claim_sources, scan
from maxwells_demon.literature.render import render_bib, render_wanted
from maxwells_demon.literature.store import RefsError, load_refs, settle_status
from maxwells_demon.literature.summaries import (
    load_summaries,
    missing_sections,
    render_summaries_index,
    word_count,
)

REFS = "literature/refs.yaml"
RUN = "run demon refs"
# Written out here rather than imported from literature.refresh (built in parallel).
GENERATED = ("literature/WANTED.md", "literature/references.bib",
             "literature/summaries/INDEX.md")


def _refs(project):
    """(refs, None), or (None, message) when refs.yaml cannot be read."""
    try:
        return load_refs(project), None
    except RefsError as e:
        msg = str(e)
        return None, msg[len(REFS) + 2:] if msg.startswith(REFS + ": ") else msg


def _strip(rel: str, msg: str) -> str:
    return msg[len(rel) + 2:] if msg.startswith(rel + ": ") else msg


@register("literature", fast=True)
def literature(project) -> list[Finding]:
    refs, err = _refs(project)
    if refs is None:
        return [Finding("error", "literature", REFS, err)]
    out: list[Finding] = []
    budget = project.config.budgets.summary_words
    sums = load_summaries(project)
    for key, rec in sums.items():
        def bad(msg, level="error"):
            out.append(Finding(level, "literature", rec.rel, msg))
        if rec.error or rec.model is None:
            bad(_strip(rec.rel, rec.error or "cannot read"))
            continue
        if rec.model.key != key:
            bad(f"key {rec.model.key} differs from the file name ({key})")
        if key not in refs:
            bad(f"no entry for {key} in {REFS}")
        else:
            for kind in ("doi", "arxiv"):
                mine, theirs = getattr(rec.model.ids, kind), getattr(refs[key].ids, kind)
                if mine is not None and mine != theirs:
                    bad(f"ids.{kind} {mine} differs from {REFS} ({theirs or 'none'})")
        missing = missing_sections(rec)
        if missing:
            bad(f"{rec.model.read} summary needs text under: {', '.join(missing)}")
        words = word_count(rec.body)
        if words > budget:
            bad(f"{words} words; target ≤ {budget} (budgets.summary_words)", "warning")

    plan = project.root / "PLAN.md"
    try:
        questions = (set(re.findall(r"\bQ-\d{2}\b", plan.read_text(encoding="utf-8")))
                     if plan.is_file() else None)
    except (OSError, UnicodeDecodeError):
        questions = None
    known = set(scan_ids(project))
    for key, ref in refs.items():
        rec = sums.get(key)
        read = rec.model.read if rec and rec.model and rec.model.key == key else None
        expected = settle_status(ref.status, False, read)
        if ref.status != expected:
            out.append(Finding("error", "literature", REFS,
                               f"{key}: status {ref.status} should be {expected}; {RUN}"))
        for w in ref.wanted_by:
            if w.startswith("Q-"):
                ok = questions is None or w in questions
                where = "PLAN.md"
            elif w.startswith("papers/"):
                ok = (project.root / w).is_dir()
                where = "papers/"
            else:
                ok = w in known
                where = "the project"
            if not ok:
                out.append(Finding("error", "literature", REFS,
                                   f"{key}: wanted_by {w} not found in {where}"))
    return out


@register("literature-generated", fast=True)
def literature_generated(project) -> list[Finding]:
    refs, _ = _refs(project)
    if refs is None:
        return []
    renders = {GENERATED[0]: lambda: render_wanted(refs),
               GENERATED[1]: lambda: render_bib(refs),
               GENERATED[2]: lambda: render_summaries_index(project, refs)}
    out: list[Finding] = []
    for rel, render in renders.items():
        path = project.root / rel
        if not path.is_file():
            if refs:
                out.append(Finding("warning", "literature-generated", rel, RUN))
            continue
        try:
            current = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            current = None
        if current != render():
            out.append(Finding("error", "literature-generated", rel, RUN))
    return out


@register("citations", fast=True)
def citations(project) -> list[Finding]:
    refs, _ = _refs(project)
    if refs is None:
        return []
    out: list[Finding] = []
    sums = load_summaries(project)
    used: dict[str, str] = {}  # key -> first path that uses it
    for key, paths in sorted(scan(project).items()):
        if key not in refs:
            for p in paths:
                out.append(Finding("error", "citations", p,
                                   f"unknown reference {key}; add it: demon refs add …"))
        else:
            used.setdefault(key, paths[0])
    for rec, key in claim_sources(project, refs):
        if key is None:
            src = rec.model.source if isinstance(rec.model.source, dict) else {}
            if rec.model.status == "literature" and not any(
                    src.get(k) for k in ("ref", "doi", "arxiv")):
                msg = "a literature claim needs source.ref"
            else:
                msg = f"source names no entry in {REFS}"
            out.append(Finding("error", "citations", rec.rel, msg))
            continue
        used.setdefault(key, rec.rel)
        checks = getattr(rec.model, "checks", None) or {}
        if checks.get("citation") == "verified":
            s = sums.get(key)
            if not (s and s.model and s.model.read == "full-text"):
                out.append(Finding("error", "citations", rec.rel,
                                   f"citation marked verified but {key} was not read in full"))
    for key, path in sorted(used.items()):
        if key not in sums:
            out.append(Finding("warning", "citations", path,
                               f"{key} is cited but has no summary (demon new summary)"))
    return out
