import subprocess

import pytest
from pydantic import ValidationError
from ruamel.yaml import YAML

from maxwells_demon import new
from maxwells_demon.adopt import (ADOPT_DIR, BRANCH, PLAN_BATCH, AdoptError, load_adopt_state,
                                  load_mapping, save_adopt_state)
from maxwells_demon.model.adopt import (SLUG, AdoptState, Entry, Mapping, Part, SectionRule,
                                        StudyDecl)
from maxwells_demon.model.config import DemonConfig
from maxwells_demon.model.study import StudyMeta
from maxwells_demon.scaffold import new_config, template_files
from messy_repo import mapping_yaml


def _load(text: str) -> dict:
    return YAML(typ="safe").load(text)


def _errors(exc: ValidationError) -> str:
    return "\n".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())


def _entry(**kw) -> dict:
    return {"from": "a.md", "action": "archive", "reason": "old", **kw}


def _mapping(**kw) -> dict:
    return {"version": 1, "name": "toy", **kw}


def test_constants():
    assert (ADOPT_DIR, BRANCH, PLAN_BATCH) == (".demon/adopt", "demon-adopt", "B0")
    assert SLUG == new.SLUG.pattern


def test_canonical_mapping_parses(messy):
    m = Mapping(**_load(mapping_yaml(messy)))
    assert [b.id for b in m.batches] == ["B1", "B2", "B3"]
    assert [s.id for s in m.studies] == ["S-001", "S-002"]
    assert m.status_map == {"CONFIRMED": "measured", "REFUTED": "refuted", "OPEN": "open"}
    ledger = m.batches[0].entries[0]
    assert ledger.from_ == "LEDGER.md" and ledger.action == "split"
    prereg, amend = ledger.parts
    assert (prereg.kind, prereg.study) == ("prereg", "S-001")
    assert (amend.kind, amend.results_seen) == ("amendment", True)
    lines = (messy.root / "LEDGER.md").read_text(encoding="utf-8").split("\n")
    assert lines[prereg.lines[0] - 1].startswith("### 2a. PR-1")
    assert lines[amend.lines[0] - 1].startswith("### 2a-A1.")
    assert prereg.lines[1] < amend.lines[0]
    assert "alpha = 1.50 +/- 0.05" in "\n".join(lines[prereg.lines[0] - 1:prereg.lines[1]])
    assert ledger.sections[0].alias_prefix == "ledger "
    froms = [e.from_ for b in m.batches for e in b.entries]
    assert "docs/Notas de reunião/**" in froms


def test_unknown_key_rejected():
    with pytest.raises(ValidationError) as e:
        Entry(**{"from": "a.md", "action": "archive", "resaon": "x"})
    assert "resaon" in _errors(e.value)
    with pytest.raises(ValidationError) as e:
        Part(kind="note", lines=(1, 2), to="notes/a.md", sutdy="S-001")
    assert "sutdy" in _errors(e.value)


def test_part_fields_by_kind():
    Part(kind="claim", lines=(1, 1), alias="4.1", statement="s")
    Part(kind="log", lines=(1, 3), month="2025-01")
    with pytest.raises(ValidationError, match="decision does not take 'study'"):
        Part(kind="decision", lines=(1, 2), slug="x", study="S-001")
    with pytest.raises(ValidationError, match="claim needs statement"):
        Part(kind="claim", lines=(1, 2), alias="4.1")
    with pytest.raises(ValidationError, match="log month"):
        Part(kind="log", lines=(1, 2), month="2025-1")
    for bad in [(0, 2), (3, 2)]:
        with pytest.raises(ValidationError, match="lines"):
            Part(kind="note", lines=bad, to="a.md")


def test_amendment_part_needs_results_seen():
    with pytest.raises(ValidationError, match="amendment needs results_seen"):
        Part(kind="amendment", lines=(1, 4), study="S-001")
    p = Part(kind="amendment", lines=(1, 4), study="S-001", results_seen=False)
    assert p.results_seen is False


def test_move_needs_to_and_archive_forbids_it():
    with pytest.raises(ValidationError, match="move needs to"):
        Entry(**_entry(action="move"))
    with pytest.raises(ValidationError, match="archive does not take to"):
        Entry(**_entry(to="x.md"))
    with pytest.raises(ValidationError, match="keep does not take results_seen"):
        Entry(**_entry(action="keep", results_seen=True))
    with pytest.raises(ValidationError, match="reason"):
        Entry(**_entry(reason="  "))
    e = Entry(**_entry(action="move", to="studies/S-001-x/notes/", results_seen=False))
    assert e.to == "studies/S-001-x/notes/"


def test_split_needs_parts_or_sections():
    with pytest.raises(ValidationError, match="split needs parts or sections"):
        Entry(**_entry(action="split"))
    with pytest.raises(ValidationError, match="archive does not take parts"):
        Entry(**_entry(parts=[{"kind": "note", "lines": [1, 2], "to": "a.md"}]))
    Entry(**_entry(action="split", sections=[{"kind": "log", "heading": r"^## (?P<date>.+)"}]))


def test_section_rule_missing_group_rejected():
    with pytest.raises(ValidationError, match="statement"):
        SectionRule(kind="claim", heading=r"^### (?P<alias>\d+) .+$")
    with pytest.raises(ValidationError, match="title"):
        SectionRule(kind="decision", heading=r"^## (?P<date>\S+)")
    SectionRule(kind="decision", heading=r"^## (?P<title>.+)$")


def test_bad_regex_rejected():
    with pytest.raises(ValidationError, match="heading"):
        SectionRule(kind="log", heading=r"^## (?P<date>\d+")
    with pytest.raises(ValidationError, match="within"):
        SectionRule(kind="log", heading=r"^## (?P<date>\d+)", within="(")


def test_study_with_undeclared_question_rejected():
    study = {"id": "S-001", "slug": "decay", "question": "Q-02", "why": "w"}
    with pytest.raises(ValidationError, match="Q-02"):
        Mapping(**_mapping(questions=[{"id": "Q-01", "question": "q"}], studies=[study]))


def test_mapping_ids_unique_and_formats():
    q = {"id": "Q-01", "question": "q"}
    with pytest.raises(ValidationError, match="Q-01"):
        Mapping(**_mapping(questions=[q, q]))
    with pytest.raises(ValidationError):
        Mapping(**_mapping(batches=[{"id": "B0", "title": "t", "entries": []}]))
    b = {"id": "B1", "title": "t", "entries": []}
    with pytest.raises(ValidationError, match="B1"):
        Mapping(**_mapping(batches=[b, b]))
    with pytest.raises(ValidationError):
        Mapping(**_mapping(studies=[{"id": "S-001", "slug": "Bad_Slug", "question": "Q-01",
                                     "why": "w"}], questions=[q]))
    with pytest.raises(ValidationError):
        Mapping(**_mapping(version=2))


def test_status_map_refuses_literature():
    with pytest.raises(ValidationError, match="demon refs add"):
        Mapping(**_mapping(status_map={"CITED": "literature"}))


def _write_mapping(root, text):
    d = root / ".demon" / "adopt"
    d.mkdir(parents=True, exist_ok=True)
    (d / "mapping.yaml").write_text(text, encoding="utf-8")


def test_load_mapping_error_names_location(tmp_path):
    text = """version: 1
name: toy
batches:
  - id: B1
    title: one
    entries:
      - {from: a.md, action: archive, reason: old}
  - id: B2
    title: two
    entries:
      - {from: a.md, action: archive, reason: old}
      - {from: b.md, action: archive, reason: old}
      - {from: c.md, action: archive, reason: old}
      - from: L.md
        action: split
        reason: monolith
        parts:
          - {kind: amendment, study: S-001, lines: [1, 3]}
        resaon: typo
"""
    _write_mapping(tmp_path, text)
    with pytest.raises(AdoptError) as e:
        load_mapping(tmp_path)
    msg = str(e.value)
    assert msg.startswith(".demon/adopt/mapping.yaml")
    assert "batches[1].entries[3].parts[0]: amendment needs results_seen" in msg
    assert "batches[1].entries[3].resaon" in msg


def test_load_mapping_bad_yaml(tmp_path):
    _write_mapping(tmp_path, "version: 1\nname: [unclosed\n")
    with pytest.raises(AdoptError, match=r"^\.demon/adopt/mapping\.yaml"):
        load_mapping(tmp_path)
    _write_mapping(tmp_path, "- a\n- b\n")
    with pytest.raises(AdoptError, match=r"^\.demon/adopt/mapping\.yaml"):
        load_mapping(tmp_path)


def test_load_mapping_canonical(messy):
    _write_mapping(messy.root, mapping_yaml(messy))
    assert load_mapping(messy.root).name == "toy-walk"


def test_adopt_state_roundtrip(tmp_path):
    with pytest.raises(AdoptError, match="no import in progress; start one: demon adopt <path>"):
        load_adopt_state(tmp_path)
    st = AdoptState(base="abc", branch=BRANCH, from_branch="main")
    save_adopt_state(tmp_path, st)
    assert (tmp_path / ".demon" / "adopt" / "state.yaml").is_file()
    got = load_adopt_state(tmp_path)
    assert got == st and got.stage == "mapping" and got.approved == {}
    got.approved["B1"] = "h1"
    got.stage = "applied"
    save_adopt_state(tmp_path, got)
    assert load_adopt_state(tmp_path).approved == {"B1": "h1"}
    (tmp_path / ".demon/adopt/state.yaml").write_text("base: x\nbranch: y\nstgae: z\n",
                                                      encoding="utf-8")
    with pytest.raises(AdoptError, match="stgae"):
        load_adopt_state(tmp_path)


def test_adopt_state_accepts_project(project):
    save_adopt_state(project, AdoptState(base="b", branch=BRANCH))
    assert load_adopt_state(project).base == "b"


def test_old_study_yaml_and_config_load():
    s = StudyMeta(id="S-001", slug="x", question="Q-01", status="draft")
    assert s.imported is None
    assert DemonConfig(toolkit_version="0.1.0").layout == 0
    s = StudyMeta(id="S-001", slug="x", question="Q-01", status="on-hold",
                  imported={"path": "LEDGER.md", "commit": "abc",
                            "amendments": {"A-01": {"commit": "def", "path": "A1.md"}}})
    assert s.imported.amendments["A-01"].commit == "def"
    assert s.imported.amendments["A-01"].path == "A1.md"


def test_template_files_and_new_config(tmp_path, monkeypatch):
    for k in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{k}_NAME", "T")
        monkeypatch.setenv(f"GIT_{k}_EMAIL", "t@e.com")
    from maxwells_demon.scaffold import init_project
    root = tmp_path / "p"
    init_project(root, "p")
    files = template_files("p")
    assert set(files) == {"AGENTS.md", "CLAUDE.md", "STATE.md", "PLAN.md"}
    for name, text in files.items():
        # sync rewrites the managed block in AGENTS.md during init; the rest is verbatim.
        if name != "AGENTS.md":
            assert (root / name).read_text(encoding="utf-8") == text, name
        assert "{name}" not in text and "{block}" not in text and "{sections}" not in text
    cfg = new_config()
    assert cfg.setup == "pending" and cfg.toolkit_version


def _git(root, *args):
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                          encoding="utf-8", check=True).stdout


def test_messy_repo_shape(messy):
    root = messy.root
    log = _git(root, "log", "--format=%H %ad", "--date=short").split("\n")
    log = [line for line in log if line]
    assert len(log) == 5
    assert [line.split()[1] for line in log] == [
        "2025-03-09", "2025-03-02", "2025-02-03", "2025-01-14", "2025-01-10"]
    assert [line.split()[0] for line in log[:4]] == [
        messy.base, messy.c_amend, messy.c_results, messy.c_prereg]
    assert _git(root, "status", "--porcelain", "-uall") == ""
    at_prereg = _git(root, "show", f"{messy.c_prereg}:LEDGER.md")
    assert "alpha = 1.50 +/- 0.05" in at_prereg and "### 4.1" not in at_prereg
    assert "### 4.1 [CONFIRMED] Return exponent alpha = 1.52" in _git(
        root, "show", f"{messy.c_results}:LEDGER.md")
    tracked = _git(root, "-c", "core.quotepath=false", "ls-files").split("\n")
    assert "docs/Notas de reunião/résumé final.md" in tracked
    assert "paper_x/main.tex" in tracked and ".claude/agents/verifier.md" in tracked
    assert len((root / "CLAUDE.md").read_bytes()) >= 12_000
    assert "mcp__paperfinder__search" in (root / ".claude/agents/verifier.md").read_text(
        encoding="utf-8")
    for path in tracked:
        if path:
            text = (root / path).read_text(encoding="utf-8")
            assert "[@" not in text and "[C-" not in text, path


def test_from_alias_only():
    with pytest.raises(ValidationError, match="from"):
        Entry(from_="a.md", action="archive", reason="old")


@pytest.mark.parametrize("kw,needs", [
    ({"kind": "claim", "alias": " ", "statement": "s"}, "claim needs alias"),
    ({"kind": "claim", "alias": "4.1", "statement": ""}, "claim needs statement"),
    ({"kind": "prereg", "study": "  "}, "prereg needs study"),
    ({"kind": "note", "to": " "}, "note needs to"),
])
def test_blank_required_part_strings_are_missing(kw, needs):
    with pytest.raises(ValidationError, match=needs):
        Part(lines=(1, 2), **kw)


def test_blank_entry_strings_are_missing():
    with pytest.raises(ValidationError, match="move needs to"):
        Entry(**_entry(action="move", to="  "))
    with pytest.raises(ValidationError, match="from"):
        Entry(**_entry(**{"from": " "}))


def test_strict_types():
    for bad in ["yes", 1, "true"]:
        with pytest.raises(ValidationError):
            Part(kind="amendment", lines=(1, 2), study="S-001", results_seen=bad)
        with pytest.raises(ValidationError):
            Entry(**_entry(action="move", to="a/", results_seen=bad))
    for bad in [(True, 2), ("1", 2), (1.0, 2)]:
        with pytest.raises(ValidationError):
            Part(kind="note", lines=bad, to="a.md")
    assert Part(kind="note", lines=[1, 2], to="a.md").lines == (1, 2)


def test_section_rule_unknown_group_rejected():
    with pytest.raises(ValidationError, match="label"):
        SectionRule(kind="log", heading=r"^## (?P<date>\S+) (?P<label>.+)")
    with pytest.raises(ValidationError, match="alias"):
        SectionRule(kind="decision", heading=r"^## (?P<title>.+) (?P<alias>\d+)")


def test_month_and_slug_formats():
    for bad in ["2025-00", "2025-13", "2025-1"]:
        with pytest.raises(ValidationError, match="month"):
            Part(kind="log", lines=(1, 2), month=bad)
    Part(kind="log", lines=(1, 2), month="2025-12")
    with pytest.raises(ValidationError, match="slug"):
        Part(kind="decision", lines=(1, 2), slug="ok\n")
    with pytest.raises(ValidationError):
        StudyDecl(id="S-001", slug="ok\n", question="Q-01", why="w")


@pytest.mark.parametrize("path", ["/abs/a.md", "C:/x/a.md", "c:a.md", "docs\\a.md"])
def test_paths_must_be_relative_posix(path):
    with pytest.raises(ValidationError):
        Entry(**_entry(**{"from": path}))
    with pytest.raises(ValidationError):
        Entry(**_entry(action="move", to=path))
    with pytest.raises(ValidationError):
        Part(kind="note", lines=(1, 2), to=path)
