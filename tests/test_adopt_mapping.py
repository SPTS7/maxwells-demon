import subprocess

import pytest
from hypothesis import given, settings, strategies as st
from pydantic import ValidationError
from ruamel.yaml import YAML

from maxwells_demon.adopt import AdoptError
from maxwells_demon.adopt.inventory import Item
from maxwells_demon.adopt.mapping import (DEST_FORBIDDEN, KEEP_FORBIDDEN, archive_path,
                                          batch_hash, batch_ids, problems, resolve,
                                          show_batch)
from maxwells_demon.model.adopt import Mapping
from messy_repo import mapping_yaml


def It(path: str, mode: str = "100644", size: int = 10) -> Item:
    return Item(path, mode, size, "0" * 40)


def _items(*paths: str) -> list[Item]:
    return [It(p) for p in paths]


def _m(batches: list[dict], **kw) -> Mapping:
    return Mapping(version=1, name="toy", batches=batches, **kw)


def _b(*entries: dict, id: str = "B1") -> dict:
    return {"id": id, "title": "t", "entries": list(entries)}


def _e(frm: str, action: str = "keep", **kw) -> dict:
    return {"from": frm, "action": action, "reason": kw.pop("reason", "r"), **kw}


STUDIES = dict(
    questions=[{"id": "Q-01", "question": "q"}],
    studies=[{"id": "S-001", "slug": "decay", "question": "Q-01", "why": "w"}])


def _probs(m: Mapping, items) -> list[str]:
    return problems(m, resolve(m, items), items)


def _ls_tree(root, commit) -> list[Item]:
    out = subprocess.run(["git", "ls-tree", "-r", "-z", "-l", commit], cwd=root,
                         capture_output=True, check=True).stdout.decode("utf-8")
    items = []
    for rec in out.split("\0"):
        if rec:
            meta, path = rec.split("\t", 1)
            mode, _, _, size = meta.split()
            items.append(It(path, mode, 0 if size == "-" else int(size)))
    return sorted(items, key=lambda i: i.path)


def test_constants():
    assert archive_path("docs/a b.md") == "archive/docs/a b.md"
    assert "literature/**" in KEEP_FORBIDDEN and "literature/**" in DEST_FORBIDDEN
    assert "archive/**" in KEEP_FORBIDDEN and "archive/**" in DEST_FORBIDDEN
    assert "papers/*/paper.yaml" in DEST_FORBIDDEN


def test_canonical_mapping_resolves_everything(messy):
    m = Mapping(**YAML(typ="safe").load(mapping_yaml(messy)))
    items = _ls_tree(messy.root, messy.base)
    res = resolve(m, items)
    assert res.unmapped == [] and res.unused == []
    assert problems(m, res, items) == []
    assert res.dest["LEDGER.md"] == "archive/LEDGER.md"
    assert res.dest["src/toymodel/sim.py"] == "src/toymodel/sim.py"
    assert res.dest["paper_x/figs/fig1.py"] == "papers/paper-x/figures/fig1.py"
    assert res.dest["docs/Notas de reunião/résumé final.md"] == \
        "archive/docs/Notas de reunião/résumé final.md"
    assert res.assigned["CLAUDE.md"][0] == "B3"
    assert batch_ids(m) == ["B0", "B1", "B2", "B3"]


def test_exact_entry_beats_earlier_glob():
    m = _m([_b(_e("docs/**", "archive"), _e("docs/a.md", "keep"))])
    res = resolve(m, _items("docs/a.md", "docs/b.md"))
    assert res.assigned["docs/a.md"][1].action == "keep"
    assert res.assigned["docs/b.md"][1].action == "archive"
    assert res.unused == []


def test_exact_entry_with_glob_characters_matches_literally():
    m = _m([_b(_e("data[1].csv", "archive"))])
    res = resolve(m, _items("data[1].csv"))
    assert res.unmapped == [] and res.dest["data[1].csv"] == "archive/data[1].csv"


def test_first_glob_wins():
    m = _m([_b(_e("docs/*.md", "archive")),
            _b(_e("docs/**", "move", to="notes/"), id="B2")])
    res = resolve(m, _items("docs/a.md", "docs/x/y.md"))
    assert res.assigned["docs/a.md"][0] == "B1"
    assert res.dest["docs/x/y.md"] == "notes/x/y.md"


def test_glob_move_keeps_relative_path():
    m = _m([_b(_e("docs/work/a/**", "move", to="studies/S-001-decay/notes/"))], **STUDIES)
    items = _items("docs/work/a/x/y.py", "docs/work/a/z.md")
    res = resolve(m, items)
    assert res.dest == {"docs/work/a/x/y.py": "studies/S-001-decay/notes/x/y.py",
                        "docs/work/a/z.md": "studies/S-001-decay/notes/z.md"}
    assert problems(m, res, items) == []


def test_exact_move_takes_to_as_given():
    m = _m([_b(_e("a.md", "move", to="notes/b.md"))])
    assert resolve(m, _items("a.md")).dest == {"a.md": "notes/b.md"}


def test_unmapped_listed():
    m = _m([_b(_e("a.md"))])
    res = resolve(m, _items("a.md", "z.md", "b/c.md"))
    assert res.unmapped == ["b/c.md", "z.md"]


def test_unused_entry_is_problem():
    m = _m([_b(_e("a.md"), _e("old/**", "archive"), _e("a.md", "archive"))])
    res = resolve(m, _items("a.md"))
    assert res.unused == [("B1", "old/**"), ("B1", "a.md")]
    probs = problems(m, res, _items("a.md"))
    assert any(p.startswith("B1: old/**: ") and "matches no file" in p for p in probs)
    assert sum(p.startswith("B1: a.md: ") for p in probs) == 1


@pytest.mark.parametrize("path", ["CLAUDE.md", ".claude/agents/verifier.md", "PLAN.md",
                                  "claims/C-0001.md", "literature/notes.md",
                                  "archive/old.md", ".agents/x.md"])
def test_keep_on_reserved_path_is_problem(path):
    probs = _probs(_m([_b(_e(path))]), _items(path))
    assert any(p.startswith(f"B1: {path}: ") and "keep" in p for p in probs), probs


@pytest.mark.parametrize("entries,items", [
    ([_e("a.md", "move", to="notes/x.md"), _e("b.md", "move", to="notes/x.md")],
     ["a.md", "b.md"]),
    ([_e("a.md", "move", to="Notes.md"), _e("b.md", "move", to="notes.md")],
     ["a.md", "b.md"]),
    ([_e("README.md"), _e("doc.md", "move", to="README.md")], ["README.md", "doc.md"]),
    ([_e("README.md"), _e("doc.md", "move", to="readme.md")], ["README.md", "doc.md"]),
    ([_e("plan.md", "move", to="plan.md")], ["plan.md"]),
    ([_e("INDEX.md", "archive")], ["INDEX.md"]),
    ([_e("h.md", "split", parts=[{"kind": "note", "to": "PLAN.md", "lines": [1, 2]}])],
     ["h.md"]),
    ([_e("h.md", "split", parts=[{"kind": "note", "to": "notes/a.md", "lines": [1, 2]}]),
      _e("a.md", "move", to="notes/A.md")], ["h.md", "a.md"]),
], ids=["same-to", "case", "kept-readme", "kept-readme-case", "demon-plan",
        "archive-index", "note-plan", "note-vs-move"])
def test_destination_collisions(entries, items):
    probs = _probs(_m([_b(*entries)]), _items(*items))
    assert probs and all(p.startswith("B1: ") for p in probs), probs
    assert any("collides" in p or "reserved" in p for p in probs), probs


def test_study_yaml_counts_as_demon_created():
    m = _m([_b(_e("s.yaml", "move", to="studies/S-001-decay/Study.yaml"))], **STUDIES)
    probs = _probs(m, _items("s.yaml"))
    assert any("collides" in p and "studies/S-001-decay/study.yaml" in p for p in probs)


def test_destination_outside_declared_study_folder():
    m = _m([_b(_e("a.md", "move", to="studies/S-002-other/notes/a.md"),
               _e("b.md", "move", to="studies/b.md"),
               _e("c.md", "move", to="studies/S-001-decay/notes/c.md"))], **STUDIES)
    probs = _probs(m, _items("a.md", "b.md", "c.md"))
    assert any(p.startswith("B1: a.md: ") and "declared study" in p for p in probs)
    assert any(p.startswith("B1: b.md: ") and "declared study" in p for p in probs)
    assert not any(p.startswith("B1: c.md: ") for p in probs)


def test_part_study_must_be_declared():
    m = _m([_b(_e("L.md", "split", parts=[{"kind": "prereg", "study": "S-009",
                                            "lines": [1, 3]}]))], **STUDIES)
    probs = _probs(m, _items("L.md"))
    assert any(p.startswith("B1: L.md: ") and "S-009" in p for p in probs)


@pytest.mark.parametrize("to", ["../x.md", "/abs/x.md", "notes/../../x.md", "C:/x.md",
                                "notes\\x.md"])
def test_destination_escaping_repo(to):
    try:
        m = _m([_b(_e("a.md", "move", to=to))])
    except ValidationError:
        return  # refused by the model already
    probs = _probs(m, _items("a.md"))
    assert any(p.startswith("B1: a.md: ") for p in probs), probs


@pytest.mark.parametrize("to", ["studies/S-001-decay/runs/r1/out.json",
                                "studies/S-001-decay/reviews/R-1.md",
                                "studies/S-001-decay/study.yaml", ".git/config",
                                ".demon/config.yaml", "decisions/D-0001-x.md",
                                "log/2025-01.md", "literature/refs.yaml",
                                "papers/p/paper.yaml", "papers/p/reviews/r.md",
                                ".claude/agents/a.md", "Claims/C-0001.md"])
def test_runs_and_reviews_folders_refused(to):
    m = _m([_b(_e("a.md", "move", to=to))], **STUDIES)
    probs = _probs(m, _items("a.md"))
    assert any(p.startswith("B1: a.md: ") and "may not" in p for p in probs), probs


def test_paper_folder_must_be_a_slug():
    m = _m([_b(_e("a.tex", "move", to="papers/Paper_X/main.tex"),
               _e("b.tex", "move", to="papers/b.tex"),
               _e("c.tex", "move", to="papers/paper-x/main.tex"))])
    probs = _probs(m, _items("a.tex", "b.tex", "c.tex"))
    assert any(p.startswith("B1: a.tex: ") and "papers/" in p for p in probs)
    assert any(p.startswith("B1: b.tex: ") and "papers/" in p for p in probs)
    assert not any(p.startswith("B1: c.tex: ") for p in probs)


def test_glob_move_needs_trailing_slash():
    m = _m([_b(_e("docs/**", "move", to="notes"))])
    probs = _probs(m, _items("docs/a.md"))
    assert any(p.startswith("B1: docs/**: ") and "end with /" in p for p in probs)


def test_split_on_glob_refused():
    m = _m([_b(_e("docs/*.md", "split", parts=[{"kind": "log", "month": "2025-01",
                                                  "lines": [1, 2]}]))])
    probs = _probs(m, _items("docs/a.md"))
    assert any(p.startswith("B1: docs/*.md: ") and "split" in p for p in probs)


def test_split_on_special_or_huge_file_refused():
    part = [{"kind": "log", "month": "2025-01", "lines": [1, 2]}]
    items = [It("link", "120000"), It("big.md", size=20_000_000)]
    m = _m([_b(_e("link", "split", parts=part), _e("big.md", "split", parts=part))])
    probs = _probs(m, items)
    assert any(p.startswith("B1: link: ") and "symlink" in p for p in probs)
    assert any(p.startswith("B1: big.md: ") and "20 MB" in p for p in probs)


def test_special_items_keep_only_or_archive_symlink():
    items = [It("link", "120000"), It("sub", "160000"), It("link2", "120000"),
             It("sub2", "160000")]
    m = _m([_b(_e("link", "move", to="x/link"), _e("sub", "archive"),
               _e("link2", "archive"), _e("sub2"))])
    probs = _probs(m, items)
    assert any(p.startswith("B1: link: ") and "symlink" in p for p in probs)
    assert any(p.startswith("B1: sub: ") and "submodule" in p for p in probs)
    assert not any(p.startswith(("B1: link2: ", "B1: sub2: ")) for p in probs)


def test_amendment_move_needs_name_and_results_seen():
    base = "studies/S-001-decay/amendments/"
    m = _m([_b(_e("a.md", "move", to=base + "first.md", results_seen=True),
               _e("b.md", "move", to=base + "A-01-2025-03-02.md"),
               _e("c.md", "move", to=base + "A-02-2025-03-04.md", results_seen=False))],
           **STUDIES)
    probs = _probs(m, _items("a.md", "b.md", "c.md"))
    assert any(p.startswith("B1: a.md: ") and "A-nn-YYYY-MM-DD.md" in p for p in probs)
    assert any(p.startswith("B1: b.md: ") and "results_seen" in p for p in probs)
    assert not any(p.startswith("B1: c.md: ") for p in probs)


def test_two_prereg_sources_for_one_study():
    m = _m([_b(_e("L.md", "split", parts=[{"kind": "prereg", "study": "S-001",
                                            "lines": [1, 3]}]),
               _e("p.md", "move", to="studies/S-001-decay/prereg.md"))], **STUDIES)
    probs = _probs(m, _items("L.md", "p.md"))
    assert any(p.startswith("B1: p.md: ") and "two prereg" in p for p in probs), probs


def test_preregistered_study_needs_a_prereg():
    decl = dict(STUDIES)
    decl["studies"] = [{**STUDIES["studies"][0], "status": "preregistered"}]
    m = _m([_b(_e("a.md"))], **decl)
    probs = _probs(m, _items("a.md"))
    assert any(p.startswith("B0: S-001: ") and "prereg" in p for p in probs)
    m2 = _m([_b(_e("p.md", "move", to="studies/S-001-decay/prereg.md"))], **decl)
    assert _probs(m2, _items("p.md")) == []
    for status in ("on-hold", "dropped"):
        decl["studies"] = [{**STUDIES["studies"][0], "status": status}]
        assert _probs(_m([_b(_e("a.md"))], **decl), _items("a.md")) == []


_KEYS = ["from", "action", "reason", "to"]


@settings(max_examples=40, deadline=None)
@given(order=st.permutations(_KEYS), reason=st.text(st.characters(exclude_categories=("Cc", "Cs", "Zl", "Zp")), min_size=1, max_size=20)
       .filter(lambda s: s.strip()), which=st.integers(0, 1))
def test_batch_hash_changes_with_any_edit_and_only_then(order, reason, which):
    def doc(entry_keys: list[str], reasons: list[str]) -> Mapping:
        entries = []
        for i, r in enumerate(reasons):
            full = {"from": f"f{i}.md", "action": "move", "reason": r, "to": f"n/{i}.md"}
            entries.append({k: full[k] for k in entry_keys})
        top = {"batches": [{"entries": entries, "title": "t", "id": "B1"}],
               "name": "toy", "version": 1}
        return Mapping(**YAML(typ="safe").load(_dump(top)))

    reasons = ["first", "second"]
    h = batch_hash(doc(_KEYS, reasons), "B1")
    assert batch_hash(doc(list(order), reasons), "B1") == h
    edited = list(reasons)
    edited[which] = reason
    changed = batch_hash(doc(list(order), edited), "B1")
    assert (changed == h) == (edited == reasons)
    assert batch_hash(doc(_KEYS, reasons), "B0") == batch_hash(doc(_KEYS, edited), "B0")


def _dump(data) -> str:
    import io
    buf = io.StringIO()
    YAML().dump(data, buf)
    return buf.getvalue()


def test_b0_hash_covers_studies_and_status_map():
    base = dict(STUDIES, status_map={"OK": "measured"})
    m = _m([_b(_e("a.md"))], **base)
    h0, h1 = batch_hash(m, "B0"), batch_hash(m, "B1")
    variants = [
        dict(base, status_map={"OK": "open"}),
        dict(base, studies=[{**STUDIES["studies"][0], "why": "other"}]),
        dict(base, questions=[{"id": "Q-01", "question": "other"}],),
    ]
    for v in variants:
        m2 = _m([_b(_e("a.md"))], **v)
        assert batch_hash(m2, "B0") != h0 and batch_hash(m2, "B1") == h1
    assert batch_hash(Mapping(version=1, name="other", batches=[_b(_e("a.md"))], **base),
                      "B0") != h0
    m3 = _m([_b(_e("a.md", reason="changed"))], **base)
    assert batch_hash(m3, "B0") == h0 and batch_hash(m3, "B1") != h1
    with pytest.raises(AdoptError):
        batch_hash(m, "B7")


def test_show_batch_capped_and_lists_problems():
    entries = [_e(f"d{i}/**", "archive", reason=f"old {i}") for i in range(100)]
    entries.append(_e("CLAUDE.md"))
    m = _m([_b(*entries)])
    items = [It(f"d{i}/x.md", size=5) for i in range(100)] + [It("CLAUDE.md")]
    res = resolve(m, items)
    out = show_batch(m, res, items, "B1")
    lines = out.splitlines()
    assert len(lines) <= 60
    assert "B1" in lines[0] and "t" in lines[0]
    assert any("archive" in x and "100 files" in x and "500 bytes" in x for x in lines)
    assert any(x.startswith("archive  d0/** -> archive/d0/**  (1 files)  — old 0")
               for x in lines), lines
    assert any(x.startswith("… ") and "more entries" in x for x in lines)
    assert any("B1: CLAUDE.md: " in x for x in lines)


def test_show_batch_split_and_b0():
    m = Mapping(**YAML(typ="safe").load("""
version: 1
name: toy
status_map: {DONE: measured}
questions: [{id: Q-01, question: How fast?}]
studies: [{id: S-001, slug: decay, question: Q-01, why: measured before}]
batches:
  - id: B1
    title: ledger
    entries:
      - from: L.md
        action: split
        reason: monolith
        sections:
          - {kind: claim, heading: '^### (?P<alias>\\S+) (?P<statement>.+)$'}
        parts:
          - {kind: prereg, study: S-001, lines: [1, 4]}
          - {kind: note, to: notes/a.md, lines: [5, 6]}
          - {kind: note, to: notes/b.md, lines: [7, 8]}
"""))
    items = _items("L.md")
    res = resolve(m, items)
    out = show_batch(m, res, items, "B1")
    assert "split  L.md -> archive/L.md  (1 files)  — monolith" in out
    assert "claim" in out and "^### " in out
    assert "note 2" in out and "prereg 1" in out
    b0 = show_batch(m, res, items, "B0")
    assert "Q-01" in b0 and "How fast?" in b0 and "S-001" in b0 and "decay" in b0
    assert "DONE" in b0 and "measured" in b0
    with pytest.raises(AdoptError):
        show_batch(m, res, items, "B9")


def test_exact_move_into_folder_takes_basename():
    m = _m([_b(_e("docs/a.md", "move", to="notes/"),
               _e("b.md", "move", to="notes/a.md"))])
    items = _items("docs/a.md", "b.md")
    res = resolve(m, items)
    assert res.dest["docs/a.md"] == "notes/a.md"
    probs = problems(m, res, items)
    assert any(p.startswith("B1: b.md: ") and "collides" in p for p in probs), probs


def test_users_params_yaml_may_move_into_its_study():
    m = _m([_b(_e("p.yaml", "move", to="studies/S-001-decay/params.yaml"))], **STUDIES)
    assert _probs(m, _items("p.yaml")) == []


@pytest.mark.parametrize("path", ["papers/p/paper.yaml", "papers/p/reviews/r.md",
                                  "papers/Bad_Slug/main.tex", "papers/x.tex"])
def test_kept_papers_paths_checked(path):
    probs = _probs(_m([_b(_e(path))]), _items(path))
    assert any(p.startswith(f"B1: {path}: ") for p in probs), probs
    assert _probs(_m([_b(_e("papers/good/main.tex"))]), _items("papers/good/main.tex")) == []


def test_split_prereg_part_collides_with_moved_file_case_folded():
    m = _m([_b(_e("L.md", "split", parts=[{"kind": "prereg", "study": "S-001",
                                            "lines": [1, 3]}]),
               _e("x.md", "move", to="studies/S-001-decay/Prereg.md"))], **STUDIES)
    probs = _probs(m, _items("L.md", "x.md"))
    assert any(p.startswith("B1: x.md: ") and "collides" in p and "prereg.md" in p
               for p in probs), probs


def test_split_amendment_part_collides_with_moved_amendment_number():
    m = _m([_b(_e("L.md", "split", parts=[{"kind": "amendment", "study": "S-001",
                                            "results_seen": True, "lines": [1, 3]}]),
               _e("a.md", "move", to="studies/S-001-decay/amendments/A-01-2025-03-02.md",
                  results_seen=True))], **STUDIES)
    probs = _probs(m, _items("L.md", "a.md"))
    assert any(p.startswith("B1: a.md: ") and "A-01" in p for p in probs), probs


def test_note_part_into_amendments_checked_like_a_move():
    m = _m([_b(_e("L.md", "split", parts=[
        {"kind": "note", "to": "studies/S-001-decay/amendments/first.md", "lines": [1, 3]}]))],
        **STUDIES)
    probs = _probs(m, _items("L.md"))
    assert any(p.startswith("B1: L.md: ") and "A-nn-YYYY-MM-DD.md" in p for p in probs)


def test_studies_folder_check_is_case_folded():
    m = _m([_b(_e("a.md", "move", to="Studies/S-002-other/a.md"),
               _e("b.md", "move", to="STUDIES/s-001-DECAY/notes/b.md"))], **STUDIES)
    probs = _probs(m, _items("a.md", "b.md"))
    assert any(p.startswith("B1: a.md: ") and "declared study" in p for p in probs), probs


def test_nested_amendment_path_is_problem():
    m = _m([_b(_e("a.md", "move", to="studies/S-001-decay/amendments/x/A-01-2025-03-02.md",
                  results_seen=True))], **STUDIES)
    probs = _probs(m, _items("a.md"))
    assert any(p.startswith("B1: a.md: ") and "amendments/" in p for p in probs), probs
