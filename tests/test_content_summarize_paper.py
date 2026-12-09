"""The summarize-paper skill, adapted from an MIT-licensed skill, and its credit."""
import math
import tomllib
from pathlib import Path

from maxwells_demon.adapters import ADAPTERS, load_adapters
from maxwells_demon.model.mcp import McpConfig
from maxwells_demon.resources import load_skills

ROOT = Path(__file__).resolve().parents[1]
LIC = "LICENSE-academic-article-summarizer.txt"
SENTENCE = ("Adapted from academic-article-summarizer v0.0.8 by Fernando França (furansa), MIT licence, "
            "codeberg.org/furansa/agent-skills. Licence text: LICENSE-academic-article-summarizer.txt "
            "in this folder.")


def _skill():
    return load_skills()["summarize-paper"]


def test_skill_shipped_within_cap():
    assert math.ceil(len(_skill().files["SKILL.md"]) / 4) <= 500


def test_attribution_sentence_verbatim_in_body():
    assert _skill().body.rstrip().splitlines()[-1] == SENTENCE


def test_licence_file_ships_with_skill():
    text = _skill().files[LIC]
    assert "Permission is hereby granted" in text and "furansa" in text


def test_credit_survives_claude_adapter():
    load_adapters()
    r = ADAPTERS["claude-code"](None, {}, {"summarize-paper": _skill()}, McpConfig())
    assert "Fernando França" in r.files[".claude/skills/summarize-paper/SKILL.md"]
    assert f".claude/skills/summarize-paper/{LIC}" in r.files


def test_third_party_notice():
    text = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    for needle in ("academic-article-summarizer", "0.0.8", "https://codeberg.org/furansa/agent-skills",
                   "MIT", "Permission is hereby granted", "Copyright (c) 2026 furansa"):
        assert needle in text


def test_required_mentions():
    t = _skill().files["SKILL.md"]
    for needle in ("demon refs show", "demon new summary", "--abstract-only", "pdftotext", "read: full-text",
                   "empirical", "review", "theory", "numerical", "preprint", "600", "demon refs"):
        assert needle in t, needle


def test_never_invent_line():
    line = next(x for x in _skill().body.splitlines() if x.startswith("**Stop if**"))
    assert "never" in line


def test_pyproject_lists_notice():
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert "THIRD_PARTY_NOTICES.md" in data["project"]["license-files"]
