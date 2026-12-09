import pytest
from hypothesis import given, strategies as st
from pydantic import ValidationError

from maxwells_demon.frontmatter import read_md, write_md
from maxwells_demon.model.claim import Claim
from maxwells_demon.model.review import Review


def test_review_passed_with_fatal_rejected():
    with pytest.raises(ValidationError):
        Review(id="RV-001", target="S-001", level="L1", reviewer="x",
               reviewed_commit="abc", findings={"fatal": 1, "major": 0, "minor": 0, "nit": 0},
               result="passed")


def test_review_blocked_with_fatal_ok():
    r = Review(id="RV-001", target="S-001", level="L2", reviewer="x", reviewed_commit="abc",
               findings={"fatal": 1, "major": 0, "minor": 0, "nit": 0}, result="blocked")
    assert r.findings.fatal == 1


_f = st.floats(allow_nan=False, allow_infinity=False, width=64)
_txt = st.text(alphabet=st.characters(whitelist_categories=("L", "N")), min_size=1, max_size=12)


@given(statement=_txt,
       values=st.dictionaries(_txt, st.one_of(_f, st.lists(_f, max_size=4)), max_size=3),
       units=st.dictionaries(_txt, _txt, max_size=3),
       aliases=st.lists(_txt, max_size=3))
def test_claim_roundtrip(tmp_path_factory, statement, values, units, aliases):
    path = tmp_path_factory.mktemp("c") / "C-0001.md"
    c = Claim(id="C-0001", statement=statement, values=values, units=units, aliases=aliases)
    write_md(path, c.model_dump(mode="json"), "\nbody\n")
    meta, _ = read_md(path)
    assert Claim(**meta) == c
