"""The four physics skills load and point at their helper scripts."""
import math

import pytest

from maxwells_demon.resources import load_skills

SKILLS = load_skills()
SCRIPTS = {
    "sanity-check": "scripts/units.py",
    "convergence": "scripts/richardson.py",
    "uncertainty": "scripts/bootstrap.py",
    "fitting": "scripts/powerlaw.py",
}


@pytest.mark.parametrize("name", sorted(SCRIPTS))
def test_skill_loads_and_names_script(name):
    assert name in SKILLS
    s = SKILLS[name]
    assert SCRIPTS[name] in s.files
    assert SCRIPTS[name] in s.files["SKILL.md"]


def test_uncertainty_names_blocking_script():
    s = SKILLS["uncertainty"]
    assert "scripts/blocking.py" in s.files and "scripts/blocking.py" in s.files["SKILL.md"]


def test_uncertainty_names_resampling_unit():
    assert "resampling unit" in SKILLS["uncertainty"].files["SKILL.md"]


@pytest.mark.parametrize("name", sorted(SCRIPTS))
def test_scripts_do_not_import_the_package(name):
    assert "maxwells_demon" not in SKILLS[name].files[SCRIPTS[name]]


@pytest.mark.parametrize("name, cap", [("sanity-check", 350), ("convergence", 800),
                                       ("uncertainty", 800), ("fitting", 450)])
def test_skill_task_cap(name, cap):
    assert math.ceil(len(SKILLS[name].files["SKILL.md"]) / 4) <= cap
