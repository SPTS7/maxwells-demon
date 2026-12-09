"""Original-commit provenance of imported text, rule import-provenance, imported claims."""
import datetime
import os
import subprocess

import pytest

from maxwells_demon import gitutil
from maxwells_demon.adopt import AdoptError
from maxwells_demon.adopt.provenance import (ProvenanceError, commit_date, original_commit,
                                             verify)
from maxwells_demon.checks import run_checks
from maxwells_demon.frontmatter import read_md, read_yaml, write_md, write_yaml
from maxwells_demon.index import write_claims_index
from maxwells_demon.lock import content_hash
from maxwells_demon.model.study import StudyMeta
from maxwells_demon.new import new_claim, new_study
from messy_repo import AMENDMENT, PREREG


def _git(root, *args, day=None):
    env = dict(os.environ)
    if day:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = f"{day}T12:00:00+00:00"
    proc = subprocess.run(["git", "-c", "commit.gpgsign=false", *args], cwd=root,
                          capture_output=True, text=True, encoding="utf-8", env=env)
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.strip()


def _commit(root, msg, day=None):
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "--no-verify", "--allow-empty", "-m", msg, day=day)
    return _git(root, "rev-parse", "HEAD")


def _write(root, rel, text):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")


def _span(text, start, stop):
    lines = text.split("\n")
    a = next(i for i, x in enumerate(lines) if x.startswith(start))
    b = next(i for i, x in enumerate(lines) if i > a and x.startswith(stop))
    while b > a + 1 and not lines[b - 1].strip():
        b -= 1
    return a + 1, b


def _ledger(m, at=None):
    return _git(m.root, "show", f"{at or m.base}:LEDGER.md")


# --- original_commit ---------------------------------------------------------

def test_provenance_error_is_an_adopt_error():
    assert issubclass(ProvenanceError, AdoptError)


def test_original_commit_of_prereg_section(messy):
    lines = _span(_ledger(messy), "### 2a. PR-1", "### 2a-A1.")
    assert original_commit(messy.root, messy.base, "LEDGER.md", lines) == messy.c_prereg


def test_original_commit_of_amendment(messy):
    lines = _span(_ledger(messy), "### 2a-A1.", "## 4. Claims")
    assert original_commit(messy.root, messy.base, "LEDGER.md", lines) == messy.c_amend


def test_original_commit_whole_file(messy):
    c1 = _git(messy.root, "rev-list", "--max-parents=0", "HEAD")
    got = original_commit(messy.root, messy.base, "docs/theory/derivation.md", None)
    assert got == c1


def test_edited_section_gets_the_later_commit(messy):
    text = (messy.root / "LEDGER.md").read_text(encoding="utf-8")
    _write(messy.root, "LEDGER.md", text.replace("first-return probability",
                                                 "first-return  probability"))
    fix = _commit(messy.root, "typo", day="2025-03-10")
    lines = _span(_ledger(messy, fix), "### 2a. PR-1", "### 2a-A1.")
    assert original_commit(messy.root, fix, "LEDGER.md", lines) == fix


def test_unrelated_branches_raise(messy):
    root = messy.root
    _write(root, "notes.md", "top\n\nbottom\n")
    _commit(root, "notes", day="2025-03-10")
    _git(root, "switch", "-q", "-c", "left")
    _write(root, "notes.md", "top\nleft line\n\nbottom\n")
    _commit(root, "left", day="2025-03-11")
    _git(root, "switch", "-q", "main")
    _git(root, "switch", "-q", "-c", "right")
    _write(root, "notes.md", "top\n\nright line\nbottom\n")
    _commit(root, "right", day="2025-03-12")
    _git(root, "merge", "-q", "--no-edit", "left", day="2025-03-13")
    assert (root / "notes.md").read_text(encoding="utf-8") == \
        "top\nleft line\n\nright line\nbottom\n"
    with pytest.raises(ProvenanceError, match=r"notes\.md:2-4: .*unrelated branches"):
        original_commit(root, "HEAD", "notes.md", (2, 4))
    # one side alone is fine
    assert original_commit(root, "HEAD", "notes.md", (2, 2)) == \
        _git(root, "rev-parse", "left")


def test_shallow_history_raises(messy, tmp_path):
    shallow = tmp_path / "shallow"
    _git(tmp_path, "clone", "-q", "--depth", "1", messy.root.as_uri(), str(shallow))
    with pytest.raises(ProvenanceError, match="history is cut"):
        original_commit(shallow, "HEAD", "docs/theory/derivation.md", None)


def test_range_past_end_raises(messy):
    with pytest.raises(ProvenanceError):
        original_commit(messy.root, messy.base, "README.md", (1, 999))


# --- verify ------------------------------------------------------------------

def test_verify_ok_and_three_failures(messy):
    root = messy.root
    assert verify(root, messy.c_prereg, "LEDGER.md", PREREG) is None
    assert verify(root, messy.base, "LEDGER.md", AMENDMENT) is None
    # unknown hash
    msg = verify(root, "0" * 40, "LEDGER.md", PREREG)
    assert msg and "not a commit" in msg
    # a commit on an unmerged branch
    _git(root, "switch", "-q", "-c", "side")
    _write(root, "LEDGER.md", PREREG)
    side = _commit(root, "side", day="2025-03-10")
    _git(root, "switch", "-q", "main")
    msg = verify(root, side, "LEDGER.md", PREREG)
    assert msg and "history of HEAD" in msg
    # c1, where the text is absent
    c1 = _git(root, "rev-list", "--max-parents=0", "HEAD")
    msg = verify(root, c1, "LEDGER.md", PREREG)
    assert msg and "does not contain" in msg
    # a path missing at that commit
    msg = verify(root, c1, "paper_x/main.tex", "Return exponent.")
    assert msg and "paper_x/main.tex" in msg


def test_verify_requires_whole_lines(messy):
    assert verify(messy.root, messy.base, "LEDGER.md", "alpha = 1.5") is not None


def test_verify_ignores_crlf(messy):
    root = messy.root
    assert verify(root, messy.c_prereg, "LEDGER.md", PREREG.replace("\n", "\r\n")) is None
    _write(root, "crlf.md", "# x\r\n\r\n" + PREREG.replace("\n", "\r\n"))
    c = _commit(root, "crlf", day="2025-03-10")
    assert verify(root, c, "crlf.md", "\n\n" + PREREG + "\n") is None


def test_verify_ignores_bom(messy):
    root = messy.root
    _write(root, "bom.md", "\ufeff" + PREREG)
    c = _commit(root, "bom", day="2025-03-10")
    assert verify(root, c, "bom.md", PREREG) is None


def test_commit_date(messy):
    assert commit_date(messy.root, messy.c_prereg) == datetime.date(2025, 1, 14)


# --- rule import-provenance ---------------------------------------------------

OLD_C1 = "# Old ledger\n\nConventions only.\n"


def _imported_study(project, commit_key="prereg", amend=False):
    """An old ledger in history, then a study importing its preregistration."""
    root = project.root
    _write(root, "old/LEDGER.md", OLD_C1)
    c1 = _commit(root, "old ledger")
    _write(root, "old/LEDGER.md", OLD_C1 + "\n" + PREREG)
    c_prereg = _commit(root, "old prereg")
    _write(root, "old/LEDGER.md", OLD_C1 + "\n" + PREREG + AMENDMENT)
    c_amend = _commit(root, "old amendment")
    sdir = new_study(project, "decay", "Q-01")
    _write(root, sdir.relative_to(root).as_posix() + "/prereg.md", PREREG)
    data = read_yaml(sdir / "study.yaml")
    data["lock_hash"] = content_hash(PREREG.encode())
    imported = {"path": "old/LEDGER.md",
                "commit": {"prereg": c_prereg, "c1": c1}[commit_key]}
    if amend:
        afile = sdir / "amendments" / "A-01-2025-03-02.md"
        _write(root, afile.relative_to(root).as_posix(), AMENDMENT)
        data["amendments"] = [{"id": "A-01", "hash": content_hash(AMENDMENT.encode()),
                               "results_seen": True}]
        imported["amendments"] = {"A-01": {"commit": c_amend, "path": "old/LEDGER.md"}}
    data["imported"] = imported
    write_yaml(sdir / "study.yaml", data)
    StudyMeta(**read_yaml(sdir / "study.yaml"))  # the rule must see a valid study
    _commit(root, "import study")
    return sdir, {"c1": c1, "prereg": c_prereg, "amend": c_amend}


def _rule(project, name="import-provenance"):
    return [f for f in run_checks(project) if f.rule == name]


def test_rule_clean_for_correct_import(project):
    _imported_study(project, amend=True)
    assert _rule(project) == []


def test_rule_flags_prereg_text_not_in_original_commit(project):
    _imported_study(project, commit_key="c1")
    found = _rule(project)
    assert len(found) == 1 and found[0].level == "error"
    assert "does not contain" in found[0].message


def test_rule_flags_missing_lock_hash(project):
    sdir, _ = _imported_study(project)
    data = read_yaml(sdir / "study.yaml")
    data["lock_hash"] = None
    write_yaml(sdir / "study.yaml", data)
    _commit(project.root, "unlock")
    assert any("lock_hash" in f.message for f in _rule(project))


def test_rule_flags_amendment_problems(project):
    sdir, c = _imported_study(project, amend=True)
    data = read_yaml(sdir / "study.yaml")
    data["imported"]["amendments"] = {
        "A-01": {"commit": c["prereg"], "path": "old/LEDGER.md"},
        "A-02": {"commit": c["amend"], "path": "old/LEDGER.md"}}
    write_yaml(sdir / "study.yaml", data)
    _commit(project.root, "bad amendments")
    msgs = [f.message for f in _rule(project)]
    assert any("A-01" in m and "does not contain" in m for m in msgs)
    assert any("A-02" in m and "not" in m for m in msgs)
    assert len(msgs) == 2


def test_rule_amendment_from_its_own_old_file(project):
    """An amendment moved from a separate old file is verified against that file."""
    sdir, _ = _imported_study(project, amend=True)
    _write(project.root, "old/amend-1.md", "# Amendment\n\n" + AMENDMENT)
    c_sep = _commit(project.root, "separate amendment file")
    data = read_yaml(sdir / "study.yaml")
    data["imported"]["amendments"] = {"A-01": {"commit": c_sep, "path": "old/amend-1.md"}}
    write_yaml(sdir / "study.yaml", data)
    _commit(project.root, "point at the separate file")
    assert _rule(project) == []


def test_rule_amendment_wrong_own_path_is_flagged(project):
    sdir, c = _imported_study(project, amend=True)
    data = read_yaml(sdir / "study.yaml")
    data["imported"]["amendments"] = {"A-01": {"commit": c["amend"],
                                               "path": "old/missing.md"}}
    write_yaml(sdir / "study.yaml", data)
    _commit(project.root, "wrong path")
    msgs = [f.message for f in _rule(project)]
    assert len(msgs) == 1 and "A-01" in msgs[0] and "old/missing.md" in msgs[0]


def test_imported_schema():
    from pydantic import ValidationError

    def meta(imported):
        return StudyMeta(id="S-001", slug="x", question="Q-01", status="on-hold",
                         imported=imported)

    s = meta({"path": "LEDGER.md", "commit": "abc",
              "amendments": {"A-01": {"commit": "def", "path": "notes/a 1.md"}}})
    assert s.imported.amendments["A-01"].path == "notes/a 1.md"
    assert s.imported.amendments["A-01"].commit == "def"
    bad = ["a\\b.md", "/abs.md", "C:x.md", "c:/x.md", ""]
    for p in bad:
        with pytest.raises(ValidationError):
            meta({"path": p, "commit": "abc"})
        with pytest.raises(ValidationError):
            meta({"path": "L.md", "commit": "abc",
                  "amendments": {"A-01": {"commit": "def", "path": p}}})
    with pytest.raises(ValidationError):  # the old shape: a bare commit
        meta({"path": "L.md", "commit": "abc", "amendments": {"A-01": "def"}})
    with pytest.raises(ValidationError):  # unknown key
        meta({"path": "L.md", "commit": "abc",
              "amendments": {"A-01": {"commit": "def", "path": "a.md", "x": 1}}})


def test_rule_is_slow(project):
    _imported_study(project, commit_key="c1")
    assert not [f for f in run_checks(project, fast=True) if f.rule == "import-provenance"]


# --- imported claims -----------------------------------------------------------

def _claim(project, status="measured", source=None):
    path = new_claim(project, "alpha is 1.52")
    meta, body = read_md(path)
    meta["status"] = status
    meta["values"] = {"alpha": 1.52}
    meta["source"] = source or {}
    write_md(path, meta, body)
    write_claims_index(project)
    _commit(project.root, "claim")
    return path


def test_imported_measured_claim_passes_backing_but_is_pending(project):
    _, c = _imported_study(project)
    path = _claim(project, source={"imported": "ledger 4.1", "commit": c["prereg"]})
    findings = run_checks(project)
    rel = path.relative_to(project.root).as_posix()
    assert not [f for f in findings if f.rule == "backing"]
    assert [f for f in findings if f.rule == "promotion" and f.path == rel
            and f.level == "warning"]
    assert not [f for f in findings if f.rule == "import-provenance"]


def test_imported_exact_claim_passes_backing(project):
    _, c = _imported_study(project)
    _claim(project, status="exact", source={"imported": "ledger 4.2", "commit": c["c1"]})
    assert not _rule(project, "backing")


def test_measured_claim_without_any_source_still_fails_backing(project):
    _claim(project)
    assert len(_rule(project, "backing")) == 1


@pytest.mark.parametrize("source", [{"imported": "ledger 4.1"},
                                    {"imported": "", "commit": "HEAD"},
                                    {"imported": "  ", "commit": "HEAD"},
                                    {"imported": ["x"], "commit": "HEAD"},
                                    {"commit": "HEAD"}])
def test_backing_exemption_is_narrow(project, source):
    _claim(project, source=source)
    assert len(_rule(project, "backing")) == 1


def test_imported_claim_with_unknown_commit_is_flagged(project):
    _imported_study(project)
    _claim(project, source={"imported": "ledger 4.1", "commit": "f" * 40})
    msgs = [f.message for f in _rule(project)]
    assert len(msgs) == 1 and "not a commit" in msgs[0]


def test_imported_claim_without_commit_is_flagged(project):
    _claim(project, status="open", source={"imported": "ledger 4.4"})
    msgs = [f.message for f in _rule(project)]
    assert len(msgs) == 1 and "source.commit" in msgs[0]
