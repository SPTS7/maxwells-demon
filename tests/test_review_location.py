"""A study or claim review counts only from `studies/*/reviews/`."""
from paperkit import closed_study, commit_all, make_paper

from maxwells_demon.checks.claims import review_qualifies
from maxwells_demon.frontmatter import read_md, write_md
from maxwells_demon.new import new_claim, new_review


def test_claim_review_in_paper_folder_does_not_count(project):
    sid, rid = closed_study(project)
    cpath = new_claim(project, "x equals 1.234")
    cid = cpath.stem
    meta, body = read_md(cpath)
    meta.update(status="measured", values={"x": 1.234}, source={"study": sid, "run": rid})
    write_md(cpath, meta, body)
    commit_all(project, f"claim: {cid}")
    rec = make_paper(project, studies=[sid], claims=[cid])
    rv = new_review(project, cid, "L1")
    meta, body = read_md(rv)
    meta["result"] = "passed"
    write_md(rv, meta, body)
    moved = rec.dir / "reviews" / rv.name
    rv.rename(moved)
    commit_all(project, "review in the wrong place")
    assert not review_qualifies(project, cid)
    moved.rename(rv)
    commit_all(project, "review where it belongs")
    assert review_qualifies(project, cid)
