"""Study, claim and review skills: shipped, and naming the commands they rely on."""
import pytest

from maxwells_demon.new import PREREG_HEADINGS
from maxwells_demon.resources import load_skills

SKILLS = load_skills()
NAMES = ["new-study", "preregister", "amend-prereg", "run-experiment",
         "close-study", "claim", "review"]

MENTIONS = {
    "new-study": ["demon new study", "claims/INDEX.md", "library/REGISTRY.md"],
    "preregister": ["demon lock", *(h.lower() for h in PREREG_HEADINGS)],
    "amend-prereg": ["--amendment", "--results-seen"],
    "run-experiment": ["DEMON_PARAMS", "DEMON_RUN_DIR", "--exploratory"],
    "close-study": ["demon study analysed", "demon study reviewed",
                    "demon study close", "demon approve"],
    "claim": ["demon new claim", "demon index", "supersedes"],
    "review": ["demon new review", "FATAL"],
}


def test_skills_shipped():
    assert set(NAMES) <= set(SKILLS)


@pytest.mark.parametrize("name", NAMES)
def test_required_mentions(name):
    body = SKILLS[name].body
    for m in MENTIONS[name]:
        # Prereg headings are matched case-insensitively; commands and names exactly.
        found = m in body.lower() if m in [h.lower() for h in PREREG_HEADINGS] else m in body
        assert found, f"{name}: {m}"


def test_amend_never_edits_prereg():
    assert "never edit" in SKILLS["amend-prereg"].body.lower()
