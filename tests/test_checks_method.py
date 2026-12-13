import json
import sys

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from maxwells_demon import gitutil
from maxwells_demon.approve import approve
from maxwells_demon.checks import RULES, register, run_checks
from maxwells_demon.checks.claims import claim_approved, study_approved
from maxwells_demon.checks.numbers import NUMBER_TAG, quoted_matches
from maxwells_demon.checks.records import scan_ids
from maxwells_demon.frontmatter import read_md, read_yaml, write_md, write_yaml
from maxwells_demon.index import write_claims_index
from maxwells_demon.lock import lock_study
from maxwells_demon.new import PREREG_HEADINGS, new_claim, new_review, new_study
from maxwells_demon.runs import run_study


class Tty:
    def isatty(self):
        return True


def _rules(findings, rule):
    return [f for f in findings if f.rule == rule]


def _errors(findings):
    return [f for f in findings if f.level == "error"]


def _commit_all(project, msg="wip"):
    gitutil.git(project.root, "add", "-A")
    gitutil.git(project.root, "commit", "-q", "--allow-empty", "-m", msg)


def _study(project, mode="confirmatory"):
    sdir = new_study(project, "demo", "Q-01")
    body = "\n".join(f"## {h}\n\nx = 1 within 0.1 ({h})\n" for h in PREREG_HEADINGS)
    (sdir / "prereg.md").write_text(body, encoding="utf-8", newline="\n")
    if mode != "confirmatory":
        data = read_yaml(sdir / "study.yaml")
        data["mode"] = mode
        write_yaml(sdir / "study.yaml", data)
    _commit_all(project, "study")
    return sdir


def _claim(project, status="measured", values=None, source=None):
    path = new_claim(project, "a measured thing")
    meta, body = read_md(path)
    meta["status"] = status
    meta["values"] = values if values is not None else {"x": 0.731}
    meta["source"] = source if source is not None else {}
    write_md(path, meta, body)
    write_claims_index(project)  # as a user would after editing the claim
    return path


def _set(path, **kv):
    meta, body = read_md(path)
    meta.update(kv)
    write_md(path, meta, body)


def _pass_review(project, target, level="L1"):
    p = new_review(project, target, level)
    _set(p, result="passed")
    _commit_all(project, "review")
    return p


# --- prereg-integrity -------------------------------------------------------

def test_prereg_edit_detected(project):
    sdir = _study(project)
    lock_study(project, "S-001")
    assert _rules(run_checks(project, fast=True), "prereg-integrity") == []
    with (sdir / "prereg.md").open("a", encoding="utf-8", newline="\n") as f:
        f.write(" ")  # whitespace only
    f = _rules(run_checks(project, fast=True), "prereg-integrity")
    assert f and f[0].level == "error" and f[0].path.endswith("prereg.md")


def test_amendment_edit_detected(project):
    from maxwells_demon.lock import lock_amendment
    sdir = _study(project)
    lock_study(project, "S-001")
    a = sdir / "amendments" / "A-01-2026-12-09.md"
    a.write_text("# change\n", encoding="utf-8", newline="\n")
    lock_amendment(project, "S-001", a, results_seen=False)
    assert _rules(run_checks(project, fast=True), "prereg-integrity") == []
    a.write_text("# changed\n", encoding="utf-8", newline="\n")
    f = _rules(run_checks(project, fast=True), "prereg-integrity")
    assert f and "A-01" in f[0].message
    a.unlink()
    f = _rules(run_checks(project, fast=True), "prereg-integrity")
    assert f and "A-01" in f[0].message


# --- run-order / run-metadata ----------------------------------------------

def _hand_run(project, sdir, run_id, **over):
    meta = read_yaml(sdir / "study.yaml")
    data = dict(run_id=run_id, study="S-001", mode="confirmatory", command=["x"],
                params={}, seed=0, commit=gitutil.head(project.root), dirty=False,
                env_hash="e", lock_hash=meta.get("lock_hash"), cache_key="k",
                cache_hit_of=None, started="t", finished="t", exit_code=0,
                outputs={}, stored_only=[])
    data.update(over)
    rdir = sdir / "runs" / run_id
    rdir.mkdir(parents=True)
    (rdir / "metadata.json").write_text(json.dumps(data), encoding="utf-8")
    gitutil.commit(project.root, [rdir], f"run: S-001 {run_id}", {"Demon-Run": run_id})
    return rdir


def test_run_before_lock_flagged(project):
    sdir = _study(project)
    before_lock = gitutil.head(project.root)
    lock_study(project, "S-001")
    run_study(project, "S-001", [sys.executable, "-c", "pass"])
    assert _rules(run_checks(project), "run-order") == []
    _hand_run(project, sdir, "R-20000101-000000-aaaaaa", commit=before_lock)
    f = _rules(run_checks(project), "run-order")
    assert len(f) == 1 and f[0].level == "error"
    assert "R-20000101-000000-aaaaaa" in f[0].path


def test_run_lock_hash_mismatch(project):
    sdir = _study(project)
    lock_study(project, "S-001")
    _hand_run(project, sdir, "R-1", lock_hash="0" * 64)
    f = _rules(run_checks(project), "run-order")
    assert f and "lock_hash" in f[0].message


def test_run_metadata_rules(project):
    sdir = _study(project)
    lock_study(project, "S-001")
    _hand_run(project, sdir, "R-dirty", dirty=True)
    rdir = sdir / "runs" / "R-broken"
    rdir.mkdir()
    (rdir / "metadata.json").write_text('{"run_id": "R-broken"}', encoding="utf-8")
    (sdir / "runs" / "R-empty").mkdir()
    f = _rules(run_checks(project, fast=True), "run-metadata")
    paths = {x.path.split("/")[3] for x in f}
    assert paths == {"R-dirty", "R-broken", "R-empty"}
    assert all(x.level == "error" for x in f)


def test_exploratory_dirty_run_is_fine(project):
    _study(project)
    (project.root / "stray.txt").write_text("x", encoding="utf-8")
    run_study(project, "S-001", [sys.executable, "-c", "pass"], exploratory=True)
    assert _rules(run_checks(project), "run-metadata") == []


# --- exploratory-backing ----------------------------------------------------

def test_exploratory_cannot_back_measured(project):
    _study(project, mode="exploratory")
    c = _claim(project, "measured", source={"study": "S-001"})
    f = _rules(run_checks(project, fast=True), "exploratory-backing")
    assert f and f[0].level == "error" and f[0].path == "claims/C-0001.md"
    _set(c, status="open")
    assert _rules(run_checks(project, fast=True), "exploratory-backing") == []


def test_exploratory_run_cannot_back_exact(project):
    _study(project)
    meta = run_study(project, "S-001", [sys.executable, "-c", "pass"], exploratory=True)
    _claim(project, "exact", source={"study": "S-001", "run": meta.run_id})
    f = _rules(run_checks(project, fast=True), "exploratory-backing")
    assert f and meta.run_id in f[0].message


# --- promotion / pending-use ------------------------------------------------

def test_promotion_commit_allowed_but_pending(project):
    _claim(project, "exact", source={"derivation": "by symmetry"})
    _commit_all(project, "promote C-0001")
    assert _errors(run_checks(project, fast=True)) == []
    full = run_checks(project)
    assert _errors(full) == []
    w = _rules(full, "promotion")
    assert len(w) == 1 and w[0].level == "warning" and "pending approval" in w[0].message


def test_pending_claim_quoted_is_error(project):
    _claim(project, "exact", source={"derivation": "by symmetry"})
    (project.root / "log").mkdir(exist_ok=True)
    (project.root / "log" / "x.md").write_text("0.73 [C-0001]\n", encoding="utf-8")
    _commit_all(project)
    assert _rules(run_checks(project), "pending-use") == []
    (project.root / "STATE.md").write_text("result 0.73 [C-0001]\n", encoding="utf-8")
    assert _errors(run_checks(project, fast=True)) == []  # pending-use is a slow rule
    f = _rules(run_checks(project), "pending-use")
    assert len(f) == 1 and f[0].level == "error" and f[0].path == "STATE.md"


def test_pending_claim_backing_closed_verdict(project):
    sdir = _study(project)
    _claim(project, "measured", source={"study": "S-001"})
    _commit_all(project)
    assert _rules(run_checks(project), "pending-use") == []
    data = read_yaml(sdir / "study.yaml")
    data.update(status="closed", verdict="supported")
    write_yaml(sdir / "study.yaml", data)
    _commit_all(project)
    full = run_checks(project)
    f = _rules(full, "pending-use")
    assert f and f[0].path == "claims/C-0001.md" and "S-001" in f[0].message
    assert any(w.path.endswith("study.yaml") and w.level == "warning"
               for w in _rules(full, "promotion"))


def test_approved_claim_clean(project):
    _study(project)
    c = _claim(project, "exact", source={"study": "S-001", "derivation": "by symmetry"})
    _commit_all(project, "promote")
    (project.root / "STATE.md").write_text("x = 0.73 [C-0001]\n", encoding="utf-8")
    _commit_all(project)
    _pass_review(project, "C-0001")
    assert not claim_approved(project, "C-0001")
    approve(project, "C-0001", stdin=Tty(), input_fn=lambda _: "yes")
    assert claim_approved(project, "C-0001")
    from maxwells_demon.index import write_claims_index
    write_claims_index(project)
    assert [f for f in run_checks(project) if f.rule != "role-trailer"] == []
    # an uncommitted change makes it pending again
    _set(c, values={"x": 0.7312})
    assert not claim_approved(project, "C-0001")
    # a committed change after approval also needs a new review + approval
    _commit_all(project)
    assert not claim_approved(project, "C-0001")
    assert _rules(run_checks(project), "pending-use")


def _approval_commit(project, target):
    gitutil.commit(project.root, [], f"approve: {target}", {"Demon-Approved": target},
                   allow_empty=True)


def test_review_level_and_reviewed_commit(project):
    _study(project)
    _claim(project, "measured", source={"study": "S-001"})
    _commit_all(project)
    root = gitutil.git(project.root, "rev-list", "--max-parents=0", "HEAD")
    # stale review: reviewed_commit predates the claim's last change
    p = _pass_review(project, "C-0001", "L1")
    _set(p, reviewed_commit=root)
    _commit_all(project)
    _approval_commit(project, "C-0001")
    assert not claim_approved(project, "C-0001")
    # fresh L1 review: enough at L1, not at L2
    _pass_review(project, "C-0001", "L1")
    assert claim_approved(project, "C-0001")
    project.config.review.promotion_level = "L2"
    assert not claim_approved(project, "C-0001")
    _pass_review(project, "C-0001", "L2")
    assert claim_approved(project, "C-0001")


def _reviewed_claim(project):
    _study(project)
    _claim(project, "measured", source={"study": "S-001"})
    _commit_all(project)
    _pass_review(project, "C-0001", "L1")


def test_approval_trailer_on_a_tree_changing_commit_does_not_count(project):
    _reviewed_claim(project)
    (project.root / "notes.txt").write_text("forged\n", encoding="utf-8")
    gitutil.commit(project.root, [project.root / "notes.txt"], "work",
                   {"Demon-Approved": "C-0001"})
    assert not claim_approved(project, "C-0001")
    _approval_commit(project, "C-0001")  # empty, as demon approve makes it
    assert claim_approved(project, "C-0001")


def test_signed_approvals_required(project):
    _reviewed_claim(project)
    _approval_commit(project, "C-0001")  # unsigned
    assert claim_approved(project, "C-0001")
    project.config.require_signed_approvals = True
    assert not claim_approved(project, "C-0001")


def test_approval_before_change_does_not_count(project):
    _study(project)
    c = _claim(project, "measured", source={"study": "S-001"})
    _commit_all(project)
    _approval_commit(project, "C-0001")
    _set(c, values={"x": 0.9})
    _commit_all(project)
    _pass_review(project, "C-0001", "L1")
    assert not claim_approved(project, "C-0001")


def test_study_approved(project):
    _locked_run(project)
    sdir = next((project.root / "studies").glob("S-001-*"))
    data = read_yaml(sdir / "study.yaml")
    data.update(status="closed", verdict="supported")
    write_yaml(sdir / "study.yaml", data)
    (sdir / "verdict.md").write_text("# Verdict\n\nsupported\n", encoding="utf-8")
    _commit_all(project)
    assert not study_approved(project, "S-001")
    _pass_review(project, "S-001")
    approve(project, "S-001", stdin=Tty(), input_fn=lambda _: "yes")
    assert study_approved(project, "S-001")
    assert _rules(run_checks(project), "promotion") == []


def test_uncommitted_claim_does_not_crash(project):
    _study(project)
    _claim(project, "measured", source={"study": "S-001"})  # never committed
    (project.root / "STATE.md").write_text("0.73 [C-0001]\n", encoding="utf-8")
    full = run_checks(project)
    assert _rules(full, "rule-crash") == []
    assert _rules(full, "promotion") and _rules(full, "pending-use")
    assert not claim_approved(project, "C-0001")


# --- numbers ----------------------------------------------------------------

def test_numbers_match_with_rounding(project):
    _claim(project, "open", values={"x": 0.731, "ys": [1.5, 2.25]})
    state = project.root / "STATE.md"

    def num_errors(text):
        state.write_text(text, encoding="utf-8")
        return _rules(run_checks(project, fast=True), "numbers")

    assert num_errors("x is 0.73 [C-0001]\n") == []
    assert num_errors("x is 7.3e-1 [C-0001]\n") == []
    assert num_errors("y is 2.2 [C-0001] or 2.25 [C-0001] or 2 [C-0001]\n") == []
    f = num_errors("x is 0.74 [C-0001]\n")
    assert len(f) == 1 and f[0].level == "error" and f[0].path == "STATE.md"
    assert num_errors("x is 0.73 [C-0042]\n")
    assert num_errors("x is 7.4e-1 [C-0001]\n")


def test_numbers_refuted_or_superseded(project):
    c = _claim(project, "refuted", values={"x": 0.731})
    (project.root / "STATE.md").write_text("0.73 [C-0001]\n", encoding="utf-8")
    assert _rules(run_checks(project, fast=True), "numbers")
    _set(c, status="open", superseded_by="C-0002")
    assert _rules(run_checks(project, fast=True), "numbers")
    _set(c, superseded_by=None)
    assert _rules(run_checks(project, fast=True), "numbers") == []


def test_numbers_ignore_dates_ranges_thousands(project):
    _claim(project, "open", values={"x": 0.731, "n": -1.25})
    state = project.root / "STATE.md"

    def num_errors(text):
        state.write_text(text, encoding="utf-8")
        return _rules(run_checks(project, fast=True), "numbers")

    assert num_errors("on 2026-12-09 [C-0001]\n") == []
    assert num_errors("between 0.7-0.8 [C-0001]\n") == []
    f = num_errors("about 1,234 [C-0001]\n")  # read whole, never as `234`
    assert len(f) == 1 and "1,234 [C-0001]" in f[0].message
    assert num_errors("ratio 3/4 [C-0001] at 12:30 [C-0001]\n") == []
    assert num_errors("n = -1.25 [C-0001], (-1.2 [C-0001]) and -1 [C-0001]\n") == []
    f = num_errors("n = -1.4 [C-0001]\n")
    assert len(f) == 1 and "-1.4" in f[0].message
    assert num_errors("n is 1.25 [C-0001]\n")  # sign matters
    assert num_errors("x is 0.73 [C-10000]\n")  # 5-digit IDs are checked too


def test_thousands_separator_one_finding_or_none(project):
    _claim(project, "open", values={"n": 1234.0})
    assert _num_findings(project, "total 1,234.0 [C-0001]\n") == []
    assert _num_findings(project, "total 1,234,567.5 [C-0001] and 1234.0 [C-0001]\n")[0]\
        .message.startswith("line 1: 1,234,567.5 [C-0001] does not match")
    assert len(_num_findings(project, "total 1,235.0 [C-0001]\n")) == 1
    assert quoted_matches("1,234.0", [1234.0])


def _lock_amended(project):
    from maxwells_demon.lock import lock_amendment
    sdir = _study(project)
    lock_study(project, "S-001")
    a = sdir / "amendments" / "A-01-2026-12-09.md"
    a.write_text("# change\n", encoding="utf-8", newline="\n")
    lock_amendment(project, "S-001", a, results_seen=False)
    return sdir, a


def test_lock_provenance_clean(project):
    _lock_amended(project)
    assert _rules(run_checks(project), "lock-provenance") == []


def test_lock_provenance_rewritten_lock_hash(project):
    from maxwells_demon.lock import prereg_hash
    sdir, _ = _lock_amended(project)
    with (sdir / "prereg.md").open("a", encoding="utf-8", newline="\n") as fh:
        fh.write("sneaky edit\n")
    data = read_yaml(sdir / "study.yaml")
    data["lock_hash"] = prereg_hash(sdir / "prereg.md")
    write_yaml(sdir / "study.yaml", data)
    _commit_all(project)
    assert _rules(run_checks(project, fast=True), "prereg-integrity") == []  # shortcut works
    f = _rules(run_checks(project), "lock-provenance")
    assert f and all(x.level == "error" for x in f)
    assert any("lock_hash" in x.message for x in f)


def test_lock_provenance_rewritten_amendment_hash(project):
    from maxwells_demon.lock import prereg_hash
    sdir, a = _lock_amended(project)
    a.write_text("# other change\n", encoding="utf-8", newline="\n")
    data = read_yaml(sdir / "study.yaml")
    data["amendments"][0]["hash"] = prereg_hash(a)
    write_yaml(sdir / "study.yaml", data)
    assert _rules(run_checks(project, fast=True), "prereg-integrity") == []
    f = _rules(run_checks(project), "lock-provenance")
    assert f and any("A-01" in x.message for x in f)


def test_lock_provenance_no_lock_commit(project):
    sdir = _study(project)
    from maxwells_demon.lock import prereg_hash
    data = read_yaml(sdir / "study.yaml")
    data.update(lock_hash=prereg_hash(sdir / "prereg.md"), status="preregistered")
    write_yaml(sdir / "study.yaml", data)
    _commit_all(project)
    f = _rules(run_checks(project), "lock-provenance")
    assert len(f) == 1 and "no Demon-Lock commit" in f[0].message


def test_numbers_scan_scope(project):
    _claim(project, "open", values={"x": 0.731})
    sdir = new_study(project, "demo", "Q-01")
    bad = "0.99 [C-0001]\n"
    for rel in ("log/a.md", "archive/a.md", "claims/notes.md", ".demon/a.md",
                f"{sdir.relative_to(project.root).as_posix()}/reviews/RV-x.md", "notes.txt"):
        p = project.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(bad, encoding="utf-8")
    assert _rules(run_checks(project, fast=True), "numbers") == []
    (sdir / "notes" / "n.md").write_text(bad, encoding="utf-8")
    f = _rules(run_checks(project, fast=True), "numbers")
    assert len(f) == 1 and f[0].path.endswith("notes/n.md")


@settings(max_examples=300, deadline=None)
@given(x=st.floats(min_value=-1e9, max_value=1e9, allow_nan=False, allow_infinity=False),
       k=st.integers(min_value=0, max_value=8))
def test_numbers_roundtrip(x, k):
    q = f"{x:.{k}f}"
    m = NUMBER_TAG.search(f"value {q} [C-0001]")
    assert m and m.group(1) == q
    assert quoted_matches(q, [x])


@settings(max_examples=200, deadline=None)
@given(x=st.floats(min_value=-1e30, max_value=1e30, allow_nan=False, allow_infinity=False),
       s=st.integers(min_value=1, max_value=8))
def test_numbers_roundtrip_scientific(x, s):
    q = f"{x:.{s - 1}e}"
    assert quoted_matches(q, [x])


# --- framework rulings --------------------------------------------------------

def test_rule_crash_becomes_finding(project):
    @register("boom-demo")
    def boom(p):
        raise ValueError("kaput")
    try:
        f = _rules(run_checks(project, fast=True), "rule-crash")
        assert len(f) == 1 and f[0].level == "error" and f[0].path == ""
        assert f[0].message == "boom-demo: kaput"
    finally:
        RULES[:] = [r for r in RULES if r[0] != "boom-demo"]


def test_decision_id_pattern_unified(project):
    project.decisions_dir.mkdir(exist_ok=True)
    (project.decisions_dir / "D-001.md").write_text("---\nid: D-001\ndate: 2026-01-01\n---\n",
                                                    encoding="utf-8")
    assert "D-001" in scan_ids(project)
    assert _rules(run_checks(project, fast=True), "schema") == []


# --- backing ----------------------------------------------------------------

def _locked_run(project, code="pass", exploratory=False):
    from maxwells_demon.runs import RunError
    sdir = project.root / "studies"
    if not list(sdir.glob("S-001-*")):
        _study(project)
        lock_study(project, "S-001")
    try:
        return run_study(project, "S-001", [sys.executable, "-c", code],
                         exploratory=exploratory, no_cache=True).run_id
    except RunError:
        runs = sorted(p.name for p in next(sdir.glob("S-001-*")).joinpath("runs").glob("R-*"))
        return runs[-1]


def _backing(project):
    return _rules(run_checks(project, fast=True), "backing")


def test_backing_measured_needs_run(project):
    _study(project)
    _claim(project, "measured", source={"study": "S-001"})
    f = _backing(project)
    assert len(f) == 1 and f[0].level == "error" and f[0].path == "claims/C-0001.md"


def test_backing_unknown_run(project):
    _locked_run(project)
    _claim(project, "measured", source={"study": "S-001", "run": "R-20000101-000000-abcdef"})
    assert _backing(project)


def test_backing_good_confirmatory_run(project):
    rid = _locked_run(project)
    _claim(project, "measured", source={"study": "S-001", "run": rid})
    assert _backing(project) == []


def test_backing_run_of_another_study(project):
    rid = _locked_run(project)
    new_study(project, "other", "Q-01")
    _claim(project, "measured", source={"study": "S-002", "run": rid})
    assert _backing(project)


def test_backing_failed_run(project):
    rid = _locked_run(project, code="raise SystemExit(3)")
    _claim(project, "measured", source={"study": "S-001", "run": rid})
    assert _backing(project)


def test_backing_exploratory_run(project):
    rid = _locked_run(project, exploratory=True)
    _claim(project, "exact", source={"study": "S-001", "run": rid})
    assert _backing(project)


def test_backing_exact_by_derivation(project):
    _claim(project, "exact", source={"derivation": "notes/proof.md, eq. 3"})
    assert _backing(project) == []
    _claim(project, "exact", source={"derivation": "  "})
    f = _backing(project)
    assert len(f) == 1 and f[0].path == "claims/C-0002.md"
    _claim(project, "measured", source={"derivation": "a proof"})
    assert len(_backing(project)) == 2  # measured needs a run


# --- numbers: units, markup, bare tags --------------------------------------

def test_numbers_with_unit_percent_and_markup(project):
    _claim(project, "open", values={"m": 9.99, "a": 5.0, "p": 42, "b": 1.5})
    state = project.root / "STATE.md"

    def num(text):
        state.write_text(text, encoding="utf-8")
        return [f for f in run_checks(project, fast=True)
                if f.rule in ("numbers", "unchecked-tag")]

    for good in ("mass 9.99 GeV [C-0001]\n", "a = **5.0** [C-0001]\n", "42% [C-0001]\n",
                 "$1.5$ [C-0001]\n", "9.99 GeV/c^2 [C-0001]\n", "42 % [C-0001]\n"):
        assert num(good) == [], good
    for bad in ("mass 9.98 GeV [C-0001]\n", "a = **5.1** [C-0001]\n", "43% [C-0001]\n",
                "$1.6$ [C-0001]\n"):
        f = num(bad)
        assert len(f) == 1 and f[0].level == "error" and f[0].rule == "numbers", bad


def test_bare_tag_is_unchecked_warning(project):
    _claim(project, "open", values={"x": 0.731})
    (project.root / "STATE.md").write_text("as shown in [C-0001]\n", encoding="utf-8")
    f = [x for x in run_checks(project, fast=True) if x.rule == "unchecked-tag"]
    assert len(f) == 1 and f[0].level == "warning"
    assert "tag not checked: no number found" in f[0].message


def test_refuted_or_superseded_bare_tag_is_error(project):
    c = _claim(project, "refuted", values={"x": 0.731})
    (project.root / "STATE.md").write_text("see [C-0001] for details\n", encoding="utf-8")
    f = _rules(run_checks(project, fast=True), "numbers")
    assert len(f) == 1 and f[0].level == "error" and "refuted" in f[0].message
    _set(c, status="open", superseded_by="C-0002")
    f = _rules(run_checks(project, fast=True), "numbers")
    assert len(f) == 1 and "superseded" in f[0].message


def test_unlocked_amendment_warns(project):
    from maxwells_demon.lock import lock_amendment
    sdir = _study(project)
    lock_study(project, "S-001")
    a = sdir / "amendments" / "A-01-2026-12-09.md"
    a.write_text("# change\n", encoding="utf-8", newline="\n")
    f = _rules(run_checks(project, fast=True), "amendment-unlocked")
    assert len(f) == 1 and f[0].level == "warning" and f[0].path.endswith(a.name)
    lock_amendment(project, "S-001", a, results_seen=False)
    assert _rules(run_checks(project, fast=True), "amendment-unlocked") == []


def _num_findings(project, text):
    (project.root / "STATE.md").write_text(text, encoding="utf-8")
    return [f for f in run_checks(project, fast=True) if f.rule in ("numbers", "unchecked-tag")]


def test_prose_words_are_not_units(project):
    _claim(project, "open", values={"x": 0.731})
    for text in ("Table 2 shows [C-0001] holds.\n", "over 10 runs [C-0001]\n",
                 "in 2024 we saw [C-0001]\n"):
        f = _num_findings(project, text)
        assert [x for x in f if x.level == "error"] == [], text
        assert [x.rule for x in f] == ["unchecked-tag"], text


def test_allowlisted_units(project):
    _claim(project, "open", values={"x": 9.81})
    for good in ("9.81 m/s^2 [C-0001]\n", "9.81 cm^-1 [C-0001]\n", "9.81 MeV [C-0001]\n",
                 "9.81 kg m^2 [C-0001]\n", "9.81 µs [C-0001]\n", "9.81 kHz [C-0001]\n",
                 "9.81 σ [C-0001]\n", "9.81 mol [C-0001]\n"):
        assert _num_findings(project, good) == [], good
    f = _num_findings(project, "9.82 m/s^2 [C-0001]\n")
    assert len(f) == 1 and f[0].level == "error"


def test_uncertainty_checks_central_value(project):
    _claim(project, "open", values={"m": 0.731})
    for good in ("0.731 ± 0.002 GeV [C-0001]\n", "0.731 +/- 0.002 GeV [C-0001]\n",
                 "0.731±0.002 [C-0001]\n"):
        assert _num_findings(project, good) == [], good
    for bad in ("0.732 ± 0.002 GeV [C-0001]\n", "0.732 +/- 0.731 [C-0001]\n"):
        f = _num_findings(project, bad)
        assert len(f) == 1 and f[0].level == "error" and "0.732" in f[0].message, bad


def test_underscore_emphasis_around_number(project):
    _claim(project, "open", values={"a": 5.0})
    assert _num_findings(project, "_5.0_ [C-0001]\n") == []
    assert _num_findings(project, "__5.0__ [C-0001]\n") == []
    f = _num_findings(project, "_5.1_ [C-0001]\n")
    assert len(f) == 1 and f[0].level == "error"
    # an identifier is not emphasis
    f = _num_findings(project, "x_5 [C-0001]\n")
    assert [x.rule for x in f] == ["unchecked-tag"]


# --- committed reviews / substantive changes (Task 9) -----------------------

def _set_yaml(sdir, **kv):
    data = read_yaml(sdir / "study.yaml")
    data.update(kv)
    write_yaml(sdir / "study.yaml", data)


def test_uncommitted_review_does_not_qualify(project):
    from maxwells_demon.approve import ApproveError
    from maxwells_demon.checks.claims import committed_reviews, review_qualifies
    sdir = _study(project, mode="exploratory")
    _set_yaml(sdir, status="closed", verdict="exploratory")
    _commit_all(project, "close")
    p = new_review(project, "S-001", "L1")
    _set(p, result="passed")  # written and passed, never committed
    assert committed_reviews(project, "S-001") == []
    assert not review_qualifies(project, "S-001")
    before = gitutil.head(project.root)
    with pytest.raises(ApproveError):
        approve(project, "S-001", stdin=Tty(), input_fn=lambda _: "yes")
    assert gitutil.head(project.root) == before
    assert _rules(run_checks(project), "promotion")
    _commit_all(project, "review")
    assert [r.id for r in committed_reviews(project, "S-001")] == ["RV-001"]
    assert review_qualifies(project, "S-001")
    approve(project, "S-001", stdin=Tty(), input_fn=lambda _: "yes")
    assert _rules(run_checks(project), "promotion") == []


def test_committed_review_edited_in_tree_does_not_qualify(project):
    from maxwells_demon.checks.claims import review_qualifies
    sdir = _study(project, mode="exploratory")
    p = new_review(project, "S-001", "L1")
    _commit_all(project, "blocked review")
    _set(p, result="passed")  # dirty edit of a committed review
    assert not review_qualifies(project, "S-001")


def test_status_only_commit_keeps_review_valid(project):
    from maxwells_demon.checks.claims import review_qualifies, substantive_last_change
    sdir = _study(project)
    _set_yaml(sdir, status="analysed", verdict="supported")
    _commit_all(project, "analysed")
    analysed = gitutil.head(project.root)
    _pass_review(project, "S-001")
    _set_yaml(sdir, status="reviewed")
    _commit_all(project, "reviewed")
    _set_yaml(sdir, status="closed")
    _commit_all(project, "closed")
    assert substantive_last_change(project, sdir / "study.yaml") == analysed
    assert review_qualifies(project, "S-001")


def test_substantive_last_change_other_paths_and_dirty(project):
    from maxwells_demon.checks.claims import substantive_last_change
    sdir = _study(project)
    prereg = sdir / "prereg.md"
    assert substantive_last_change(project, prereg) == gitutil.last_commit_touching(
        project.root, prereg)
    _set_yaml(sdir, status="running")
    assert substantive_last_change(project, sdir / "study.yaml") is None  # dirty
    assert substantive_last_change(project, sdir / "nope.yaml") is None


def test_verdict_change_after_review_invalidates_it(project):
    from maxwells_demon.checks.claims import review_qualifies
    sdir = _study(project)
    _set_yaml(sdir, status="analysed", verdict="supported")
    _commit_all(project, "analysed")
    _pass_review(project, "S-001")
    assert review_qualifies(project, "S-001")
    _set_yaml(sdir, verdict="refuted")
    _commit_all(project, "flip verdict")
    assert not review_qualifies(project, "S-001")
    _set_yaml(sdir, status="closed", verdict="supported")  # back again: still a change
    _commit_all(project, "flip back")
    assert not review_qualifies(project, "S-001")


def test_approval_must_follow_status_change(project):
    sdir = _study(project, mode="exploratory")
    _set_yaml(sdir, status="analysed", verdict="exploratory")
    _commit_all(project, "analysed")
    _pass_review(project, "S-001")
    _set_yaml(sdir, status="closed")
    _commit_all(project, "closed")
    _approval_commit(project, "S-001")
    assert study_approved(project, "S-001")
    _set_yaml(sdir, status="reviewed")
    _commit_all(project, "status only")
    assert not study_approved(project, "S-001")


def test_review_of_side_branch_commit_does_not_qualify(project):
    """A review whose reviewed_commit is not in HEAD's history saw some other tree."""
    from maxwells_demon.checks.claims import review_qualifies
    _study(project)
    _claim(project, "measured", source={"study": "S-001"})
    _commit_all(project)
    root = project.root
    gitutil.git(root, "checkout", "-q", "-b", "side")
    gitutil.git(root, "commit", "-q", "--allow-empty", "-m", "side")
    side = gitutil.head(root)
    gitutil.git(root, "checkout", "-q", "-")
    p = _pass_review(project, "C-0001", "L1")
    _set(p, reviewed_commit=side)
    _commit_all(project)
    assert not review_qualifies(project, "C-0001")
    _pass_review(project, "C-0001", "L1")
    assert review_qualifies(project, "C-0001")


# --- claim-status: a claim's refuted is not its study's refuted ------------

def _refuted_study_claim(project, status):
    sdir = _study(project)
    _claim(project, status, source={"study": "S-001"})
    data = read_yaml(sdir / "study.yaml")
    data.update(status="analysed", verdict="refuted")
    write_yaml(sdir / "study.yaml", data)
    _commit_all(project)
    return _rules(run_checks(project, fast=True), "claim-status")


def test_f04_refuted_claim_from_refuted_study_warns(project):
    f = _refuted_study_claim(project, "refuted")
    assert len(f) == 1 and f[0].level == "warning" and f[0].path == "claims/C-0001.md"
    assert f[0].message == (
        "C-0001 is refuted, like its study's verdict; a claim's status is about its own "
        "statement \u2014 a measurement that refutes a hypothesis is `measured`")


def test_f04_measured_claim_from_refuted_study_is_clean(project):
    assert _refuted_study_claim(project, "measured") == []
