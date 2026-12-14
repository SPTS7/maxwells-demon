import re
import subprocess

import pytest

from maxwells_demon import gitutil
from maxwells_demon.adopt import MAPPING_FILE, AdoptError, apply as ap, approval
from maxwells_demon.adopt import load_adopt_state
from maxwells_demon.adopt import start as st
from maxwells_demon.frontmatter import read_md, read_yaml
from maxwells_demon.lock import content_hash
from messy_repo import _commit, _write, mapping_yaml


class Tty:
    def isatty(self):
        return True


def _g(root, *a):
    return gitutil.git(root, *a)


def _approve_all(proj):
    for b in ("B0", *(b for b in approval.status(proj) if b != "B0")):
        approval.approve(proj, b, stdin=Tty(), input_fn=lambda p: "yes")


def ready(messy, mapping=None, extra=None):
    """Start an import, write the mapping and approve every batch through a fake TTY."""
    if extra:
        for rel, text in extra.items():
            _write(messy.root, rel, text)
        _commit(messy.root, "2025-03-10", "extra files")
    proj = st.start(messy.root)
    text = mapping if mapping is not None else mapping_yaml(messy)
    (messy.root / MAPPING_FILE).write_text(text, encoding="utf-8", newline="\n")
    _approve_all(proj)
    return proj


def _files(root):
    out = subprocess.run(["git", "ls-files", "-z", "--others", "--cached"], cwd=root,
                         capture_output=True).stdout.decode("utf-8")
    return sorted(x for x in out.split("\0") if x)


@pytest.fixture
def applied(messy):
    proj = ready(messy)
    sha = ap.apply(proj)
    return messy, proj, sha


def test_plan_blocks_until_everything_is_approved_and_mapped(messy):
    proj = st.start(messy.root)
    blocked = ap.plan(proj).blocked
    assert any("unmapped" in b and "21 files" in b for b in blocked), blocked
    (messy.root / MAPPING_FILE).write_text(mapping_yaml(messy), encoding="utf-8",
                                           newline="\n")
    blocked = ap.plan(proj).blocked
    assert not any("unmapped" in b for b in blocked)
    for b in ("B0", "B1", "B2", "B3"):
        assert f"{b} is unapproved; the user runs: demon adopt approve {b}" in blocked
    _approve_all(proj)
    p = ap.plan(proj)
    assert p.blocked == []
    assert "claims/C-0001.md" in p.writes
    assert p.locks == ["S-001", "S-001/A-01"]
    text = p.summary()
    assert "C-0004  claim  (ledger 4.4)" in text and "LEDGER.md -> archive/LEDGER.md" in text


def test_apply_refuses_on_drift(messy):
    proj = ready(messy)
    (messy.root / "README.md").write_text("# changed\n", encoding="utf-8")
    _g(messy.root, "commit", "-qam", "edit readme")
    head = gitutil.head(messy.root)
    assert any("README.md" in b and "changed since the import started" in b
               for b in ap.plan(proj).blocked)
    with pytest.raises(AdoptError, match="README.md"):
        ap.apply(proj)
    assert gitutil.head(messy.root) == head


def test_untracked_file_blocks(messy):
    proj = ready(messy)
    (messy.root / ".demon" / "adopt" / "scratch.txt").write_text("x", encoding="utf-8")
    assert any("commit or remove" in b and "scratch.txt" in b for b in ap.plan(proj).blocked)


def test_ignored_destination_blocks(messy):
    proj = ready(messy, extra={".gitignore": "__pycache__/\n*.pyc\n.venv/\nlog/\n"})
    assert any("ignored" in b and "log/2025-01.md" in b for b in ap.plan(proj).blocked)


def test_existing_untracked_write_target_blocks(messy):
    proj = ready(messy, extra={".gitignore": "__pycache__/\n*.pyc\n.venv/\n2025-01.md\n"})
    (messy.root / "log").mkdir()
    (messy.root / "log" / "2025-01.md").write_text("mine\n", encoding="utf-8")
    assert any("log/2025-01.md" in b and "exists" in b for b in ap.plan(proj).blocked)


@pytest.mark.parametrize("name", [".gitignore", ".gitattributes"])
def test_non_utf8_file_demon_appends_to_blocks_in_plan(messy, name):
    (messy.root / name).write_bytes(b"# caf\xe9\n__pycache__/\n")
    _commit(messy.root, "2025-03-10", "latin-1 file")
    text = mapping_yaml(messy)
    if name == ".gitattributes":
        text += ("      - from: .gitattributes\n        action: keep\n"
                 "        reason: attributes\n")
    proj = ready(messy, mapping=text)
    head = _g(messy.root, "rev-parse", "HEAD")
    p = ap.plan(proj)
    assert any(name in b and "UTF-8" in b for b in p.blocked), p.blocked
    with pytest.raises(AdoptError):
        ap.apply(proj)
    assert _g(messy.root, "rev-parse", "HEAD") == head


def test_apply_makes_one_commit_with_trailers(applied):
    messy, proj, sha = applied
    root = messy.root
    assert sha == gitutil.head(root)
    msg = _g(root, "log", "-1", "--format=%B")
    assert msg.splitlines()[0].startswith("adopt: apply mapping (")
    assert "Demon-Adopt: applied" in msg
    assert "Demon-Lock: S-001\n" in msg + "\n" and "Demon-Lock: S-001/A-01" in msg
    assert gitutil.porcelain_paths(root) == []
    assert _g(root, "rev-parse", "main") == messy.base
    approvals = gitutil.commits_with_trailer(root, "Demon-Adopt", "approved B3")
    assert _g(root, "rev-parse", "HEAD^") == approvals[0]
    assert load_adopt_state(proj).stage == "applied"


def test_claims_created_with_aliases_and_status(applied):
    messy, _, _ = applied
    metas = []
    for n in range(1, 5):
        meta, body = read_md(messy.root / "claims" / f"C-000{n}.md")
        metas.append(meta)
        if n == 1:
            assert "alpha = 1.52" in body
    assert [m["aliases"] for m in metas] == [[f"ledger 4.{n}"] for n in range(1, 5)]
    assert [m["status"] for m in metas] == ["measured", "measured", "refuted", "open"]
    assert all(m["source"]["commit"] == messy.base for m in metas)
    assert metas[0]["source"]["imported"].startswith("LEDGER.md:")
    assert metas[0]["checks"] == {"import": "unverified"}
    assert not (messy.root / "claims" / "C-0005.md").exists()


def test_imported_prereg_records_original_commit(applied):
    messy, _, _ = applied
    sdir = messy.root / "studies" / "S-001-decay"
    meta = read_yaml(sdir / "study.yaml")
    assert meta["imported"]["commit"] == messy.c_prereg
    assert meta["imported"]["path"] == "LEDGER.md"
    assert meta["lock_hash"] == content_hash((sdir / "prereg.md").read_bytes())
    assert meta["status"] == "on-hold"
    prereg = (sdir / "prereg.md").read_text(encoding="utf-8")
    assert "alpha = 1.50 +/- 0.05" in prereg
    assert "4.1" not in prereg and "Amendment" not in prereg
    s2 = read_yaml(messy.root / "studies" / "S-002-scaling" / "study.yaml")
    assert s2["status"] == "dropped" and "imported" not in s2 and "lock_hash" not in s2


def test_imported_amendment(applied):
    messy, _, _ = applied
    sdir = messy.root / "studies" / "S-001-decay"
    f = sdir / "amendments" / "A-01-2025-03-02.md"
    assert f.is_file()
    meta = read_yaml(sdir / "study.yaml")
    assert meta["amendments"] == [{"id": "A-01", "hash": content_hash(f.read_bytes()),
                                   "results_seen": True}]
    assert meta["imported"]["amendments"]["A-01"] == {"commit": messy.c_amend,
                                                      "path": "LEDGER.md"}


def test_explicit_lock_commit_must_contain_the_text(messy):
    c1 = _g(messy.root, "rev-list", "--max-parents=0", "HEAD")
    text = mapping_yaml(messy).replace("          - kind: prereg\n            study: S-001\n",
                                       "          - kind: prereg\n            study: S-001\n"
                                       f"            lock_commit: {c1}\n")
    assert c1 in text
    proj = ready(messy, mapping=text)
    head = gitutil.head(messy.root)
    assert any("lock_commit" in b and "does not contain the text" in b
               for b in ap.plan(proj).blocked)
    with pytest.raises(AdoptError):
        ap.apply(proj)
    assert gitutil.head(messy.root) == head


def test_decisions_and_monthly_logs(applied):
    messy, _, _ = applied
    root = messy.root
    d1, _ = read_md(root / "decisions" / "D-001-use-open-boundaries.md")
    d2, body2 = read_md(root / "decisions" / "D-002-freeze-scope.md")
    assert str(d1["date"]) == "2025-01-10" and str(d2["date"]) == "2025-02-03"
    assert d1["status"] == "decided" and "no new step distributions" in body2
    logs = {m: (root / "log" / f"{m}.md").read_text(encoding="utf-8")
            for m in ("2025-01", "2025-02", "2025-03")}
    assert logs["2025-01"].startswith("# Log 2025-01\n\n")
    assert "project start" in logs["2025-01"] and "first results" not in logs["2025-01"]
    assert "first results" in logs["2025-02"] and "paper draft" not in logs["2025-02"]
    assert "paper draft" in logs["2025-03"] and "project start" not in logs["2025-03"]


def test_originals_of_split_files_are_in_archive(applied):
    messy, _, _ = applied
    root = messy.root
    for name in ("LEDGER.md", "RESEARCH_PLAN.md", "HISTORY.md"):
        assert (root / "archive" / name).read_bytes() == gitutil.show_bytes(
            root, messy.base, name)
        assert not (root / name).exists()
    index = (root / "archive" / "INDEX.md").read_text(encoding="utf-8")
    assert "one file held conventions" in index
    reasons = read_yaml(root / "archive" / "reasons.yaml")["reasons"]
    assert {"path": "archive/outdated/**", "origin": "outdated/**"}.items() <= next(
        r for r in reasons if r["origin"] == "outdated/**").items()


def test_moves_keep_history(applied):
    messy, _, _ = applied
    root = messy.root
    log = _g(root, "log", "--follow", "--format=%H", "--",
             "studies/S-001-decay/notes/run.py").split()
    assert messy.c_prereg in log
    diff = _g(root, "diff", "-M", "--name-status", messy.base, "HEAD").splitlines()
    assert ("R100\tdocs/research/work/2025-01-decay/run.py\t"
            "studies/S-001-decay/notes/run.py") in diff


def test_apply_moves_non_ascii_path(applied):
    messy, _, _ = applied
    assert (messy.root / "archive" / "docs" / "Notas de reunião" / "résumé final.md").is_file()
    assert not (messy.root / "docs" / "Notas de reunião").exists()


ODD_FILES = {  # old path -> (bytes, new path)
    "data/blob.bin": (bytes(range(256)) + b"\0\r\n\xff",
                      "studies/S-001-decay/notes/data/blob.bin"),
    "notes/odd[1].md": (b"# Odd name\n\nA bracket in the name.\n",
                        "studies/S-002-scaling/notes/odd[1].md"),
    "notes/crlf.txt": (b"line one\r\nline two\r\n", "archive/notes/crlf.txt"),
}
ODD_ENTRIES = """      - from: 'data/**'
        action: move
        to: studies/S-001-decay/notes/data/
        reason: raw data of the decay runs
      - from: 'notes/odd?1?.md'
        action: move
        to: studies/S-002-scaling/notes/
        reason: a bracket in the name, matched with ?
      - from: notes/crlf.txt
        action: archive
        reason: notes written on another system
"""


def test_binary_bracket_and_crlf_files_are_byte_identical_after_apply(messy):
    for rel, (data, _) in ODD_FILES.items():
        (messy.root / rel).parent.mkdir(parents=True, exist_ok=True)
        (messy.root / rel).write_bytes(data)
    _commit(messy.root, "2025-03-10", "odd files")
    blobs = {rel: _g(messy.root, "rev-parse", f"HEAD:{rel}") for rel in ODD_FILES}
    proj = ready(messy, mapping=mapping_yaml(messy) + ODD_ENTRIES)
    ap.apply(proj)
    for rel, (data, new) in ODD_FILES.items():
        assert not (messy.root / rel).exists(), rel
        assert (messy.root / new).read_bytes() == data, new
        assert _g(messy.root, "rev-parse", f"HEAD:{new}") == blobs[rel], new
    assert _g(messy.root, "status", "--porcelain") == ""


def test_paper_and_harness(applied):
    messy, _, _ = applied
    root = messy.root
    assert (root / "papers/paper-x/manuscript/main.tex").is_file()
    assert (root / "papers/paper-x/figures/fig1.py").is_file()
    assert (root / "papers/paper-x/paper.yaml").is_file()
    assert (root / "archive/CLAUDE.md").read_bytes() == gitutil.show_bytes(
        root, messy.base, "CLAUDE.md")
    assert (root / "CLAUDE.md").read_text(encoding="utf-8") == "@AGENTS.md\n"
    assert (root / "archive/.claude/agents/verifier.md").is_file()
    roles = sorted(p.name for p in (root / ".claude" / "agents").iterdir())
    assert roles == ["clerk.md", "librarian.md", "researcher.md", "reviewer.md",
                     "setup.md", "writer.md"]
    assert (root / "AGENTS.md").is_file() and (root / "STATE.md").is_file()
    assert (root / "claims" / "INDEX.md").is_file()


def test_kept_files_untouched(applied):
    messy, _, _ = applied
    root = messy.root
    for rel in ("src/toymodel/sim.py", "tests/test_sim.py", "README.md", "pyproject.toml"):
        assert (_g(root, "rev-parse", f"HEAD:{rel}")
                == _g(root, "rev-parse", f"{messy.base}:{rel}"))


def _mv_fails_on_fifth(monkeypatch):
    real = gitutil.git
    calls = {"n": 0}

    def fake(root, *args):
        if "mv" in args:
            calls["n"] += 1
            if calls["n"] == 5:
                raise gitutil.GitError("git mv failed: simulated")
        return real(root, *args)

    monkeypatch.setattr(gitutil, "git", fake)


@pytest.mark.parametrize("case", ["rule-matches-nothing", "lines-past-end", "mv-fails"])
def test_failure_leaves_branch_untouched(messy, monkeypatch, case):
    text = mapping_yaml(messy)
    if case == "rule-matches-nothing":
        text = text.replace("'^## (?P<date>\\d{4}-\\d{2}-\\d{2})'",
                            "'^## NEVER (?P<date>\\d{4}-\\d{2}-\\d{2})'")
    elif case == "lines-past-end":
        text = re.sub(r"(results_seen: true\n            lines: )\[\d+, \d+\]",
                      r"\1[9000, 9010]", text)
    assert text != mapping_yaml(messy) or case == "mv-fails"
    proj = ready(messy, mapping=text)
    head = gitutil.head(messy.root)
    before = _files(messy.root)
    if case == "mv-fails":
        _mv_fails_on_fifth(monkeypatch)
    with pytest.raises(AdoptError) as e:
        ap.apply(proj)
    if case == "mv-fails":
        assert "apply failed, nothing changed" in str(e.value)
    assert gitutil.head(messy.root) == head
    assert gitutil.porcelain_paths(messy.root) == []
    assert _files(messy.root) == before
    assert not (messy.root / "claims" / "C-0001.md").exists()
    assert not (messy.root / "archive").exists()


def _with_batch(messy, entries: str) -> str:
    return mapping_yaml(messy) + f"  - id: B4\n    title: swap\n    entries:\n{entries}"


def test_swap_moves_are_ordered(messy):
    entries = ("      - {from: a.md, action: move, to: b.md, reason: rename}\n"
               "      - {from: b.md, action: move, to: c.md, reason: rename}\n")
    proj = ready(messy, mapping=_with_batch(messy, entries),
                 extra={"a.md": "alpha\n", "b.md": "beta\n"})
    p = ap.plan(proj)
    assert p.blocked == []
    order = [m for m in p.moves if m[0] in ("a.md", "b.md")]
    assert order == [("b.md", "c.md"), ("a.md", "b.md")]
    ap.apply(proj)
    assert (messy.root / "b.md").read_text(encoding="utf-8") == "alpha\n"
    assert (messy.root / "c.md").read_text(encoding="utf-8") == "beta\n"
    assert not (messy.root / "a.md").exists()


def test_move_cycle_is_blocker(messy):
    entries = ("      - {from: a.md, action: move, to: b.md, reason: rename}\n"
               "      - {from: b.md, action: move, to: a.md, reason: rename}\n")
    proj = ready(messy, mapping=_with_batch(messy, entries),
                 extra={"a.md": "alpha\n", "b.md": "beta\n"})
    blocked = ap.plan(proj).blocked
    assert any("cycle" in b and "a.md" in b and "b.md" in b for b in blocked), blocked
    head = gitutil.head(messy.root)
    with pytest.raises(AdoptError, match="cycle"):
        ap.apply(proj)
    assert gitutil.head(messy.root) == head


def test_study_destination_case_must_match(messy):
    text = mapping_yaml(messy).replace("to: studies/S-002-scaling/notes/\n",
                                       "to: Studies/S-002-scaling/notes/\n")
    proj = ready(messy, mapping=text)
    assert any("Studies/S-002-scaling/notes/" in b and "studies/S-002-scaling" in b
               for b in ap.plan(proj).blocked)


def test_note_into_amendments_refused(messy):
    text = mapping_yaml(messy).replace(
        "          - kind: amendment\n            study: S-001\n            results_seen: true\n",
        "          - kind: note\n"
        "            to: studies/S-001-decay/amendments/A-01-2025-03-02.md\n")
    assert "kind: note" in text
    proj = st.start(messy.root)
    (messy.root / MAPPING_FILE).write_text(text, encoding="utf-8", newline="\n")
    assert any("note" in b and "amendments/" in b and "amendment part" in b
               for b in ap.plan(proj).blocked)


def test_second_apply_refused(applied):
    messy, proj, sha = applied
    with pytest.raises(AdoptError, match="already applied"):
        ap.apply(proj)
    assert gitutil.head(messy.root) == sha


def test_ignored_sync_folder_with_user_file_blocks(messy):
    proj = ready(messy, extra={".gitignore": "__pycache__/\n*.pyc\n.venv/\n.claude/skills/\n"})
    mine = messy.root / ".claude" / "skills" / "mine" / "SKILL.md"
    mine.parent.mkdir(parents=True)
    mine.write_bytes(b"my own skill\n")
    head = gitutil.head(messy.root)
    blocked = ap.plan(proj).blocked
    assert any("ignored" in b and ".claude/skills/" in b for b in blocked), blocked
    with pytest.raises(AdoptError, match="refused"):
        ap.apply(proj)
    assert gitutil.head(messy.root) == head
    assert mine.read_bytes() == b"my own skill\n"
    assert sorted(p.name for p in mine.parent.parent.iterdir()) == ["mine"]


def test_ignored_runs_folder_blocks(messy):
    proj = ready(messy, extra={".gitignore": "__pycache__/\n*.pyc\n.venv/\nstudies/*/runs/\n"})
    blocked = ap.plan(proj).blocked
    assert any("ignored" in b and "studies/S-001-decay/runs/.gitkeep" in b for b in blocked), \
        blocked


def _disk(root):
    """Every file under root except .git, with its bytes: tracked, untracked and ignored."""
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*"))
            if p.is_file() and ".git" not in p.relative_to(root).parts[:1]}


def test_late_failure_restores_every_byte(messy, monkeypatch):
    from maxwells_demon import index
    proj = ready(messy)
    (messy.root / ".venv").mkdir()
    (messy.root / ".venv" / "keep.txt").write_bytes(b"ignored, mine\n")
    head = gitutil.head(messy.root)
    before = _disk(messy.root)
    dirs_before = sorted(p.relative_to(messy.root).as_posix() for p in messy.root.rglob("*")
                         if p.is_dir() and ".git" not in p.relative_to(messy.root).parts[:1])

    def boom(project):
        raise OSError("disk full (simulated)")

    monkeypatch.setattr(index, "write_archive_index", boom)
    with pytest.raises(AdoptError, match="apply failed, nothing changed in the tree: .*disk full"):
        ap.apply(proj)
    assert gitutil.head(messy.root) == head
    assert gitutil.porcelain_paths(messy.root) == []
    assert _disk(messy.root) == before
    assert sorted(p.relative_to(messy.root).as_posix() for p in messy.root.rglob("*")
                  if p.is_dir() and ".git" not in p.relative_to(messy.root).parts[:1]) \
        == dirs_before


def test_plan_reports_git_errors_as_blockers(messy, monkeypatch):
    from maxwells_demon.adopt import provenance
    proj = ready(messy)

    def broken(*a, **k):
        raise gitutil.GitError("git blame failed: simulated")

    monkeypatch.setattr(provenance, "original_commit", broken)
    assert any("simulated" in b for b in ap.plan(proj).blocked)
