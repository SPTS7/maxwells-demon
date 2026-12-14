"""Apply an approved mapping: the one function of the import that changes the tree.

`plan` computes everything and writes nothing; `apply` executes it as one commit, or
rolls back to the commit it started from."""

from __future__ import annotations

import datetime
import os
import re
import subprocess
from dataclasses import dataclass, field
from io import StringIO
from pathlib import Path, PurePosixPath

from maxwells_demon import archive, gitutil, index, registry, scaffold, state, sync
from maxwells_demon.adopt import STATE_FILE as ADOPT_STATE
from maxwells_demon.adopt import (AdoptError, _root, load_adopt_state, load_mapping,
                                  save_adopt_state)
from maxwells_demon.adopt import approval, provenance, skeleton
from maxwells_demon.adopt import split as splitmod
from maxwells_demon.adopt.inventory import drift, inventory
from maxwells_demon.adopt.mapping import problems, resolve
from maxwells_demon.checks.records import DECISION_FILE
from maxwells_demon.frontmatter import _yaml
from maxwells_demon.ids import next_id
from maxwells_demon.lock import content_hash
from maxwells_demon.model.adopt import Entry, Mapping
from maxwells_demon.model.claim import Claim
from maxwells_demon.model.decision import Decision
from maxwells_demon.model.study import StudyMeta
from maxwells_demon.project import Project

_FIRST = 10
_SHOW_MOVES = 20
_CLAIM_FILE = re.compile(r"^C-(\d+)\.md$")
_AMENDMENT = re.compile(r"^(A-\d{2})-(\d{4}-\d{2}-\d{2})\.md$")
# Overwritten in place by the skeleton (tracked files it appends to).
_APPENDED = {".gitignore", ".gitattributes"}


@dataclass
class ApplyPlan:
    moves: list[tuple[str, str]] = field(default_factory=list)  # in execution order
    writes: dict[str, str] = field(default_factory=dict)
    locks: list[str] = field(default_factory=list)
    blocked: list[str] = field(default_factory=list)
    files: int = 0  # files tracked at the start commit
    records: list[tuple[str, str, str, str]] = field(default_factory=list)  # id, kind, alias, text

    def _record_lines(self, full: bool) -> list[str]:
        lines = [f"  {i}  {k}" + (f"  ({a})" if a else "") + f"  {t}"
                 for i, k, a, t in self.records if k == "claim"]
        others = [f"  {i}  {k}" + (f"  ({a})" if a else "") + f"  {t}"
                  for i, k, a, t in self.records if k != "claim"]
        if not full and len(others) > _SHOW_MOVES:
            others = others[:_SHOW_MOVES] + [f"  … and {len(others) - _SHOW_MOVES} more"]
        return lines + others

    def summary(self, full: bool = False) -> str:
        out = [f"apply: {len(self.moves)} moves, {len(self.writes)} new records, "
               f"{len(self.locks)} imported locks, {len(self.blocked)} blockers"]
        if self.moves:
            out.append("moves:")
            out += [f"  {a} -> {b}" for a, b in self.moves[:_SHOW_MOVES]]
            if len(self.moves) > _SHOW_MOVES:
                out.append(f"  … {len(self.moves) - _SHOW_MOVES} more")
        if self.writes:
            out.append("new records:")
            if self.records:
                out += self._record_lines(full)
                kept = {i for i, *_ in self.records}
                rest = [p for p in self.writes if not any(k in p for k in kept)]
                if rest:
                    out.append(f"  and {len(rest)} other new files")
            else:
                out += [f"  {p}" for p in self.writes]
        if self.locks:
            out.append("locks: " + ", ".join(self.locks))
        if self.blocked:
            out.append(f"blocked ({len(self.blocked)}):")
            out += [f"  - {b}" for b in self.blocked]
        return "\n".join(out) + "\n"


@dataclass
class _Source:
    """Text that becomes a study's preregistration or one of its amendments."""
    study: str
    kind: str  # prereg | amendment
    old: str
    lines: tuple[int, int] | None
    data: bytes  # the bytes written at `dest`
    dest: str
    lock_commit: str | None = None
    results_seen: bool | None = None
    aid: str | None = None
    date: str | None = None  # amendment file date from its moved name


def _project(project) -> Project:
    return project if isinstance(project, Project) else Project.find(_root(project))


def _clip(text: str, n: int = 80) -> str:
    return " ".join(text.split())[:n]


def _first(paths: list[str], n: int = _FIRST) -> str:
    return ", ".join(paths[:n]) + (f" and {len(paths) - n} more" if len(paths) > n else "")


def _branch(root: Path) -> str:
    return subprocess.run(["git", "branch", "--show-current"], cwd=root, capture_output=True,
                          text=True, encoding="utf-8").stdout.strip()


def _ignored(root: Path, paths: list[str], no_index: bool = True) -> list[str]:
    """Paths the repository's ignore rules match: tracked or not (`no_index`), else only
    those git would leave untracked."""
    if not paths:
        return []
    args = ["git", "check-ignore", *(["--no-index"] if no_index else []), "--stdin", "-z"]
    proc = subprocess.run(args, cwd=root,
                          input="\0".join(paths).encode("utf-8") + b"\0", capture_output=True)
    if proc.returncode not in (0, 1):
        raise gitutil.GitError("git check-ignore failed: "
                               + proc.stderr.decode(errors="replace").strip())
    return sorted(x for x in proc.stdout.decode("utf-8", "surrogateescape").split("\0") if x)


def _order(moves: list[tuple[str, str]]) -> tuple[list[tuple[str, str]], list[str]]:
    """Order moves so a destination another source still occupies (that path, a parent
    folder of it, or a folder holding it) is vacated first. Returns (order, cycles)."""
    src = {s.casefold(): k for k, (s, _) in enumerate(moves)}
    under: dict[str, list[int]] = {}
    for k, (s, _) in enumerate(moves):
        parts = s.casefold().split("/")
        for n in range(1, len(parts)):
            under.setdefault("/".join(parts[:n]), []).append(k)
    after: dict[int, set[int]] = {k: set() for k in range(len(moves))}
    for k, (_, d) in enumerate(moves):
        key = d.casefold()
        parts = key.split("/")
        blockers = {src[a] for a in ("/".join(parts[:n]) for n in range(1, len(parts) + 1))
                    if a in src}
        blockers |= set(under.get(key, []))
        after[k] = {b for b in blockers if b != k}
    done: list[int] = []
    placed: set[int] = set()
    pending = list(range(len(moves)))
    while pending:
        ready = [k for k in pending if after[k] <= placed]
        if not ready:
            break
        for k in ready:
            done.append(k)
            placed.add(k)
        pending = [k for k in pending if k not in placed]
    cycles = []
    if pending:
        shown = [f"{moves[k][0]} -> {moves[k][1]}" for k in pending]
        cycles.append(f"move cycle: {_first(shown)}; move one of them through another path "
                      f"in a separate entry, or archive it")
    return [moves[k] for k in done], cycles


def _highest(dests: list[str], prefix: str) -> int:
    """Highest ID of kind `prefix` (C or D) that the moves bring under archive/."""
    top = 0
    for d in dests:
        p = PurePosixPath(d)
        if p.parts[0] != "archive":
            continue
        container = {"C": "claims", "D": "decisions"}[prefix]
        if len(p.parts) != 2 and p.parent.name != container:
            continue
        m = _CLAIM_FILE.match(p.name) if prefix == "C" else DECISION_FILE.match(p.name)
        if m:
            top = max(top, int(m.group(1) if prefix == "C" else m.group(1)[2:]))
    return top


def _md(meta: dict, body: str) -> str:
    buf = StringIO()
    _yaml().dump(meta, buf)
    return f"---\n{buf.getvalue()}---\n{body}"


def _yaml_text(data: dict) -> str:
    buf = StringIO()
    _yaml().dump(data, buf)
    return buf.getvalue()


def _study_dest(dest: str, dirs: dict[str, str]) -> tuple[str, list[str]] | None:
    """(study id, path below its folder) when `dest` is inside a declared study's folder."""
    segs = dest.split("/")
    if len(segs) < 3 or segs[0] != "studies":
        return None
    sid = next((k for k, v in dirs.items() if v == segs[1]), None)
    return None if sid is None else (sid, segs[2:])


def _case_problems(dest: str, dirs: dict[str, str]) -> list[str]:
    segs = dest.split("/")
    if len(segs) < 2 or segs[0].casefold() != "studies":
        return []
    want = next((v for v in dirs.values() if v.casefold() == segs[1].casefold()), None)
    if want is None or (segs[0] == "studies" and segs[1] == want):
        return []
    fixed = "/".join(["studies", want, *segs[2:]])
    return [f"destination {dest}: write it as {fixed} (studies/<id>-<slug>/ in exact case)"]


def _build(project: Project, mapping: Mapping, base: str, res, items) -> ApplyPlan:
    """Moves, record texts and locks. Raises AdoptError on the first split, provenance or
    layout problem it meets; returns blockers it can list in full on the plan."""
    root = project.root
    out = ApplyPlan(files=len(items))
    blocked = out.blocked
    dirs = {s.id: f"{s.id}-{s.slug}" for s in mapping.studies}
    batch_of = {id(e): b.id for b in mapping.batches for e in b.entries}

    # 1. Moves (split and archive originals go to archive/).
    moves = [(p, res.dest[p]) for p, (_, e) in sorted(res.assigned.items())
             if e.action != "keep"]
    ordered, cycles = _order(moves)
    blocked += cycles
    out.moves = ordered if not cycles else moves
    move_src = {s for s, _ in moves}

    for p, d in moves:
        _, e = res.assigned[p]
        if e.action == "move":
            blocked += [f"{batch_of[id(e)]}: {e.from_}: {m}" for m in _case_problems(d, dirs)]

    # 2. Records from pieces, and prereg/amendment sources.
    sources: list[_Source] = []
    claims: list[tuple[dict, str]] = []
    decisions: list[tuple[dict, str, str]] = []
    logs: list[tuple[str, int, str]] = []  # (date key, order, text) per month below
    log_month: dict[int, str] = {}
    notes: dict[str, str] = {}
    amend_no: dict[str, int] = {}

    for b in mapping.batches:
        for e in b.entries:
            if e.action == "move":
                for p in sorted(x for x, (_, ee) in res.assigned.items() if ee is e):
                    _move_source(root, base, e, p, res.dest[p], dirs, sources)
            if e.action != "split" or e.from_ not in res.assigned:
                continue
            numbers = {}
            for part in e.parts:
                if part.kind == "amendment" and part.study in dirs:
                    n = amend_no[part.study] = amend_no.get(part.study, 0) + 1
                    numbers[(part.lines[0], part.lines[1])] = f"A-{n:02d}"
            data = gitutil.show_bytes(root, base, e.from_)
            if data is None:
                raise AdoptError(f"{e.from_}: not found at the start commit {base[:12]}")
            text = splitmod.decode(data, e.from_)
            for piece in splitmod.pieces(text, e):
                f = piece.fields
                a, z = piece.lines
                where = f"{b.id}: {e.from_}: lines {a}-{z}"
                if piece.kind in ("prereg", "amendment") and f["study"] not in dirs:
                    continue  # an undeclared study: a mapping problem already
                if piece.kind == "claim":
                    claims.append(({"statement": f["statement"],
                                    "status": mapping.status_map.get(f.get("label"), "open"),
                                    "values": f.get("values", {}), "units": f.get("units", {}),
                                    "aliases": [f["alias"]],
                                    "source": {"imported": f"{e.from_}:{a}-{z}",
                                               "commit": base},
                                    "checks": {"import": "unverified"}}, piece.text))
                elif piece.kind == "decision":
                    date = f.get("date")
                    if date is None:
                        date = provenance.commit_date(root, provenance.original_commit(
                            root, base, e.from_, (a, z)))
                    meta = {"date": date, "status": "decided"}
                    if f.get("outcome"):
                        meta["outcome"] = f["outcome"]
                    decisions.append((meta, f["slug"], piece.text))
                elif piece.kind == "log":
                    key = str(f.get("date") or f["month"])
                    log_month[len(logs)] = f["month"]
                    logs.append((key, len(logs), piece.text))
                elif piece.kind == "note":
                    to = f["to"]
                    blocked += [f"{where}: {m}" for m in _case_problems(to, dirs)]
                    at = _study_dest(to, dirs)
                    if at and at[1][0] == "amendments":
                        blocked.append(f"{where}: a note cannot go into amendments/ (it "
                                       f"carries no results_seen); use an amendment part")
                        continue
                    if at and at[1] == ["prereg.md"]:
                        sources.append(_Source(at[0], "prereg", e.from_, (a, z),
                                               piece.text.encode("utf-8"), to))
                        continue
                    notes[to] = piece.text
                elif piece.kind == "prereg":
                    sources.append(_Source(f["study"], "prereg", e.from_, (a, z),
                                           piece.text.encode("utf-8"),
                                           f"studies/{dirs[f['study']]}/prereg.md",
                                           lock_commit=f.get("lock_commit")))
                elif piece.kind == "amendment":
                    sources.append(_Source(f["study"], "amendment", e.from_, (a, z),
                                           piece.text.encode("utf-8"), "",
                                           lock_commit=f.get("lock_commit"),
                                           results_seen=f["results_seen"],
                                           aid=numbers[(a, z)]))

    # 3. Imported locks: original commits, amendment file names.
    for s in sources:
        text = s.data.decode("utf-8", "replace")
        if s.lock_commit:
            problem = provenance.verify(root, s.lock_commit, s.old, text)
            if problem:
                blocked.append(f"{s.study} {s.kind} from {s.old}: lock_commit {problem}")
                continue
            commit = s.lock_commit
        else:
            commit = provenance.original_commit(root, base, s.old, s.lines)
        s.lock_commit = commit
        if s.kind == "amendment" and not s.dest:
            day = provenance.commit_date(root, commit).isoformat()
            s.dest = f"studies/{dirs[s.study]}/amendments/{s.aid}-{day}.md"

    # IDs: one past the highest already in the tree or brought into archive/ by a move.
    dests = [d for _, d in moves]
    c_next = max(int(next_id(project, "claim")[2:]), _highest(dests, "C") + 1)
    d_next = max(int(next_id(project, "decision")[2:]), _highest(dests, "D") + 1)
    writes = out.writes
    for meta, body in claims:
        cid = f"C-{c_next:04d}"
        c_next += 1
        Claim(id=cid, **meta)  # validates values and units
        writes[f"claims/{cid}.md"] = _md({"id": cid, **meta}, "\n" + body)
        out.records.append((cid, "claim", meta["aliases"][0], _clip(meta["statement"])))
    for meta, slug, body in decisions:
        did = f"D-{d_next:03d}"
        d_next += 1
        full = {"id": did, **meta}
        Decision(**full)
        full["date"] = full["date"].isoformat()
        writes[f"decisions/{did}-{slug}.md"] = _md(full, "\n" + body)
        out.records.append((did, "decision", "", _clip(body.lstrip("# \n").split("\n")[0])))
    by_month: dict[str, list[tuple[str, int, str]]] = {}
    for item in logs:
        by_month.setdefault(log_month[item[1]], []).append(item)
    for month in sorted(by_month):
        texts = [t for _, _, t in sorted(by_month[month])]
        writes[f"log/{month}.md"] = f"# Log {month}\n\n" + "\n".join(texts)
        out.records.append((f"log/{month}", "log", "", f"{len(texts)} entries"))
    for to, text in notes.items():
        writes[to] = text
    for s in sources:
        if s.dest not in dests:  # a moved file is written by git mv
            writes[s.dest] = s.data.decode("utf-8")

    # 4. study.yaml of every declared study.
    for st in mapping.studies:
        own = [s for s in sources if s.study == st.id and s.lock_commit]
        prereg = next((s for s in own if s.kind == "prereg"), None)
        amends = sorted((s for s in own if s.kind == "amendment"), key=lambda s: s.aid)
        meta: dict = {"id": st.id, "slug": st.slug, "question": st.question,
                      "status": st.status, "mode": st.mode}
        if amends and prereg is None:
            blocked.append(f"{st.id}: amendments without a preregistration; add a prereg "
                           f"part or move for {st.id}")
        if prereg is not None:
            meta["lock_hash"] = content_hash(prereg.data)
            meta["amendments"] = [{"id": s.aid, "hash": content_hash(s.data),
                                   "results_seen": bool(s.results_seen)} for s in amends]
            meta["imported"] = {"path": prereg.old, "commit": prereg.lock_commit,
                                "amendments": {s.aid: {"commit": s.lock_commit, "path": s.old}
                                               for s in amends}}
            out.locks.append(st.id)
            out.locks += [f"{st.id}/{s.aid}" for s in amends]
        StudyMeta(**meta)
        writes[f"studies/{dirs[st.id]}/study.yaml"] = _yaml_text(meta)

    # S2 / S3: never overwrite an untracked file, never write where git will not track.
    for p in writes:
        if (root / p).exists() and p not in move_src:
            blocked.append(f"{p} exists on disk and is not tracked; apply would overwrite it "
                           f"(remove or rename it)")
    ignored = _ignored(root, sorted({*dests, *writes, *_created_paths(project, dirs)}))
    if ignored:
        blocked.append(f"{len(ignored)} destinations are ignored by .gitignore, so git would "
                       f"not track them: {_first(ignored)}; change the ignore rules or the "
                       f"mapping")
    return out


_STUDY_SUBDIRS = ("amendments", "runs", "analysis", "reviews", "notes")


def _demon_ignores(rel: str) -> bool:
    """Ignored by a folder line demon itself adds to .gitignore (the skeleton skips it)."""
    for line in scaffold.GITIGNORE.splitlines():
        d = line.strip().strip("/")
        if line.strip().endswith("/") and "/" in d and (rel == d or rel.startswith(d + "/")):
            return True
    return False


def _created_paths(project: Project, dirs: dict[str, str]) -> list[str]:
    """Every path besides the records that apply or sync may create: templates, indexes,
    the skeleton's study files and .gitkeeps, and what sync would write."""
    out = ["AGENTS.md", "CLAUDE.md", "STATE.md", "PLAN.md", ".gitignore", ".gitattributes",
           "archive/reasons.yaml", "archive/INDEX.md", "claims/INDEX.md",
           "library/REGISTRY.md", ADOPT_STATE, f"log/{datetime.date.today():%Y-%m}.md"]
    out += [f"{d}/.gitkeep" for d in scaffold.DIRS if not _demon_ignores(f"{d}/.gitkeep")]
    for d in dirs.values():
        out += [f"studies/{d}/study.md", f"studies/{d}/params.yaml"]
        out += [f"studies/{d}/{sub}/.gitkeep" for sub in _STUDY_SUBDIRS]
    out += list(sync.build_plan(project).write)
    return out


def _move_source(root: Path, base: str, e: Entry, old: str, dest: str,
                 dirs: dict[str, str], sources: list[_Source]) -> None:
    """A move into a study's prereg.md or amendments/A-nn-date.md is an import source."""
    at = _study_dest(dest, dirs)
    if at is None:
        return
    sid, rest = at
    if rest == ["prereg.md"]:
        kind, aid = "prereg", None
    elif len(rest) == 2 and rest[0] == "amendments" and (m := _AMENDMENT.match(rest[1])):
        kind, aid = "amendment", m.group(1)
    else:
        return
    data = gitutil.show_bytes(root, base, old) or b""
    sources.append(_Source(sid, kind, old, None, data, dest, lock_commit=e.lock_commit,
                           results_seen=e.results_seen, aid=aid))


def plan(project) -> ApplyPlan:
    """What apply would do, and everything that stops it. Writes nothing."""
    project = _project(project)
    root = project.root
    st = load_adopt_state(project)
    mapping = load_mapping(project)
    blocked: list[str] = []
    branch = _branch(root)
    if branch != st.branch:
        blocked.append(f"not on branch {st.branch} (on {branch or 'a detached HEAD'}); "
                       f"git switch {st.branch}")
    if st.stage == "applied":
        blocked.append("the mapping was already applied; nothing to do")
        return ApplyPlan(blocked=blocked)
    moved = drift(project, st)
    if moved:
        blocked.append(f"the tree changed since the import started: {_first(moved)}")
    dirty = gitutil.porcelain_paths(root)
    if dirty:
        blocked.append(f"the working tree is not clean; commit or remove: {_first(dirty)}")
    items = inventory(root, st.base)
    res = resolve(mapping, items)
    if res.unmapped:
        blocked.append(f"{len(res.unmapped)} files unmapped (first {_FIRST}: "
                       f"{', '.join(res.unmapped[:_FIRST])}); add entries for them")
    blocked += problems(mapping, res, items)
    staying = [n for n in skeleton.APPENDED  # moved or archived away: nothing to append to
               if n not in res.assigned or res.assigned[n][1].action == "keep"]
    blocked += skeleton.unreadable(root, staying)
    for batch, s in approval.status(project).items():
        if s != "approved":
            blocked.append(f"{batch} is {s}; the user runs: demon adopt approve {batch}")
    try:
        built = _build(project, mapping, st.base, res, items)
    except (AdoptError, ValueError, KeyError, gitutil.GitError, sync.SyncError) as e:
        out = ApplyPlan(files=len(items))
        out.blocked = blocked + [" ".join(str(e).split())]
        return out
    built.blocked = blocked + built.blocked
    return built


def _commit(root: Path, subject: str, locks: list[str]) -> str:
    """Commit what is staged, without passing thousands of paths on the command line."""
    trailers = ["Demon-Adopt: applied", *(f"Demon-Lock: {x}" for x in locks)]
    gitutil.git(root, "commit", "-q", "--no-verify", "-m", subject, "-m", "\n".join(trailers))
    return gitutil.head(root)


class _Touched:
    """Every path apply or sync writes, and which of them (and of their folders) did not
    exist before: on roll-back exactly those are deleted."""

    def __init__(self, root: Path):
        self.root = root
        self.paths: list[str] = []
        self.new: list[Path] = []
        self.new_dirs: list[Path] = []
        self._seen: set[str] = set()

    def dir(self, path: Path) -> None:
        for d in [path, *path.parents]:
            if d == self.root or d.exists():
                break
            if d not in self.new_dirs:
                self.new_dirs.append(d)

    def __call__(self, *rels: str) -> None:
        for rel in rels:
            if rel in self._seen:
                continue
            self._seen.add(rel)
            self.paths.append(rel)
            path = self.root / rel
            if not os.path.lexists(path):
                self.new.append(path)
            self.dir(path.parent)


def _write_new(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as f:
        f.write(text)


def _rollback(project: Project, journal: dict[str, str], touched: _Touched) -> None:
    root = project.root
    for p in touched.new:  # new, so ours; an ignored one would survive `git clean`
        p.unlink(missing_ok=True)
    for args in (("reset", "-q", "--hard", "HEAD"), ("clean", "-qfd")):
        subprocess.run(["git", *args], cwd=root, capture_output=True)
    for d in sorted(touched.new_dirs, key=lambda x: len(x.parts), reverse=True):
        try:
            d.rmdir()
        except OSError:
            pass  # gone already, or holds something that is not ours
    sync.journal_restore(project, journal)


def apply(project) -> str:
    """Execute the plan as one commit; on any failure leave the tree as it was."""
    project = _project(project)
    p = plan(project)
    if p.blocked:
        raise AdoptError("apply refused:\n" + "\n".join(f"  - {b}" for b in p.blocked))
    root = project.root
    mapping = load_mapping(project)
    st = load_adopt_state(project)
    journal = sync.journal_read(project)
    touched = _Touched(root)
    try:
        for old, new in p.moves:
            touched.dir((root / new).parent)
            (root / new).parent.mkdir(parents=True, exist_ok=True)
            gitutil.git(root, "--literal-pathspecs", "mv", "--", old, new)
        for old, _ in p.moves:  # git mv leaves the emptied folders behind
            for d in (root / old).parents:
                if d == root or not d.is_dir() or any(d.iterdir()):
                    break
                d.rmdir()
        for kind, rx in (("claim", r"claims/C-(\d+)\.md"), ("decision", r"decisions/D-(\d+)-")):
            planned = [int(m.group(1)) for k in p.writes if (m := re.match(rx, k))]
            if planned and int(next_id(project, kind)[2:]) > min(planned):
                raise AdoptError(f"the moves brought {kind} IDs the plan did not foresee")
        for rel, text in p.writes.items():
            touched(rel)
            _write_new(root, rel, text)
        for rel, text in skeleton.files(root, mapping).items():
            touched(rel)
            if rel in _APPENDED:
                (root / rel).write_text(text, encoding="utf-8", newline="\n")
            else:
                _write_new(root, rel, text)
        today = datetime.date.today()
        touched(archive.REASONS, ADOPT_STATE)
        archive.record(project, [archive.Reason(f"archive/{e.from_}", e.from_, e.reason,
                                                today.isoformat())
                                 for b in mapping.batches for e in b.entries
                                 if e.action in ("archive", "split")])
        st.stage = "applied"
        save_adopt_state(project, st)
        sync_plan = sync.build_plan(project)
        touched(*sync_plan.write)
        sync.apply(project, sync_plan, commit=False)
        touched("claims/INDEX.md", "library/REGISTRY.md", index.ARCHIVE_INDEX)
        index.write_claims_index(project)
        registry.write_registry(project)
        index.write_archive_index(project)
        gitutil.git(root, "add", "-A")
        # STATE.md last, so its snapshot sees everything else staged.
        log = f"log/{today:%Y-%m}.md"
        touched("STATE.md", log)
        state.save_state(project)
        ignored = _ignored(root, [x for x in touched.paths if os.path.lexists(root / x)],
                           no_index=False)
        if ignored:
            raise AdoptError(f"new files are ignored, so git would not track them: "
                             f"{_first(ignored)}")
        gitutil.git(root, "add", "--", "STATE.md", log)
        return _commit(root, f"adopt: apply mapping ({p.files} files)", p.locks)
    except Exception as e:
        _rollback(project, journal, touched)
        raise AdoptError(f"apply failed, nothing changed in the tree: "
                         f"{' '.join(str(e).split())} (the git pre-commit hook demon "
                         f"installed stays; it only checks demon projects)") from e
