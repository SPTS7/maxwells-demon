"""STATE.md (small, read first), `demon status`, and the append-only monthly log."""
import datetime
from pathlib import Path

from maxwells_demon import gitutil
from maxwells_demon.checks import run_checks
from maxwells_demon.checks.claims import (PROMOTED, claim_approved, committed_reviews,
                                          per_paper, review_qualifies, study_approved)
from maxwells_demon.checks.records import load_records
from maxwells_demon.frontmatter import read_yaml

AUTO = ("Snapshot", "Active studies", "Pending approvals", "Open decisions")
MANUAL = ("Half-done work", "Next steps")
INACTIVE = ("closed", "dropped", "on-hold")
LIST_LIMIT = 6
PATH_LIMIT = 10
SETUP_STEP = "setup pending → `demon` skill, `setup.md` (interview the user yourself)"
ADOPT_STEP = "write the `## This project` block (`demon adopt guide`, step 7)"
ADOPT_MAPPING_STEP = "import in progress → follow `demon adopt guide`"


def _setup_step(project) -> str:
    """The pending-setup step: an import in progress routes to adopt-project."""
    from maxwells_demon.adopt import STATE_FILE
    path = project.root / STATE_FILE
    if not path.is_file():
        return SETUP_STEP
    try:
        stage = (read_yaml(path) or {}).get("stage")
    except Exception:  # an unreadable state file still means an import is in progress
        stage = None
    return ADOPT_STEP if stage == "applied" else ADOPT_MAPPING_STEP


def _cap(items: list[str], limit: int | None) -> list[str]:
    if limit is None or len(items) <= limit:
        return items
    return items[:limit] + [f"… and {len(items) - limit} more (demon status)"]


def _facts(project) -> dict:
    records = load_records(project)
    reviews = committed_reviews(project)
    ok = [r for r in records if not r.error]
    studies = sorted((r.model for r in ok if r.kind == "study"), key=lambda s: s.id)
    claims = sorted((r.model for r in ok if r.kind == "claim"), key=lambda c: c.id)
    decisions = sorted((r.model for r in ok if r.kind == "decision"), key=lambda d: d.id)
    def awaits(target_id: str) -> str:
        return ("awaits approval" if review_qualifies(project, target_id, reviews=reviews)
                else "awaits review and approval")

    pending = [f"{c.id} ({c.status}) claim {awaits(c.id)}" for c in claims
               if c.status in PROMOTED and not claim_approved(project, c, reviews)]
    pending += [f"{s.id} (closed) study {awaits(s.id)}" for s in studies
                if s.status == "closed" and not study_approved(project, s, reviews)]
    if per_paper(project):
        from maxwells_demon.checks.paper_review import paper_approved, qualifying_review
        from maxwells_demon.papers import load_papers
        pending = [f"{r.slug} paper awaits approval" for r in load_papers(project)
                   if not r.error and r.model.status == "draft"
                   and qualifying_review(project, r.slug) and not paper_approved(project, r)]
    return {
        "active": [f"{s.id} {s.slug}: {s.status}" for s in studies if s.status not in INACTIVE],
        "pending": pending,
        "decisions": [f"{d.id} ({d.date})" for d in decisions if d.status == "open"],
    }


def _bullets(items: list[str], empty: str = "none") -> list[str]:
    return [f"- {i}" if not i.startswith("…") else i for i in items] or [empty]


def _branch(root: Path) -> str:
    try:
        return gitutil.git(root, "rev-parse", "--abbrev-ref", "HEAD")
    except gitutil.GitError:
        return "unknown"


def _short_head(root: Path) -> str:
    try:
        return gitutil.head(root)[:7]
    except gitutil.GitError:
        return "none"


def _uncommitted(root: Path) -> list[str]:
    try:
        return gitutil.porcelain_paths(root)
    except gitutil.GitError:
        return []


def check_counts(project) -> tuple[int, int]:
    """(errors, warnings) of the fast checks."""
    findings = run_checks(project, fast=True)
    errors = sum(f.level == "error" for f in findings)
    return errors, len(findings) - errors


def checks_line(project, counts: tuple[int, int] | None = None) -> str:
    errors, warnings = check_counts(project) if counts is None else counts
    return f"Checks (fast): {errors} errors, {warnings} warnings"


def status_text(project, setup_step: bool = True) -> str:
    """`setup_step=False` when the caller already says setup is pending."""
    from maxwells_demon.nextsteps import LIMIT, next_steps
    facts = _facts(project)
    counts = check_counts(project)
    lines = ["Active studies:", *_bullets(facts["active"]),
             "Pending approvals:", *_bullets(facts["pending"]),
             "Open decisions:", *_bullets(facts["decisions"]),
             checks_line(project, counts)]
    from maxwells_demon.literature.refresh import status_line
    if (lit := status_line(project)) is not None:
        lines.append(lit)
    steps = next_steps(project, errors=counts[0])
    if setup_step and project.config.setup == "pending":
        steps = [_setup_step(project), *steps][:LIMIT]
    lines += ["Next:", *_bullets(steps, "- nothing due")]
    return "\n".join(lines)


def _parse_sections(text: str) -> tuple[str, dict[str, str], list[str]]:
    """Return (title block, {heading: body}, heading order)."""
    title: list[str] = []
    sections: dict[str, list[str]] = {}
    order: list[str] = []
    current = None
    for line in text.splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            if current not in sections:
                sections[current] = []
                order.append(current)
            continue
        (title if current is None else sections[current]).append(line)
    return ("\n".join(title).rstrip(), {k: "\n".join(v).strip("\n") for k, v in sections.items()},
            order)


def save_state(project) -> Path:
    root = project.root
    path = root / "STATE.md"
    title, old, order = _parse_sections(path.read_text(encoding="utf-8") if path.is_file() else "")
    if not title.strip():
        title = f"# State: {root.name}"
    facts = _facts(project)
    short = _short_head(root)
    dirty = _uncommitted(root)
    snapshot = [f"- date: {datetime.date.today().isoformat()}",
                f"- branch: {_branch(root)}", f"- head: {short}"]
    if dirty:
        snapshot.append(f"- uncommitted ({len(dirty)}):")
        snapshot += [f"  - {p}" for p in dirty[:PATH_LIMIT]]
        if len(dirty) > PATH_LIMIT:
            snapshot.append(f"  … and {len(dirty) - PATH_LIMIT} more (demon status)")
    else:
        snapshot.append("- uncommitted: none")
    new = {
        "Snapshot": "\n".join(snapshot),
        "Active studies": "\n".join(_bullets(_cap(facts["active"], LIST_LIMIT))),
        "Pending approvals": "\n".join(_bullets(_cap(facts["pending"], LIST_LIMIT))),
        "Open decisions": "\n".join(_bullets(_cap(facts["decisions"], LIST_LIMIT))),
    }
    parts = [title.rstrip() + "\n"]
    for h in (*AUTO, *MANUAL):
        body = new[h] if h in new else old.get(h, "")
        parts.append(f"## {h}\n\n{body}\n" if body.strip() else f"## {h}\n")
    for h in order:  # unknown sections the user added: keep verbatim
        if h not in AUTO and h not in MANUAL:
            parts.append(f"## {h}\n\n{old[h]}\n" if old[h].strip() else f"## {h}\n")
    path.write_text("\n".join(parts), encoding="utf-8", newline="\n")

    today = datetime.date.today()
    logp = root / "log" / f"{today:%Y-%m}.md"
    logp.parent.mkdir(parents=True, exist_ok=True)
    existing = logp.read_text(encoding="utf-8") if logp.is_file() else f"# Log {today:%Y-%m}\n"
    entry = f"\n## {today.isoformat()} {short}\n\n- (fill in: what was done)\n"
    logp.write_text(existing.rstrip("\n") + "\n" + entry, encoding="utf-8", newline="\n")
    return path
