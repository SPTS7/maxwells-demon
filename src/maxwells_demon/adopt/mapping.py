"""Resolve a mapping against the inventory, validate it, and show one batch.

Pure: nothing here reads or writes the tree. Every problem is one line starting with
`<batch id>: <from>: ` so the agent can find the entry to fix."""

import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Protocol

from maxwells_demon.adopt import PLAN_BATCH, AdoptError
from maxwells_demon.gitutil import glob_match
from maxwells_demon.model.adopt import Entry, Mapping
from maxwells_demon.model.paper import SLUG


class Item(Protocol):
    """What the mapping needs of an inventory item (adopt.inventory.Item fits)."""
    path: str
    mode: str
    size: int


# A kept file may not sit here: demon owns these paths.
KEEP_FORBIDDEN = ["AGENTS.md", "CLAUDE.md", "STATE.md", "PLAN.md", "claims/**",
                  "studies/**", "decisions/**", "log/**", "archive/**", "literature/**",
                  ".claude/agents/**", ".claude/skills/**", ".agents/**",
                  ".github/workflows/demon-check.yml"]

# A `move` or `note` may not write here.
DEST_FORBIDDEN = ["AGENTS.md", "CLAUDE.md", "STATE.md", "PLAN.md", ".git/**", ".demon/**",
                  ".claude/**", ".agents/**", "claims/**", "decisions/**", "log/**",
                  "archive/**", "literature/**", "studies/*/study.yaml",
                  "studies/*/runs/**", "studies/*/reviews/**", "papers/*/paper.yaml",
                  "papers/*/reviews/**"]

# Files demon itself creates when the import is applied (besides each declared study's
# study.yaml and params.yaml).
DEMON_CREATED = ["AGENTS.md", "CLAUDE.md", "STATE.md", "PLAN.md", "archive/INDEX.md",
                 "archive/reasons.yaml", "archive/.gitkeep", "claims/INDEX.md",
                 "library/REGISTRY.md", ".github/workflows/demon-check.yml",
                 ".demon/generated.json"]

SPLIT_MAX = 20_000_000  # bytes; larger files are kept, moved or archived whole
_SPECIAL = {"120000": "symlink", "160000": "submodule"}
_AMENDMENT = re.compile(r"A-\d{2}-\d{4}-\d{2}-\d{2}\.md")
_GLOB_CHARS = set("*?[")
_SHOW_MAX = 60
_PROBLEMS_MAX = 20


def archive_path(old: str) -> str:
    return f"archive/{old}"


def _special(item: Item) -> str | None:
    return _SPECIAL.get(item.mode)


@dataclass
class Resolution:
    assigned: dict[str, tuple[str, Entry]] = field(default_factory=dict)
    dest: dict[str, str] = field(default_factory=dict)
    unmapped: list[str] = field(default_factory=list)
    unused: list[tuple[str, str]] = field(default_factory=list)


def _entries(mapping: Mapping):
    for b in mapping.batches:
        for e in b.entries:
            yield b.id, e


def _literal_prefix(pattern: str) -> str:
    """The directories of a glob before its first segment with a glob character."""
    out = []
    for seg in pattern.split("/")[:-1]:
        if _GLOB_CHARS & set(seg):
            break
        out.append(seg + "/")
    return "".join(out)


def _is_glob(entry: Entry, paths: set[str]) -> bool:
    return bool(_GLOB_CHARS & set(entry.from_)) and entry.from_ not in paths


def _dest(entry: Entry, path: str, exact: bool) -> str:
    if entry.action == "keep":
        return path
    if entry.action in ("archive", "split"):
        return archive_path(path)
    if exact:
        return entry.to
    to = entry.to if entry.to.endswith("/") else entry.to + "/"
    return to + path[len(_literal_prefix(entry.from_)):]


def resolve(mapping: Mapping, items: list[Item]) -> Resolution:
    """Assign each file to the first entry naming it exactly, else the first whose glob
    matches it."""
    entries = list(_entries(mapping))
    exact: dict[str, tuple[str, Entry]] = {}
    for bid, e in entries:
        exact.setdefault(e.from_, (bid, e))
    res = Resolution()
    used: set[int] = set()
    for item in sorted(items, key=lambda i: i.path):
        p = item.path
        if p in exact:
            hit, is_exact = exact[p], True
        else:
            hit = next(((b, e) for b, e in entries if glob_match(p, e.from_)), None)
            is_exact = False
        if hit is None:
            res.unmapped.append(p)
            continue
        res.assigned[p] = hit
        res.dest[p] = _dest(hit[1], p, is_exact)
        used.add(id(hit[1]))
    res.unused = [(b, e.from_) for b, e in entries if id(e) not in used]
    return res


def _study_dirs(mapping: Mapping) -> dict[str, str]:
    """study id -> its folder name `<id>-<slug>`."""
    return {s.id: f"{s.id}-{s.slug}" for s in mapping.studies}


def _forbidden(path: str, patterns: list[str]) -> str | None:
    folded = path.casefold()
    return next((p for p in patterns if glob_match(folded, p.casefold())), None)


def _dest_problems(dest: str, dirs: set[str]) -> list[str]:
    """Why a move or note may not write `dest` (empty = fine)."""
    if "\\" in dest:
        return [f"destination {dest} uses \\; write paths with /"]
    if dest.startswith("/") or re.match(r"[A-Za-z]:", dest):
        return [f"destination {dest} is absolute; give a path inside the repository"]
    segs = dest.split("/")
    if ".." in segs or "." in segs or "" in segs[:-1]:
        return [f"destination {dest} must be a plain relative path (no .., . or //)"]
    if (hit := _forbidden(dest, DEST_FORBIDDEN)) is not None:
        return [f"destination {dest} may not be written by the import ({hit} is demon's)"]
    out = []
    if segs[0] == "studies" and (len(segs) < 3 or segs[1] not in dirs):
        out.append(f"destination {dest} is under studies/ but not inside the folder "
                   f"studies/<id>-<slug>/ of a declared study")
    if segs[0] == "papers" and (len(segs) < 3 or not re.match(SLUG, segs[1])):
        out.append(f"destination {dest} must be inside papers/<slug>/ with a slug "
                   f"matching {SLUG}")
    return out


def problems(mapping: Mapping, res: Resolution, items: list[Item]) -> list[str]:
    """Every problem of the mapping; empty = it can be applied once nothing is unmapped."""
    out: list[str] = []
    seen: set[str] = set()

    def add(bid: str, frm: str, msg: str) -> None:
        line = f"{bid}: {frm}: {msg}"
        if line not in seen:
            seen.add(line)
            out.append(line)

    by_path = {i.path: i for i in items}
    paths = set(by_path)
    dirs = _study_dirs(mapping)
    dir_names = set(dirs.values())
    for bid, frm in res.unused:
        add(bid, frm, "matches no file (an earlier entry may already take them)")

    files_of: dict[int, list[str]] = {}
    for p, (_, e) in res.assigned.items():
        files_of.setdefault(id(e), []).append(p)

    # (folded dest) -> [(label, dest, bid, from)]; label None = demon-created
    claims: dict[str, list[tuple[str | None, str, str, str]]] = {}

    def claim(dest: str, who: str | None, bid: str = "", frm: str = "") -> None:
        claims.setdefault(dest.casefold(), []).append((who, dest, bid, frm))

    for d in DEMON_CREATED:
        claim(d, None)
    for sdir in dir_names:
        claim(f"studies/{sdir}/study.yaml", None)
        claim(f"studies/{sdir}/params.yaml", None)

    prereg_src: dict[str, list[tuple[str, str]]] = {}
    for bid, e in _entries(mapping):
        files = sorted(files_of.get(id(e), []))
        glob = _is_glob(e, paths)
        if e.action == "move" and glob and not e.to.endswith("/"):
            add(bid, e.from_, f"a glob move needs a folder: to must end with / (got {e.to})")
        for p in files:
            item = by_path[p]
            special = _special(item)
            dest = res.dest[p]
            claim(dest, f"{bid}: {p} -> {dest}", bid, e.from_)
            if e.action == "keep":
                if (hit := _forbidden(p, KEEP_FORBIDDEN)) is not None:
                    add(bid, e.from_, f"cannot keep {p}: {hit} is demon's; move or "
                                      f"archive it")
            elif e.action == "move":
                if special:
                    add(bid, e.from_, f"{p} is a {special}; keep it"
                        + (" or archive it" if special == "symlink" else ""))
                for msg in _dest_problems(dest, dir_names):
                    add(bid, e.from_, msg)
                _move_record(add, bid, e, dest, dirs, prereg_src)
            elif e.action == "archive":
                if special == "submodule":
                    add(bid, e.from_, f"{p} is a submodule; keep it")
            elif e.action == "split":
                if glob:
                    add(bid, e.from_, "split takes one file, not a glob")
                if special:
                    add(bid, e.from_, f"cannot split {p}: it is a {special}")
                elif item.size >= SPLIT_MAX:
                    add(bid, e.from_, f"cannot split {p}: {item.size} bytes is over 20 MB; "
                                      f"archive or keep it whole")
        if e.action == "split" and not glob:
            for part in e.parts:
                if part.study is not None and part.study not in dirs:
                    add(bid, e.from_, f"part at lines {list(part.lines)} names undeclared "
                                      f"study {part.study}")
                if part.kind == "prereg" and part.study in dirs:
                    prereg_src.setdefault(part.study, []).append((bid, e.from_))
                if part.kind == "note":
                    for msg in _dest_problems(part.to, dir_names):
                        add(bid, e.from_, msg)
                    claim(part.to, f"{bid}: {e.from_} note -> {part.to}", bid, e.from_)

    for entries in claims.values():
        if len(entries) < 2:
            continue
        first = entries[0]
        first_desc = (f"{first[1]}, which demon creates" if first[0] is None else first[0])
        for who, dest, bid, frm in entries[1:]:
            if who is not None:
                add(bid, frm, f"destination {dest} collides with {first_desc}")

    for sid, srcs in prereg_src.items():
        for bid, frm in srcs[1:]:
            add(bid, frm, f"two prereg sources for {sid} (first: {srcs[0][0]}: "
                          f"{srcs[0][1]}); keep one, archive the other")
    for s in mapping.studies:
        if s.status == "preregistered" and s.id not in prereg_src:
            add(PLAN_BATCH, s.id, "declared preregistered but no prereg source; add a "
                                  "prereg part or move, or declare it on-hold")
    return out


def _move_record(add, bid: str, e: Entry, dest: str, dirs: dict[str, str],
                 prereg_src: dict[str, list[tuple[str, str]]]) -> None:
    """A move into a study's prereg.md or amendments/ is a prereg or amendment source."""
    segs = dest.split("/")
    if len(segs) < 3 or segs[0] != "studies":
        return
    sid = next((k for k, v in dirs.items() if v == segs[1]), None)
    if sid is None:
        return
    if segs[2:] == ["prereg.md"]:
        prereg_src.setdefault(sid, []).append((bid, e.from_))
    elif segs[2] == "amendments" and len(segs) == 4 and segs[3] != ".gitkeep":
        if not _AMENDMENT.fullmatch(segs[3]):
            add(bid, e.from_, f"amendment {dest} must be named A-nn-YYYY-MM-DD.md")
        if e.results_seen is None:
            add(bid, e.from_, f"amendment {dest} needs results_seen: true or false")


def batch_ids(mapping: Mapping) -> list[str]:
    return [PLAN_BATCH, *(b.id for b in mapping.batches)]


def _batch_data(mapping: Mapping, batch_id: str) -> dict:
    if batch_id == PLAN_BATCH:
        return mapping.model_dump(mode="json", by_alias=True,
                                  include={"name", "status_map", "questions", "studies"})
    for b in mapping.batches:
        if b.id == batch_id:
            return b.model_dump(mode="json", by_alias=True)
    raise AdoptError(f"no batch {batch_id}; batches: {', '.join(batch_ids(mapping))}")


def batch_hash(mapping: Mapping, batch_id: str) -> str:
    """sha256 of the batch's canonical JSON; B0 covers name, status map, questions and
    studies. Key order in the YAML does not matter; any value change does."""
    text = json.dumps(_batch_data(mapping, batch_id), sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _entry_to(e: Entry) -> str:
    if e.action == "keep":
        return e.from_
    if e.action in ("archive", "split"):
        return archive_path(e.from_)
    return e.to


def show_batch(mapping: Mapping, res: Resolution, items: list[Item], batch_id: str) -> str:
    """One batch for review, at most 60 lines."""
    _batch_data(mapping, batch_id)  # unknown id -> AdoptError
    size = {i.path: i.size for i in items}
    head: list[str] = []
    blocks: list[list[str]] = []
    if batch_id == PLAN_BATCH:
        head.append(f"{PLAN_BATCH} plan: {mapping.name} ({len(mapping.questions)} "
                    f"questions, {len(mapping.studies)} studies)")
        for q in mapping.questions:
            blocks.append([f"question  {q.id}  {q.status}  {q.question}"])
        for s in mapping.studies:
            blocks.append([f"study  {s.id}-{s.slug}  {s.question}  {s.status}  {s.mode}"
                           f"  — {s.why}"])
        if mapping.status_map:
            blocks.append(["status map: " + ", ".join(
                f"{k} -> {v}" for k, v in mapping.status_map.items())])
        else:
            blocks.append(["status map: (empty; every old label -> open)"])
    else:
        batch = next(b for b in mapping.batches if b.id == batch_id)
        head.append(f"{batch.id} {batch.title}")
        files: Counter = Counter()
        nbytes: Counter = Counter()
        count: Counter = Counter()
        for p, (bid, e) in res.assigned.items():
            if bid == batch_id:
                files[e.action] += 1
                nbytes[e.action] += size.get(p, 0)
                count[id(e)] += 1
        for action in ("move", "archive", "keep", "split"):
            if files[action]:
                head.append(f"  {action:<8} {files[action]} files  {nbytes[action]} bytes")
        for e in batch.entries:
            block = [f"{e.action}  {e.from_} -> {_entry_to(e)}  ({count[id(e)]} files)"
                     f"  — {e.reason}"]
            if e.action == "split":
                for r in e.sections:
                    block.append(f"    rule {r.kind} '{r.heading}'"
                                 + (f" within '{r.within}'" if r.within else ""))
                if e.parts:
                    kinds = Counter(p.kind for p in e.parts)
                    block.append("    parts: " + ", ".join(f"{k} {n}" for k, n in
                                                          sorted(kinds.items())))
            blocks.append(block)
    probs = [p for p in problems(mapping, res, items) if p.startswith(f"{batch_id}: ")]
    tail: list[str] = []
    if probs:
        tail.append(f"problems ({len(probs)}):")
        tail += probs[:_PROBLEMS_MAX]
        if len(probs) > _PROBLEMS_MAX:
            tail.append(f"… {len(probs) - _PROBLEMS_MAX} more problems")
    budget = _SHOW_MAX - len(head) - len(tail)
    body: list[str] = []
    for n, block in enumerate(blocks):
        rest = len(blocks) - n
        if len(body) + len(block) > budget - (1 if rest > 1 else 0):
            body.append(f"… {rest} more entries")
            break
        body += block
    return "\n".join(head + body + tail) + "\n"
