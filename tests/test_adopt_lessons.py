"""Lessons of a first real adoption: pending answers, results_seen ask, richer show and dry run,
table and list units."""
import pytest
from pydantic import ValidationError
from typer.testing import CliRunner

from maxwells_demon.adopt import MAPPING_FILE, AdoptError, approval
from maxwells_demon.adopt import apply as ap
from maxwells_demon.adopt import start as st
from maxwells_demon.adopt.split import SplitError, pieces
from maxwells_demon.cli import app
from maxwells_demon.model.adopt import Entry, Mapping, Part, SectionRule
from messy_repo import _commit, _write, mapping_yaml
from test_adopt_apply import Tty, ready

runner = CliRunner()


def run(root, monkeypatch, *args):
    monkeypatch.chdir(root)
    return runner.invoke(app, ["adopt", *args])


def started(messy, text):
    proj = st.start(messy.root)
    (messy.root / MAPPING_FILE).write_text(text, encoding="utf-8", newline="\n")
    return proj


def asked(messy):
    text = mapping_yaml(messy)
    assert "results_seen: true" in text
    return text.replace("results_seen: true", "results_seen: ask")


# --- results_seen: ask (A-01, A-07)

def test_results_seen_ask_is_accepted_but_not_other_strings():
    Part(kind="amendment", lines=[1, 2], study="S-001", results_seen="ask")
    with pytest.raises(ValidationError):
        Part(kind="amendment", lines=[1, 2], study="S-001", results_seen="unknown")


def test_status_lists_ask_parts_as_needing_the_user(messy, monkeypatch):
    started(messy, asked(messy))
    r = run(messy.root, monkeypatch, "status")
    assert r.exit_code == 0, r.output
    assert "needs your answer:" in r.output
    assert "B1: LEDGER.md: amendment at lines" in r.output
    assert "problem: B1: LEDGER.md: amendment" not in r.output


def test_approve_refuses_a_batch_with_an_ask_part(messy):
    proj = started(messy, asked(messy))
    with pytest.raises(AdoptError) as e:
        approval.approve(proj, "B1", stdin=Tty(), input_fn=lambda p: "yes")
    msg = str(e.value)
    assert "LEDGER.md" in msg and "lines" in msg and "set results_seen to true or false" in msg
    approval.approve(proj, "B0", stdin=Tty(), input_fn=lambda p: "yes")  # other batches fine


def test_apply_refuses_ask(messy):
    proj = started(messy, asked(messy))
    assert any("results_seen" in b and "needs your answer" in b for b in ap.plan(proj).blocked)


def test_ask_on_a_moved_amendment_blocks_too(messy):
    text = mapping_yaml(messy) + (
        "  - id: B4\n    title: am\n    entries:\n"
        "      - {from: a.md, action: move, to: studies/S-001-decay/amendments/"
        "A-02-2025-03-05.md, results_seen: ask, reason: r}\n")
    _write(messy.root, "a.md", "amendment text\n")
    _commit(messy.root, "2025-03-10", "extra")
    proj = started(messy, text)
    assert any("needs your answer" in b and "B4" in b for b in ap.plan(proj).blocked)


# --- pending (A-02)

PENDING = ("pending:\n  - {question: Is S-002 exploratory?, assumed: confirmatory}\n"
           "  - {question: Is the 2024 data in scope?, assumed: yes}\n")


def with_pending(messy):
    return mapping_yaml(messy).replace("status_map:", PENDING + "status_map:", 1)


def test_pending_is_optional_and_strict():
    m = Mapping(version=1, name="x")
    assert m.pending == []
    with pytest.raises(ValidationError):
        Mapping(version=1, name="x", pending=[{"question": "q"}])


def test_status_prints_pending(messy, monkeypatch):
    started(messy, with_pending(messy))
    out = run(messy.root, monkeypatch, "status").output
    assert "Is S-002 exploratory?" in out and "assumed: confirmatory" in out


def test_show_b0_repeats_pending_at_the_top(messy, monkeypatch):
    started(messy, with_pending(messy))
    lines = run(messy.root, monkeypatch, "show", "B0").output.splitlines()
    assert any("Is the 2024 data in scope?" in ln for ln in lines[:5])


def test_approving_b0_with_pending_shows_them_and_asks_yes(messy, capsys):
    proj = started(messy, with_pending(messy))
    prompts = []
    approval.approve(proj, "B0", stdin=Tty(), input_fn=lambda p: prompts.append(p) or "yes")
    out = capsys.readouterr().out
    assert out.count("Is S-002 exploratory?") >= 2  # in the plan and again before the prompt
    assert "assumed" in prompts[0] and "yes" in prompts[0]
    assert approval.status(proj)["B0"] == "approved"
    with pytest.raises(AdoptError, match="not approved"):
        approval.approve(proj, "B0", stdin=Tty(), input_fn=lambda p: "")


def test_changing_pending_makes_b0_stale(messy):
    proj = started(messy, with_pending(messy))
    approval.approve(proj, "B0", stdin=Tty(), input_fn=lambda p: "yes")
    (messy.root / MAPPING_FILE).write_text(
        with_pending(messy).replace("assumed: yes", "assumed: no"), encoding="utf-8")
    assert approval.status(proj)["B0"] == "stale"


# --- status_map nudge

def test_status_and_show_warn_about_labels_missing_from_status_map(messy, monkeypatch):
    started(messy, mapping_yaml(messy).replace("REFUTED: refuted, ", ""))
    line = '1 parts carry label "REFUTED", not in status_map; they will import as open'
    assert line in run(messy.root, monkeypatch, "status").output
    assert line in run(messy.root, monkeypatch, "show", "B0").output
    assert line in run(messy.root, monkeypatch, "show", "B1").output


def test_no_warning_when_every_label_is_mapped(messy, monkeypatch):
    started(messy, mapping_yaml(messy))
    assert "not in status_map" not in run(messy.root, monkeypatch, "status").output


# --- show counts (A-03)

def test_show_prints_records_per_rule_with_first_and_last(messy, monkeypatch):
    started(messy, mapping_yaml(messy))
    out = run(messy.root, monkeypatch, "show", "B1").output
    assert "4 records; first:" in out
    assert "4.1" in out and "4.2" in out and "4.3" in out and "last:" in out and "4.4" in out
    assert "2 records" in out and "3 records" in out


# --- dry run lists records (A-11)

def test_dry_run_lists_each_new_record(messy, monkeypatch):
    ready(messy)
    r = run(messy.root, monkeypatch, "apply", "--dry-run")
    assert r.exit_code == 0, r.output
    assert "C-0001  claim  (ledger 4.1)  Return exponent" in r.output
    assert "D-001  decision" in r.output
    assert "log/2025-01  log" in r.output


def test_dry_run_caps_non_claims_unless_full():
    p = ap.ApplyPlan(writes={"x": ""}, records=[
        *((f"C-{i:04d}", "claim", f"a{i}", "s") for i in range(1, 31)),
        *((f"D-{i:03d}", "decision", "", "t") for i in range(1, 26))])
    short = p.summary()
    assert "C-0030" in short and "D-020" in short and "D-021" not in short
    assert "… and 5 more" in short
    assert "D-025" in p.summary(full=True)


# --- table-row and list-item units (A-06)

REGISTER = """# Plan

## Decisions register

| ID | Date | Decision |
|----|------|----------|
| D1 | 2025-01-10 | Use open boundaries |
| D2 | 2025-02-03 | Freeze scope |

## Other

| ID | Date | Decision |
|----|------|----------|
| X1 | 2025-05-05 | Not in the register |
"""
BULLETS = """# Plan

## Decisions

- 2025-01-10: use open boundaries
  because they are cheaper
- 2025-02-03: freeze scope

1. 2025-03-01: numbered items count too

## Notes

- 2025-09-09: elsewhere
"""


def entry(*rules):
    return Entry(**{"from": "plan.md", "action": "split", "reason": "r", "sections": list(rules)})


def test_table_rows_make_one_record_each():
    rule = SectionRule(kind="decision", heading="^## Decisions register", unit="table-row",
                       columns={"title": "Decision", "date": "Date"})
    found = pieces(REGISTER, entry(rule))
    assert [p.fields["title"] for p in found] == ["Use open boundaries", "Freeze scope"]
    assert [p.lines for p in found] == [(7, 7), (8, 8)]
    assert found[0].fields["slug"] == "use-open-boundaries"
    assert found[0].text == "| D1 | 2025-01-10 | Use open boundaries |\n"


def test_table_rows_as_claims_with_alias_prefix():
    rule = SectionRule(kind="claim", heading="^## Decisions register", unit="table-row",
                       alias_prefix="reg ", columns={"alias": "id", "statement": "decision"})
    found = pieces(REGISTER, entry(rule))
    assert found[0].fields == {"alias": "reg D1", "statement": "Use open boundaries"}


def test_table_missing_column_is_error():
    rule = SectionRule(kind="decision", heading="^## Decisions register", unit="table-row",
                       columns={"title": "Outcome"})
    with pytest.raises(SplitError, match="no column 'outcome'"):
        pieces(REGISTER, entry(rule))


def test_list_items_make_one_record_each_with_continuations():
    rule = SectionRule(kind="decision", heading="^## Decisions$", unit="list-item",
                       item=r"(?P<date>\d{4}-\d{2}-\d{2}): (?P<title>.+)")
    found = pieces(BULLETS, entry(rule))
    assert [p.fields["slug"] for p in found] == ["use-open-boundaries", "freeze-scope",
                                                 "numbered-items-count-too"]
    assert found[0].lines == (5, 6) and "because" in found[0].text


def test_unit_validation():
    with pytest.raises(ValidationError, match="item"):
        SectionRule(kind="decision", heading="^## D", unit="list-item")
    with pytest.raises(ValidationError, match="columns must name"):
        SectionRule(kind="decision", heading="^## D", unit="table-row", columns={"date": "D"})
    with pytest.raises(ValidationError, match="table-row only"):
        SectionRule(kind="decision", heading="^(?P<title>x)", columns={"title": "T"})
    # default unit is heading, and still needs its groups
    with pytest.raises(ValidationError, match="must define"):
        SectionRule(kind="decision", heading="^## D")


def test_unit_rule_matching_no_row_is_error():
    rule = SectionRule(kind="decision", heading="^## Other$", unit="list-item",
                       item="(?P<title>.+)")
    with pytest.raises(SplitError, match="no list item"):
        pieces("# Plan\n\n## Other\n\nplain text\n", entry(rule))


# --- outline --full (A-04)

def test_outline_full_keeps_long_headings(messy, monkeypatch):
    long = "#### Amendment 1 to 2c, 2026-09-25: answering the reviewer's first pass, before results"
    _write(messy.root, "LONG.md", long + "\n")
    _commit(messy.root, "2025-03-10", "long heading")
    st.start(messy.root)
    assert long not in run(messy.root, monkeypatch, "outline", "LONG.md").output
    assert long in run(messy.root, monkeypatch, "outline", "LONG.md", "--full").output


# --- guide text (A-05 and rules)

def test_guide_states_the_rules():
    from maxwells_demon.resources import data_dir
    body = (data_dir() / "guides" / "adopt.md").read_text(encoding="utf-8")
    for w in ("commit", "status_map", "preregistration", "confirmatory",
              "one claim per", "pending", "results_seen: ask", "unit"):
        assert w.lower() in body.lower(), w
