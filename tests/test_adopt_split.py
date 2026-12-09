import datetime

import pytest
from hypothesis import given, settings, strategies as st

from maxwells_demon.adopt.split import (SplitError, decode, outline, pieces, render_outline,
                                        slugify, uncovered)
from maxwells_demon.model.adopt import Entry, Part, SectionRule

LEDGER = """# Ledger

## 4.1 Alpha
Statement: alpha holds.

## 4.2 Beta
Statement: beta holds.

## 4.3 Gamma
body

### sub
deep

## 4.4 Delta
last
"""
CLAIMS = SectionRule(kind="claim", heading=r"^## (?P<label>(?P<alias>4\.\d)) (?P<statement>.+)$",
                     alias_prefix="ledger ")


def entry(**kw):
    return Entry(**{"from": "notes/ledger.md", "action": "split", "reason": "r", **kw})


def test_outline_levels_and_ends():
    by = {h.text: h for h in outline(LEDGER)}
    assert by["# Ledger"].end == 16
    assert by["## 4.3 Gamma"].line == 9 and by["## 4.3 Gamma"].end == 14
    assert by["### sub"].end == 14
    assert by["## 4.4 Delta"].end == 16


def test_heading_inside_code_fence_ignored():
    text = "# a\n```\n# not\n```\n~~~\n## nor\n~~~\n## real\n"
    assert [h.text for h in outline(text)] == ["# a", "## real"]


def test_render_outline_grep_level_and_cap():
    out = render_outline(LEDGER, level=2)
    assert "### sub" not in out
    assert "3-5  2  ## 4.1 Alpha" in out
    assert "\n" not in render_outline(LEDGER, grep="Gamma")
    capped = render_outline(LEDGER, limit=2)
    assert capped.splitlines()[-1] == "… 4 more; narrow with --grep or --level"
    assert len(render_outline("# " + "x" * 200).split("  ", 2)[2]) == 80


def test_section_rule_makes_one_claim_per_heading():
    ps = pieces(LEDGER, entry(sections=[CLAIMS]))
    assert [p.fields["alias"] for p in ps] == [f"ledger 4.{i}" for i in (1, 2, 3, 4)]
    assert ps[0].fields["label"] == "4.1" and ps[0].fields["statement"] == "Alpha"
    assert ps[0].text == "## 4.1 Alpha\nStatement: alpha holds.\n\n"
    assert ps[2].text.endswith("### sub\ndeep\n\n")


def test_within_limits_rule_to_parent_section():
    text = "# A\n### x 1\nt\n# B\n### x 2\nu\n"
    rule = SectionRule(kind="decision", heading=r"^### (?P<title>.*)$", within=r"^# B")
    assert [p.fields["slug"] for p in pieces(text, entry(sections=[rule]))] == ["x-2"]


def test_explicit_part_takes_exact_lines():
    ps = pieces(LEDGER, entry(parts=[Part(kind="note", lines=(3, 4), to="n.md")]))
    assert ps[0].text == "## 4.1 Alpha\nStatement: alpha holds.\n"
    assert ps[0].fields == {"to": "n.md"}


def test_overlap_is_error():
    with pytest.raises(SplitError, match="^notes/ledger.md"):
        pieces(LEDGER, entry(sections=[CLAIMS], parts=[Part(kind="note", lines=(4, 4), to="n")]))


def test_range_past_eof_is_error():
    with pytest.raises(SplitError, match="^notes/ledger.md"):
        pieces(LEDGER, entry(parts=[Part(kind="note", lines=(1, 99), to="n")]))


def test_rule_matching_nothing_is_error():
    rule = SectionRule(kind="decision", heading=r"^## (?P<title>zzz)")
    with pytest.raises(SplitError, match="^notes/ledger.md"):
        pieces(LEDGER, entry(sections=[rule]))


def test_duplicate_alias_is_error():
    with pytest.raises(SplitError, match="^notes/ledger.md.*duplicate"):
        pieces("## 4.1 A\nx\n## 4.1 B\ny\n", entry(sections=[CLAIMS]))


def test_log_rule_month():
    rule = SectionRule(kind="log", heading=r"^## (?P<date>\S+)$")
    ps = pieces("## 2025-03-14\na\n## 2025-04\nb\n", entry(sections=[rule]))
    assert [p.fields["month"] for p in ps] == ["2025-03", "2025-04"]
    with pytest.raises(SplitError, match="^notes/ledger.md"):
        pieces("## March\na\n", entry(sections=[rule]))
    with pytest.raises(SplitError):
        pieces("## 2025-13-40\na\n", entry(sections=[rule]))


def test_decision_rule_slug_and_date():
    rule = SectionRule(kind="decision", heading=r"^## (?P<date>[\d-]+): (?P<title>.+)$")
    ps = pieces("## 2025-02-03: Freeze scope\nwhy\n", entry(sections=[rule]))
    assert ps[0].fields["slug"] == "freeze-scope"
    assert ps[0].fields["date"] == datetime.date(2025, 2, 3)


def test_slugify_non_ascii_and_empty():
    assert slugify("Résumé — final!") == "resume-final"
    assert slugify("§§") == "item"
    assert len(slugify("a" * 100)) == 40


def test_uncovered_reports_gaps_not_blank_lines():
    text = "intro\n\n# a\nx\n\n\n# b\ny\n\ntail\n"
    ps = pieces(text, entry(parts=[Part(kind="note", lines=(3, 6), to="a"),
                                   Part(kind="note", lines=(7, 8), to="b")]))
    assert uncovered(text, ps) == [(1, 2), (9, 10)]
    text = "a\n\n\nb\n"
    ps = pieces(text, entry(parts=[Part(kind="note", lines=(1, 1), to="a"),
                                   Part(kind="note", lines=(4, 4), to="b")]))
    assert uncovered(text, ps) == []


def test_decode_crlf_bom_and_non_utf8():
    assert decode(b"\xef\xbb\xbfa\r\nb\r\n", "x.md") == "a\nb\n"
    with pytest.raises(SplitError, match="x.md is not UTF-8; archive it or convert it first"):
        decode(b"\xff\xfe\x00", "x.md")


body = st.sampled_from(["", "text", "more text", "```", "# fenced?", "- item"])
head = st.builds(lambda lv, t: "#" * lv + " " + t, st.integers(1, 4),
                 st.sampled_from(["a", "b", "c d", "x 1"]))


@settings(deadline=None)
@given(st.lists(st.one_of(head, body), max_size=40), st.booleans())
def test_pieces_never_overlap_and_text_roundtrips(lines, trailing_newline):
    text = "\n".join(lines) + ("\n" if trailing_newline and lines else "")
    rule = SectionRule(kind="decision", heading=r"^### (?P<title>.*)$")
    try:
        ps = pieces(text, entry(sections=[rule]))
    except SplitError:
        return
    src = text.split("\n")
    if src and src[-1] == "":
        src.pop()
    seen: set[int] = set()
    for p in ps:
        a, b = p.lines
        assert not seen & set(range(a, b + 1))
        seen.update(range(a, b + 1))
        assert p.text == "\n".join(src[a - 1:b]) + "\n"
    gaps = {i for a, b in uncovered(text, ps) for i in range(a, b + 1)}
    assert not gaps & seen
    for i, line in enumerate(src, 1):
        if line.strip():
            assert (i in seen) != (i in gaps)


def test_required_group_not_participating_is_error():
    rule = SectionRule(kind="claim",
                       heading=r"^## (?:(?P<alias>4\.\d) )?(?P<statement>.+)$")
    with pytest.raises(SplitError, match=r"^notes/ledger.md line 1: .*alias"):
        pieces("## no number here\nx\n", entry(sections=[rule]))
    log = SectionRule(kind="log", heading=r"^## (?:(?P<date>\d{4}-\d{2}-\d{2})|other)")
    with pytest.raises(SplitError, match=r"line 3: .*date"):
        pieces("## 2025-01-02\nx\n## other\ny\n", entry(sections=[log]))


def test_invalid_grep_is_split_error():
    with pytest.raises(SplitError, match="grep"):
        render_outline(LEDGER, grep="(unclosed")
