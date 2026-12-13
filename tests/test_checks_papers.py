"""paper-refs, paper-consistency, paper-claims."""
import pytest
from paperkit import approved_claim, closed_study, commit_all, make_paper

from maxwells_demon.checks import run_checks
from maxwells_demon.frontmatter import read_md, write_md
from maxwells_demon.new import new_claim, new_study

pytestmark = pytest.mark.slow

PAPERS = ("paper-refs", "paper-consistency", "paper-claims")


def _f(project, rule=None, fast=False):
    return [f for f in run_checks(project, fast=fast) if rule is None or f.rule == rule]


def _msgs(project, rule, level=None):
    return [f.message for f in _f(project, rule) if level in (None, f.level)]


def _own(project):
    return [f for f in _f(project) if f.rule in PAPERS]


@pytest.fixture
def ready(project):
    sid, run = closed_study(project)
    cid = approved_claim(project, sid, run)
    return project, sid, run, cid


def _set(project, cid, **kw):
    p = project.claims_dir / f"{cid}.md"
    meta, body = read_md(p)
    meta.update(kw)
    write_md(p, meta, body)
    commit_all(project, f"edit {cid}")


def _paper(project, sid, cid):
    make_paper(project, studies=[sid], claims=[cid],
               files={"manuscript/main.md": f"x is 1.234 [{cid}]\n"})


def test_clean_paper_has_no_findings(ready):
    project, sid, _, cid = ready
    _paper(project, sid, cid)
    assert _own(project) == []


def test_unknown_study_and_claim_listed(ready):
    project, sid, _, cid = ready
    make_paper(project, studies=[sid, "S-099", sid], claims=[cid, "C-0999"])
    m = _msgs(project, "paper-refs")
    assert any("S-099" in x and "does not exist" in x for x in m)
    assert any("C-0999" in x and "does not exist" in x for x in m)
    assert any(sid in x and "twice" in x for x in m)


def test_unknown_listed_id_reported_once(ready):
    project, sid, _, cid = ready
    make_paper(project, studies=[sid], claims=[cid, "C-0999", "C-0999"])
    m = _msgs(project, "paper-refs")
    assert sum("C-0999" in x and "does not exist" in x for x in m) == 1
    assert sum("C-0999" in x and "twice" in x for x in m) == 1


def test_archived_listed_ids_are_errors(ready):
    project, sid, _, cid = ready
    (project.root / "archive").mkdir(exist_ok=True)
    (project.root / "archive" / "C-0777.md").write_text("old\n", encoding="utf-8")
    sdir = project.root / "archive" / "studies" / "S-077-old"
    sdir.mkdir(parents=True)
    (sdir / "study.yaml").write_text("id: S-077\n", encoding="utf-8")
    commit_all(project, "archive")
    make_paper(project, studies=[sid, "S-077"], claims=[cid, "C-0777"])
    m = _msgs(project, "paper-claims")
    assert "C-0777 is archived" in m and "S-077 is archived" in m
    assert not any("does not exist" in x for x in _msgs(project, "paper-refs"))


def test_tag_of_unlisted_claim_is_error_with_line(ready):
    project, sid, _, cid = ready
    make_paper(project, studies=[sid], claims=[],
               files={"manuscript/main.md": f"a\nb 1.234 [{cid}]\n"})
    fs = [f for f in _f(project, "paper-consistency") if f.level == "error"]
    assert [(f.path, f.message) for f in fs] == [
        ("papers/paper-a/manuscript/main.md", f"line 2: [{cid}] is not listed in paper.yaml")]


def test_listed_study_not_closed(ready):
    project, sid, _, cid = ready
    s2 = new_study(project, "other", "Q-01").name[:5]
    commit_all(project, "x")
    make_paper(project, studies=[sid, s2], claims=[cid],
               files={"manuscript/main.md": f"[{cid}]\n"})
    assert any(x.startswith(f"{s2} is ") and "only on closed" in x
               for x in _msgs(project, "paper-consistency", "error"))


def test_claim_from_unlisted_study(ready):
    project, sid, _, cid = ready
    make_paper(project, studies=[], claims=[cid], files={"manuscript/main.md": f"[{cid}]\n"})
    assert any(cid in x and sid in x and "not in studies" in x
               for x in _msgs(project, "paper-consistency", "error"))


def test_listed_but_unquoted_claim_warns(ready):
    project, sid, _, cid = ready
    make_paper(project, studies=[sid], claims=[cid])
    assert any(cid in x and "never quoted" in x
               for x in _msgs(project, "paper-consistency", "warning"))


def test_open_claim_in_paper_is_error(project):
    cid = new_claim(project, "q").stem
    commit_all(project, "c")
    make_paper(project, claims=[cid], files={"manuscript/main.md": f"[{cid}]\n"})
    assert f"{cid} is open; a paper quotes only approved claims" in _msgs(project, "paper-claims")


def test_pending_claim_in_paper_is_error(ready):
    project, sid, _, cid = ready
    _set(project, cid, statement="x equals 1.234 (edited)")  # invalidates approval
    _paper(project, sid, cid)
    assert f"{cid} is pending approval (the user runs: demon approve {cid})" \
        in _msgs(project, "paper-claims")


def test_pending_tag_unlisted_still_flagged(ready):
    project, sid, _, cid = ready
    _set(project, cid, statement="edited")
    make_paper(project, studies=[sid], claims=[], files={"manuscript/main.md": f"[{cid}]\n"})
    assert any("pending approval" in x for x in _msgs(project, "paper-claims"))


def test_refuted_and_superseded_listed_claims(ready):
    project, sid, _, cid = ready
    c2 = new_claim(project, "other").stem
    _set(project, c2, status="refuted")
    c3 = new_claim(project, "third").stem
    _set(project, c3, status="open", superseded_by=cid)
    make_paper(project, studies=[sid], claims=[c2, c3])
    m = _msgs(project, "paper-claims")
    assert f"{c2} is refuted" in m
    assert f"{c3} is superseded by {cid}" in m


def test_literature_claim_needs_verified_citation(project):
    cid = new_claim(project, "lit").stem
    _set(project, cid, status="literature")
    make_paper(project, claims=[cid])
    assert any("literature claim whose citation is not verified" in x
               for x in _msgs(project, "paper-claims"))
    _set(project, cid, checks={"citation": "verified"})
    assert not any("literature claim" in x for x in _msgs(project, "paper-claims"))


def test_closed_unapproved_study_is_error(project):
    sid, _ = closed_study(project)
    p = next(project.studies_dir.glob(f"{sid}-*")) / "study.yaml"
    p.write_text(p.read_text(encoding="utf-8") + "\n# touched\n", encoding="utf-8", newline="")
    commit_all(project, "touch study")
    make_paper(project, studies=[sid])
    assert f"{sid} is closed but not approved" in _msgs(project, "paper-claims")


def test_unknown_cite_key_is_a_citations_error(ready):
    project, sid, _, cid = ready
    make_paper(project, studies=[sid], claims=[cid],
               files={"manuscript/main.md": f"1.234 [{cid}] [@nokey2020]\n"})
    assert any("nokey2020" in f.message for f in _f(project, "citations"))


def test_dropped_paper_is_skipped(ready):
    project, *_ = ready
    make_paper(project, studies=["S-099"], claims=["C-0999"], status="dropped",
               files={"manuscript/main.md": "[C-0123]\n"})
    assert _own(project) == []


def test_unreadable_paper_is_skipped(project):
    make_paper(project, files={})
    (project.root / "papers" / "paper-a" / "paper.yaml").write_text("{{", encoding="utf-8")
    commit_all(project, "bad")
    assert _own(project) == []


def test_paper_claims_not_in_fast_checks(project):
    cid = new_claim(project, "q").stem
    commit_all(project, "c")
    make_paper(project, claims=[cid], files={"manuscript/main.md": f"[{cid}]\n"})
    assert not _f(project, "paper-claims", fast=True)
    assert _f(project, "paper-claims")
    assert _f(project, "paper-refs", fast=True) == []
