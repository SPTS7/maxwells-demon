"""A paper as a review target, and the L2 gate before a paper leaves the repo."""
import pytest
from paperkit import commit_all, l2_review, make_paper

from maxwells_demon import gitutil
from maxwells_demon.approve import ApproveError, approve
from maxwells_demon.checks import RULES, run_checks
from maxwells_demon.checks.paper_review import (paper_last_change, paper_paths,
                                                paper_review, qualifying_review,
                                                review_problem)
from maxwells_demon.frontmatter import read_md, read_yaml, write_md, write_yaml
from maxwells_demon.model.review import Review
from maxwells_demon.new import NewError, new_claim, new_review, new_study
from maxwells_demon.papers import get_paper


class _Tty:
    def isatty(self):
        return True


def _set_status(project, slug, status):
    p = project.root / "papers" / slug / "paper.yaml"
    data = read_yaml(p)
    data["status"] = status
    write_yaml(p, data)
    commit_all(project, f"paper: {slug} {status}")


def _edit(project, rel, text):
    (project.root / rel).write_text(text, encoding="utf-8", newline="\n")


def _rule(project):
    return paper_review(project)


@pytest.fixture
def paper(project):
    return make_paper(project, "paper-a")


def test_new_review_for_paper_lands_in_paper_reviews(project, paper):
    head = gitutil.head(project.root)
    p = new_review(project, "paper-a", "L2")
    assert p == project.root / "papers/paper-a/reviews/RV-001-paper-a.md"
    meta, _ = read_md(p)
    rv = Review.model_validate(meta)
    assert (rv.target, rv.level, rv.result, rv.reviewed_commit) == (
        "paper-a", "L2", "blocked", head)


def test_review_ids_unique_across_studies_and_papers(project, paper):
    new_study(project, "s", "Q-01")
    assert new_review(project, "S-001", "L1").name.startswith("RV-001-")
    assert new_review(project, "paper-a", "L2").name == "RV-002-paper-a.md"
    assert new_review(project, "S-001", "L1").name.startswith("RV-003-")


def test_new_review_refuses_dirty_manuscript(project, paper):
    _edit(project, "papers/paper-a/manuscript/main.md", "# changed\n")
    _edit(project, "papers/paper-a/figures/new.png", "x")
    with pytest.raises(NewError) as e:
        new_review(project, "paper-a", "L2")
    msg = str(e.value)
    assert "papers/paper-a/manuscript/main.md" in msg
    assert "papers/paper-a/figures/new.png" in msg
    assert not list((project.root / "papers/paper-a/reviews").glob("RV-*"))


def test_new_review_dirty_names_first_five(project, paper):
    for i in range(7):
        _edit(project, f"papers/paper-a/manuscript/s{i}.md", "x\n")
    with pytest.raises(NewError) as e:
        new_review(project, "paper-a", "L2")
    assert str(e.value).count("papers/paper-a/manuscript/s") == 5


def test_new_review_refuses_dirty_listed_claim(project):
    cid = new_claim(project, "x").stem
    commit_all(project, "claim")
    make_paper(project, "paper-a", claims=[cid])
    _edit(project, f"claims/{cid}.md", "changed\n")
    with pytest.raises(NewError, match=f"claims/{cid}.md"):
        new_review(project, "paper-a", "L2")


def test_unknown_target_lists_three_kinds(project):
    with pytest.raises(NewError, match=r"unknown target nope: expected a claim \(C-nnnn\), "
                                       r"a study \(S-nnn\) or a paper slug"):
        new_review(project, "nope", "L2")


def test_paper_review_file_passes_schema_and_refs(project, paper):
    rid = l2_review(project, "paper-a")
    assert rid == "RV-001"
    rel = "papers/paper-a/reviews/RV-001-paper-a.md"
    bad = [f for f in run_checks(project) if f.path == rel]
    assert bad == []


def test_paper_review_target_unknown_is_refs_error(project, paper):
    l2_review(project, "paper-a")
    p = project.root / "papers/paper-a/reviews/RV-001-paper-a.md"
    meta, body = read_md(p)
    meta["target"] = "paper-zzz"
    write_md(p, meta, body)
    found = [f for f in run_checks(project, fast=True) if f.rule == "refs"]
    assert any("paper-zzz" in f.message for f in found)


def test_numbers_in_paper_review_not_scanned(project, paper):
    l2_review(project, "paper-a")
    p = project.root / "papers/paper-a/reviews/RV-001-paper-a.md"
    meta, body = read_md(p)
    write_md(p, meta, body + "\nThe paper quotes 0.5 [C-9999].\n")
    commit_all(project, "review body")
    assert not [f for f in run_checks(project, fast=True) if f.rule == "numbers"]


def test_paper_paths(project):
    cid = new_claim(project, "x").stem
    commit_all(project, "claim")
    rec = make_paper(project, "paper-a", claims=[cid, "C-0999"])
    d = project.root / "papers/paper-a"
    assert paper_paths(project, rec) == [d / "paper.yaml", d / "manuscript", d / "figures",
                                         project.claims_dir / f"{cid}.md"]


def test_draft_paper_needs_no_review(project, paper):
    assert _rule(project) == []
    _set_status(project, "paper-a", "dropped")
    assert _rule(project) == []


@pytest.mark.parametrize("status", ["submitted", "published"])
def test_submitted_paper_without_l2_is_error(project, paper, status):
    _set_status(project, "paper-a", status)
    found = _rule(project)
    assert len(found) == 1
    f = found[0]
    assert (f.level, f.rule, f.path) == ("error", "paper-review", "papers/paper-a/paper.yaml")
    assert f.message == ("paper-a has no passed L2 review after its last change; "
                         "run: demon new review paper-a --level L2")


def test_submitted_paper_with_l2_is_clean(project, paper):
    rid = l2_review(project, "paper-a")
    _set_status(project, "paper-a", "submitted")
    assert _rule(project) == []
    assert qualifying_review(project, "paper-a") == rid


def test_status_only_edit_keeps_review(project, paper):
    l2_review(project, "paper-a")
    _set_status(project, "paper-a", "submitted")
    _set_status(project, "paper-a", "published")
    assert review_problem(project, "paper-a") is None


def test_paper_yaml_content_edit_invalidates(project, paper):
    l2_review(project, "paper-a")
    p = project.root / "papers/paper-a/paper.yaml"
    data = read_yaml(p)
    data.update(status="submitted", venue="PRL")
    write_yaml(p, data)
    commit_all(project, "venue")
    assert "no passed L2 review" in review_problem(project, "paper-a")


def test_dirty_paper_problem(project, paper):
    l2_review(project, "paper-a")
    _edit(project, "papers/paper-a/manuscript/main.md", "# changed\n")
    assert review_problem(project, "paper-a") == (
        "paper-a has uncommitted changes; commit them first")
    assert paper_last_change(project, get_paper(project, "paper-a")) is None
    _edit(project, "papers/paper-a/manuscript/main.md", "# t\n")
    _edit(project, "papers/paper-a/figures/f.png", "x")  # untracked
    assert "uncommitted changes" in review_problem(project, "paper-a")


def test_l1_review_does_not_satisfy_l2(project, paper):
    p = new_review(project, "paper-a", "L1")
    meta, body = read_md(p)
    meta["result"] = "passed"
    write_md(p, meta, body)
    commit_all(project, "l1")
    assert qualifying_review(project, "paper-a") is None
    assert "no passed L2 review" in review_problem(project, "paper-a")


def test_blocked_review_does_not_qualify(project, paper):
    l2_review(project, "paper-a", result="blocked")
    assert review_problem(project, "paper-a") is not None


def test_uncommitted_review_does_not_qualify(project, paper):
    p = new_review(project, "paper-a", "L2")
    meta, body = read_md(p)
    meta["result"] = "passed"
    write_md(p, meta, body)
    assert "no passed L2 review" in review_problem(project, "paper-a")
    commit_all(project, "review")
    assert review_problem(project, "paper-a") is None


def test_manuscript_edit_after_review_invalidates_it(project, paper):
    l2_review(project, "paper-a")
    _edit(project, "papers/paper-a/manuscript/main.md", "# t\n\nmore\n")
    commit_all(project, "edit")
    assert "no passed L2 review" in review_problem(project, "paper-a")


def test_figure_edit_after_review_invalidates_it(project, paper):
    l2_review(project, "paper-a")
    _edit(project, "papers/paper-a/figures/f.png", "x")
    commit_all(project, "fig")
    assert review_problem(project, "paper-a") is not None


def test_listed_claim_edit_after_review_invalidates_it(project):
    cid = new_claim(project, "x").stem
    other = new_claim(project, "y").stem
    commit_all(project, "claims")
    make_paper(project, "paper-a", claims=[cid])
    l2_review(project, "paper-a")
    _edit(project, f"claims/{other}.md", "unlisted change\n")
    commit_all(project, "other claim")
    assert review_problem(project, "paper-a") is None
    meta, body = read_md(project.claims_dir / f"{cid}.md")
    write_md(project.claims_dir / f"{cid}.md", meta, body + "\nmore\n")
    commit_all(project, "claim edit")
    assert "no passed L2 review" in review_problem(project, "paper-a")


def test_review_folder_commit_does_not_invalidate(project, paper):
    rid = l2_review(project, "paper-a")
    assert review_problem(project, "paper-a") is None
    new_review(project, "paper-a", "L2")  # a second (blocked) review
    commit_all(project, "second review")
    assert review_problem(project, "paper-a") is None
    assert qualifying_review(project, "paper-a") == rid


def test_merged_side_branch_edit_invalidates_review(project, paper):
    root = project.root
    base = gitutil.head(root)
    l2_review(project, "paper-a")
    gitutil.git(root, "checkout", "-q", "-b", "side", base)
    _edit(project, "papers/paper-a/manuscript/extra.md", "side text\n")
    commit_all(project, "side edit")
    gitutil.git(root, "checkout", "-q", "-")
    gitutil.git(root, "merge", "-q", "--no-ff", "-m", "merge side", "side")
    assert review_problem(project, "paper-a") is not None


def test_review_of_unknown_commit_does_not_qualify(project, paper):
    l2_review(project, "paper-a")
    p = project.root / "papers/paper-a/reviews/RV-001-paper-a.md"
    meta, body = read_md(p)
    meta["reviewed_commit"] = "0" * 40
    write_md(p, meta, body)
    commit_all(project, "bogus")
    assert review_problem(project, "paper-a") is not None


def test_external_level_l1_config_accepts_l1(project, paper):
    project.config.review.external_level = "L1"
    _set_status(project, "paper-a", "submitted")
    assert _rule(project)[0].message == ("paper-a has no passed L1 review after its last "
                                         "change; run: demon new review paper-a --level L1")
    p = new_review(project, "paper-a", "L1")
    meta, body = read_md(p)
    meta["result"] = "passed"
    write_md(p, meta, body)
    commit_all(project, "l1")
    assert _rule(project) == []


def test_approve_paper_slug_refused(project, paper):
    l2_review(project, "paper-a")
    head = gitutil.head(project.root)
    with pytest.raises(ApproveError, match="papers are not approved; paper-a needs an L2 "
                                           "review, then demon export"):
        approve(project, "paper-a", stdin=_Tty(), input_fn=lambda _: "yes")
    assert gitutil.head(project.root) == head


def test_paper_review_not_in_fast_checks(project, paper):
    assert [fast for name, fast, _ in RULES if name == "paper-review"] == [False]
    _set_status(project, "paper-a", "submitted")
    assert not [f for f in run_checks(project, fast=True) if f.rule == "paper-review"]
    assert [f for f in run_checks(project) if f.rule == "paper-review"]


def _side_commit(project) -> str:
    """A commit on a side branch that is never merged: not an ancestor of HEAD."""
    root = project.root
    gitutil.git(root, "checkout", "-q", "-b", "side")
    gitutil.git(root, "commit", "-q", "--allow-empty", "-m", "side")
    sha = gitutil.head(root)
    gitutil.git(root, "checkout", "-q", "-")
    return sha


def test_review_of_side_branch_commit_does_not_qualify(project, paper):
    side = _side_commit(project)
    l2_review(project, "paper-a")
    p = project.root / "papers/paper-a/reviews/RV-001-paper-a.md"
    meta, body = read_md(p)
    meta["reviewed_commit"] = side
    write_md(p, meta, body)
    commit_all(project, "review of a side commit")
    assert qualifying_review(project, "paper-a") is None
    assert review_problem(project, "paper-a") is not None


@pytest.mark.parametrize("where", ["studies", "other-paper"])
def test_review_outside_paper_reviews_folder_does_not_count(project, paper, where):
    if where == "studies":
        rdir = new_study(project, "s", "Q-01") / "reviews"
    else:
        rdir = make_paper(project, "paper-b").dir / "reviews"
    p = new_review(project, "paper-a", "L2")
    meta, body = read_md(p)
    meta["result"] = "passed"
    write_md(rdir / p.name, meta, body)
    p.unlink()
    commit_all(project, "misplaced review")
    assert qualifying_review(project, "paper-a") is None


@pytest.mark.parametrize("target", ["", "Bad_Slug", "../paper-a"])
def test_approve_invalid_target_not_called_a_paper(project, paper, target):
    with pytest.raises(ApproveError) as e:
        approve(project, target, stdin=_Tty(), input_fn=lambda _: "yes")
    assert "papers are not approved" not in str(e.value)
