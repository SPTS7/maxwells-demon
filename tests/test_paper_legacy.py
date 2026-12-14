"""legacy_tags: a manuscript's own claim-id tag form, resolved through aliases (A-09)."""
import pytest
from paperkit import make_paper

from maxwells_demon.checks import run_checks
from maxwells_demon.checks.paper_numbers import strip_tags
from maxwells_demon.frontmatter import read_md, write_md
from maxwells_demon.new import new_claim

PATTERN = r"\[(L [\d.]+)\]"


def _claim(project, aliases, values):
    p = new_claim(project, "a claim")
    meta, body = read_md(p)
    meta = dict(meta)
    meta.update(aliases=aliases, values=values)
    write_md(p, meta, body)
    return p.stem


def _legacy(project):
    return [f for f in run_checks(project, fast=True)
            if f.rule in ("numbers", "legacy-tags", "untagged-number")]


def _paper(project, text, pattern=PATTERN):
    kw = {"legacy_tags": {"pattern": pattern}} if pattern else {}
    make_paper(project, files={"manuscript/main.md": text}, **kw)


def test_matching_legacy_tag_is_checked_and_not_untagged(project):
    cid = _claim(project, ["L 2.65"], {"x": 0.5})
    _paper(project, "# T\n\nThe value is 0.5 [L 2.65] here.\n")
    msgs = [(f.level, f.rule, f.message) for f in _legacy(project)]
    assert msgs == [("warning", "legacy-tags",
                     "1 legacy tags; retag them as [C-NNNN]")], (msgs, cid)


def test_legacy_tag_value_mismatch_is_numbers_error(project):
    cid = _claim(project, ["L 2.65"], {"x": 0.5})
    _paper(project, "# T\n\nThe value is 0.7 [L 2.65] here.\n")
    errs = [f for f in _legacy(project) if f.level == "error"]
    assert len(errs) == 1 and errs[0].rule == "numbers"
    assert errs[0].message == (f"line 3: 0.7 [L 2.65] does not match any value of {cid} "
                               "(0.5)")


def test_unknown_legacy_tag_is_error(project):
    _claim(project, ["L 2.65"], {"x": 0.5})
    _paper(project, "# T\n\nThe value is 0.5 [L 9.9] here.\n")
    errs = [f.message for f in _legacy(project) if f.level == "error"]
    assert errs == ["line 3: unknown legacy tag L 9.9"]


def test_no_legacy_tags_no_warning_and_pattern_must_have_one_group(project):
    _paper(project, "# T\n\nplain\n", pattern=None)
    assert _legacy(project) == []


def test_bad_pattern_is_schema_error(project):
    from maxwells_demon.papers import PaperError
    with pytest.raises(PaperError, match="exactly one group"):
        _paper(project, "# T\n", pattern=r"\[L [\d.]+\]")  # no group


def test_many_foreign_brackets_warn_once(project):
    body = "# T\n\n" + "".join(f"item [L 1.{i}]\n" for i in range(25))
    _paper(project, body, pattern=None)
    warns = [f.message for f in run_checks(project, fast=True) if f.rule == "legacy-tags"]
    assert warns == ["25 bracketed tags not of the form [C-NNNN]; set legacy_tags in "
                     "paper.yaml if they are claim ids"]


def test_few_foreign_brackets_do_not_warn(project):
    body = "# T\n\n" + "".join(f"item [L 1.{i}]\n" for i in range(20))
    _paper(project, body, pattern=None)
    assert [f for f in run_checks(project, fast=True) if f.rule == "legacy-tags"] == []


def test_links_citations_and_claim_tags_are_not_foreign_brackets(project):
    body = ("# T\n\n" + "".join(f"[a{i}](http://x/{i}) [@k{i}] [C-{i:04d}] [x]\n"
                                for i in range(30)))
    _paper(project, body, pattern=None)
    assert [f for f in run_checks(project, fast=True) if f.rule == "legacy-tags"] == []


def test_strip_tags_removes_legacy_tags_too():
    assert strip_tags("x 0.5 [L 2.65] and 1 [C-0001].", PATTERN) == "x 0.5 and 1."
    assert strip_tags("x 0.5 [L 2.65].") == "x 0.5 [L 2.65]."
