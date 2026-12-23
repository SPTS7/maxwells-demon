"""Coverage of an import: what was mapped, what is missing, what stays only in archive/."""

from __future__ import annotations

import os
import subprocess
from collections import Counter
from dataclasses import dataclass, field

from maxwells_demon import gitutil
from maxwells_demon.adopt import AdoptError, _root, load_adopt_state, load_mapping
from maxwells_demon.adopt import split as splitmod
from maxwells_demon.adopt.inventory import inventory
from maxwells_demon.adopt.mapping import resolve
from maxwells_demon.aliases import alias_map, norm
from maxwells_demon.checks import run_checks
from maxwells_demon.checks.claims import PROMOTED, claim_approved, committed_reviews
from maxwells_demon.checks.records import load_records
from maxwells_demon.frontmatter import read_yaml
from maxwells_demon.project import Project

MAX_LINES = 60
_CAP = 10
_PLACEHOLDER = "Not set up yet"
_ACTIONS = (("move", "moved"), ("keep", "kept"), ("archive", "archived"), ("split", "split"))


@dataclass
class Report:
    total: int = 0
    by_action: dict[str, int] = field(default_factory=dict)
    unmapped: list[str] = field(default_factory=list)
    missing: list[tuple[str, str]] = field(default_factory=list)
    uncovered: dict[str, list[tuple[int, int]]] = field(default_factory=dict)
    alias_problems: list[str] = field(default_factory=list)
    errors: dict[str, int] = field(default_factory=dict)
    warnings: dict[str, int] = field(default_factory=dict)
    todo: list[str] = field(default_factory=list)
    left_behind: list[str] = field(default_factory=list)  # info only, never NOT OK
    applied: bool = False

    @property
    def ok(self) -> bool:
        return (self.applied and not self.unmapped and not self.missing
                and not self.alias_problems and not self.errors)

    def reasons(self) -> list[str]:
        out = []
        if not self.applied:
            out.append("the mapping is not applied yet")
        if self.unmapped:
            out.append(f"{len(self.unmapped)} unmapped files")
        if self.missing:
            out.append(f"{len(self.missing)} missing destinations")
        if self.alias_problems:
            out.append(f"{len(self.alias_problems)} alias problems")
        if self.errors:
            out.append(f"{sum(self.errors.values())} check errors")
        return out


def _project(project) -> Project:
    return project if isinstance(project, Project) else Project.find(_root(project))


def _splits(root, base: str, res, mapping):
    """(entry, pieces, text) of every split entry that names a file of the start commit."""
    for b in mapping.batches:
        for e in b.entries:
            if e.action != "split" or e.from_ not in res.assigned:
                continue
            data = gitutil.show_bytes(root, base, e.from_)
            if data is None:
                continue
            try:
                text = splitmod.decode(data, e.from_)
                yield e, splitmod.pieces(text, e), text
            except AdoptError:
                continue  # apply reports it; the coverage of the rest still counts


def _left_behind(root, moved_from: list[str]) -> list[str]:
    """Ignored files (or ignored folders, as `dir/`) under a folder that held a moved,
    archived or split file: git moved the tracked files and left these where they were."""
    dirs = {p.rsplit("/", 1)[0] for p in moved_from if "/" in p}
    if not dirs:
        return []
    proc = subprocess.run(["git", "ls-files", "-z", "--others", "--ignored",
                           "--exclude-standard", "--directory"], cwd=root, capture_output=True)
    if proc.returncode != 0:
        return []
    out = []
    for path in proc.stdout.decode("utf-8", errors="surrogateescape").split("\0"):
        parts = path.rstrip("/").split("/")[:-1]
        if path and not path.startswith(".demon/") and any(
                "/".join(parts[:n]) in dirs for n in range(1, len(parts) + 1)):
            out.append(path)
    return sorted(out)


def _todo(project: Project) -> list[str]:
    root = project.root
    todo = []
    papers = root / "papers"
    if papers.is_dir():
        for p in sorted(papers.iterdir()):
            if not p.is_dir():
                continue
            try:
                meta = read_yaml(p / "paper.yaml") if (p / "paper.yaml").is_file() else {}
            except Exception:  # malformed YAML is a to-do, never a crash
                meta = {}
            title = meta.get("title") if isinstance(meta, dict) else None
            if not (isinstance(title, str) and title.strip()):
                todo.append(f"papers/{p.name}/: fill in paper.yaml (title, studies, claims, "
                            f"figures)")
    agents = root / "AGENTS.md"
    if agents.is_file() and _PLACEHOLDER in agents.read_text(encoding="utf-8", errors="replace"):
        todo.append("AGENTS.md: write the `## This project` block (demon adopt guide, step 7)")
    records = [r for r in load_records(project) if not r.error]
    reviews = committed_reviews(project)
    pending = Counter(r.model.status for r in records if r.kind == "claim"
                      and r.model.status in PROMOTED and not claim_approved(project, r.model,
                                                                             reviews))
    todo += [f"{n} {status} claims pending approval" for status, n in sorted(pending.items())]
    todo += [f"{r.model.id} {r.model.slug}: imported study is on-hold; resume, close or drop it"
             for r in records if r.kind == "study" and r.model.status == "on-hold"
             and r.model.imported is not None]
    return todo


def build(project) -> Report:
    root = _root(project)
    st = load_adopt_state(project)
    mapping = load_mapping(project)
    items = inventory(root, st.base)
    res = resolve(mapping, items)
    r = Report(total=len(items), unmapped=list(res.unmapped), applied=st.stage == "applied")
    r.by_action = dict(Counter(e.action for _, e in res.assigned.values()))
    aliases: list[str] = []
    for e, found, text in _splits(root, st.base, res, mapping):
        ranges = splitmod.uncovered(text, found)
        if ranges:
            r.uncovered[e.from_] = ranges
        aliases += [p.fields["alias"] for p in found if p.kind == "claim"]
    if not r.applied:
        return r
    proj = _project(project)
    for old, (_, e) in sorted(res.assigned.items()):
        dest = old if e.action == "keep" else res.dest[old]
        if not os.path.lexists(root / dest):
            r.missing.append((old, dest))
    found = alias_map(proj)
    r.alias_problems = [f"{a}: maps to {len(found.get(norm(a), []))} claims, expected 1"
                        for a in aliases if len(found.get(norm(a), [])) != 1]
    for f in run_checks(proj):
        bucket = r.errors if f.level == "error" else r.warnings
        bucket[f.rule] = bucket.get(f.rule, 0) + 1
    r.todo = _todo(proj)
    r.left_behind = _left_behind(root, [old for old, (_, e) in res.assigned.items()
                                        if e.action != "keep"])
    return r


def _section(out: list[str], title: str, lines: list[str], cap: int) -> None:
    if not lines:
        return
    out.append(f"{title}:")
    out += [f"  {x}" for x in lines[:cap]]
    if len(lines) > cap:
        out.append(f"  … {len(lines) - cap} more")


def _ranges(ranges: list[tuple[int, int]]) -> str:
    return ", ".join(f"{a}-{b}" for a, b in ranges[:3])


def _lines(r: Report, cap: int) -> list[str]:
    mapped = r.total - len(r.unmapped)
    parts = ", ".join(f"{r.by_action.get(k, 0)} {word}" for k, word in _ACTIONS)
    out = [f"coverage: {mapped}/{r.total} files ({parts})"]
    _section(out, "unmapped", r.unmapped, cap)
    _section(out, "missing", [f"{a} -> {b}" for a, b in r.missing], cap)
    _section(out, "alias problems", r.alias_problems, cap)
    _section(out, "check errors", [f"{k}: {v}" for k, v in sorted(r.errors.items())], cap)
    _section(out, "check warnings", [f"{k}: {v}" for k, v in sorted(r.warnings.items())], cap)
    _section(out, "only in archive/",
             [f"{f}: {sum(b - a + 1 for a, b in rg)} lines in {len(rg)} "
              f"range{'s' if len(rg) != 1 else ''} stay only in archive/ ({_ranges(rg)})"
              for f, rg in sorted(r.uncovered.items())], cap)
    _section(out, "todo", r.todo, cap)
    _section(out, "ignored files left at old paths", r.left_behind, cap)
    reasons = r.reasons()
    out.append("OK" if r.ok else "NOT OK: " + "; ".join(reasons))
    return out


def render(r: Report) -> str:
    cap = _CAP
    out = _lines(r, cap)
    while len(out) > MAX_LINES and cap > 1:
        cap -= 1
        out = _lines(r, cap)
    return "\n".join(out) + "\n"
