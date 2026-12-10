"""Roles carry physics triggers and failure rules; skills carry the procedures."""
import re

import pytest

from maxwells_demon.managed import render_block
from maxwells_demon.resources import data_dir, load_agents, load_skills

AGENTS = load_agents()
SKILLS = load_skills()
NEW_SKILLS = ("validate-code", "discrepancy", "derive")
PHYSICS_SKILLS = ("run-experiment", "sanity-check", "convergence", "uncertainty", "fitting",
                  "validate-code", "discrepancy", "derive")


def _all_shipped():
    yield "block", render_block([], None)
    for n, a in AGENTS.items():
        yield f"agent {n}", a.body
    for n, s in SKILLS.items():
        yield f"skill {n}", s.files["SKILL.md"]


@pytest.mark.parametrize("name", NEW_SKILLS)
def test_new_skill_shape(name):
    s = SKILLS[name]
    assert s.description.startswith("Use when")
    lines = s.body.strip().splitlines()
    assert lines[-1].startswith("Stop if")
    assert sum(ln.startswith("Stop if") for ln in lines) == 1
    steps = [int(m.group(1)) for ln in lines if (m := re.match(r"(\d+)\. ", ln))]
    assert steps and steps == list(range(1, len(steps) + 1))


def test_researcher_names_physics_skills():
    body = AGENTS["researcher"].body
    for s in PHYSICS_SKILLS:
        assert f"`{s}`" in body, s


@pytest.mark.parametrize("needle", ["crash", "same seeds", "--results-seen", "pilot",
                                    "stat ± syst", "known answer", "Ask:", "Stop at"])
def test_researcher_failure_and_sizing_rules(needle):
    assert needle in AGENTS["researcher"].body


def test_researcher_drafts_decision_options_only():
    """A subagent cannot get the user's words, so it never writes a decision's outcome."""
    body = AGENTS["researcher"].body
    assert "`record-decision`" in body and "options" in body


@pytest.mark.parametrize("needle", [
    "FATAL:", "MAJOR:", "MINOR:", "NIT:", "L2", "code", "`exact`", "derivation",
    "python -c", "inconclusive", "`convergence`", "`discrepancy`", "`sanity-check`",
    "checks.citation"])
def test_reviewer_rules(needle):
    assert needle in AGENTS["reviewer"].body


def test_prereg_checklist_lives_in_review_skill():
    """Its own file, so the reviewer never reads the skill's "if you are a subagent" steps."""
    text = SKILLS["review"].files["prereg-checklist.md"]
    for needle in ("resampling unit", "stopping", "basis", "tolerance", "falsifiable"):
        assert needle in text, needle
    assert "expected precision" not in AGENTS["reviewer"].body  # moved, not duplicated
    assert "expected precision" not in SKILLS["review"].body
    assert "review/prereg-checklist.md" in AGENTS["reviewer"].body


def test_prereg_checklist_allows_blocks_not_raw_samples():
    text = SKILLS["review"].files["prereg-checklist.md"]
    line = next(x for x in text.splitlines() if "resampling unit" in x)
    assert "blocking.py" in line and "plateau" in line and "burn-in" in line
    assert "Never raw correlated samples" in line


def test_reviewer_recomputes_in_one_place():
    body = AGENTS["reviewer"].body
    assert body.count("python -c") == 1 and body.lower().count("recompute") <= 2


def test_reviewer_return_uses_contract_fields():
    body = AGENTS["reviewer"].body
    assert "Under `Verdict:`" in body and "under `Done:`" in body
    assert "falsification criterion" in body and "excluded the alternative" not in body


@pytest.mark.parametrize("needle", ["Markdown", "LaTeX", "we find", "preliminary",
                                    "uncertainty", "`demon figure`", "[@<key>]"])
def test_writer_rules(needle):
    assert needle in AGENTS["writer"].body


def test_writer_names_maths_and_labels():
    body = AGENTS["writer"].body
    assert "`$…$`" in body and "{#eq:name}" in body and "@fig:name" in body
    assert "Markdown only" not in body


def test_derive_allows_dollar_maths():
    body = SKILLS["derive"].body
    assert "`$…$`" in body and "no LaTeX" not in body


def test_writer_open_or_refuted_claim_is_a_blocker():
    flat = " ".join(AGENTS["writer"].body.split())
    assert "`open` or `refuted` claim is not quotable" in flat and "blocker" in flat


def test_run_code_lives_in_repo_and_is_exported():
    for name in ("run-experiment", "export-paper"):
        flat = " ".join(SKILLS[name].body.split())
        assert "`library/`" in flat and "study folder" in flat, name
        assert "exported automatically" in flat, name


def test_block_keeps_new_hypothesis_and_full_text_rule():
    flat = " ".join(render_block([], None).split())
    assert "with a new hypothesis" in flat
    assert "full text only for what it lacks" in flat


def test_writer_owns_figures():
    assert "papers/*/figures/**" in AGENTS["writer"].may_edit


@pytest.mark.parametrize("needle", ["preprint", "disagree", "Return:"])
def test_librarian_rules(needle):
    assert needle in AGENTS["librarian"].body


def test_clerk_rules():
    body = AGENTS["clerk"].body
    assert "may edit" in body and "only from" in body


@pytest.mark.parametrize("needle", ["Ask:", "cheapest decisive", "pilot", "new study",
                                    "stopping point", "check"])
def test_block_strategy(needle):
    assert needle in render_block([], None)


@pytest.mark.parametrize("needle", ["scripts/blocking.py", "τ_int", "burn-in", "syst",
                                    "quadrature"])
def test_uncertainty_covers_autocorrelation_and_systematics(needle):
    assert needle in SKILLS["uncertainty"].body


def test_convergence_covers_finite_size():
    body = SKILLS["convergence"].body
    assert "L^(−ω)" in body and "five sizes" in body and "scripts/fss.py" in body


def test_preregister_sizes_from_pilot():
    assert "pilot" in SKILLS["preregister"].body


def test_setup_project_asks_for_benchmarks():
    assert "benchmark" in SKILLS["setup-project"].body


def test_validate_code_regression_test_in_tests():
    body = SKILLS["validate-code"].body
    for needle in ("known answer", "tests/", "seed", "conserv"):
        assert needle in body, needle


def test_discrepancy_order():
    body = SKILLS["discrepancy"].body
    order = ["z =", "Reproduce", "Units", "known answer", "Convergence", "Error bars", "regime",
             "physics"]
    pos = [body.index(w) for w in order]
    assert pos == sorted(pos)


def test_derive_checks_dimensions_and_limits():
    body = SKILLS["derive"].body
    for needle in ("`sanity-check`", "dimension", "limits", "assumptions", "derivation"):
        assert needle in body, needle


def test_subagent_skills_never_ask_the_user_directly():
    for name, s in SKILLS.items():
        assert "ask the user" not in s.body.lower(), name


def test_setup_role_drafts_and_returns_ask():
    body = AGENTS["setup"].body
    assert "Ask: approve these changes?" in body and "without committing" in body
    assert "Ask: approve these changes?" in SKILLS["setup-project"].body


@pytest.mark.parametrize("where", ["researcher", "close-study", "claim"])
def test_approve_line_returned_to_pi(where):
    body = AGENTS[where].body if where in AGENTS else SKILLS[where].body
    assert "demon approve" in body and "to the PI" in body


def test_no_latex_in_shipped_text():
    latex = re.compile(r"\\(frac|begin|sqrt|sum|int|alpha|tau|sigma|mathrm|left|right)\b|\$\$")
    for where, text in _all_shipped():
        assert not latex.search(re.sub(r"`[^`\n]*`", "", text)), where


def test_physics_scripts_named_exist():
    for name, s in SKILLS.items():
        for script in re.findall(r"scripts/[a-z_]+\.py", s.files["SKILL.md"]):
            assert (data_dir() / "skills" / name / script).is_file(), f"{name}: {script}"
