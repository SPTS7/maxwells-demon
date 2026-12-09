import pytest

from maxwells_demon import gitutil
from maxwells_demon.adopt import (MAPPING_FILE, STATE_FILE, AdoptError, approval,
                                  load_adopt_state, load_mapping, save_adopt_state)
from maxwells_demon.adopt import start as st
from maxwells_demon.adopt.mapping import batch_hash
from messy_repo import mapping_yaml


class Tty:
    def isatty(self):
        return True


class NoTty:
    def isatty(self):
        return False


def _g(root, *a):
    return gitutil.git(root, *a)


def _answer(text):
    return lambda prompt: text


@pytest.fixture
def imp(messy):
    proj = st.start(messy.root)
    (messy.root / MAPPING_FILE).write_text(mapping_yaml(messy), encoding="utf-8", newline="\n")
    return proj


def _yes(proj, batch):
    return approval.approve(proj, batch, stdin=Tty(), input_fn=_answer("yes"))


def _edit(messy, old, new):
    p = messy.root / MAPPING_FILE
    text = p.read_text(encoding="utf-8")
    assert old in text
    p.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")


def test_non_tty_refused_no_commit(imp):
    head = gitutil.head(imp.root)
    with pytest.raises(AdoptError, match="interactive terminal"):
        approval.approve(imp, "B1", stdin=NoTty(), input_fn=_answer("yes"))
    assert gitutil.head(imp.root) == head


def test_typed_no_aborts(imp, capsys):
    head = gitutil.head(imp.root)
    prompts = []

    def ask(p):
        prompts.append(p)
        return "no"

    with pytest.raises(AdoptError, match="not approved"):
        approval.approve(imp, "B1", stdin=Tty(), input_fn=ask)
    assert gitutil.head(imp.root) == head
    assert prompts == ["Approve B1? Type yes: "]
    assert "B1 monoliths" in capsys.readouterr().out
    assert approval.status(imp)["B1"] == "unapproved"


def test_approve_commits_hash_and_trailer(imp):
    sha = _yes(imp, "B1")
    assert sha == gitutil.head(imp.root)
    files = _g(imp.root, "show", "--name-only", "--format=", "HEAD").splitlines()
    assert sorted(files) == [MAPPING_FILE, STATE_FILE]
    msg = _g(imp.root, "log", "-1", "--format=%B")
    assert msg.splitlines()[0] == "adopt: approve B1"
    assert "Demon-Adopt: approved B1" in msg
    assert "B1" in load_adopt_state(imp).approved
    assert approval.status(imp) == {"B0": "unapproved", "B1": "approved",
                                    "B2": "unapproved", "B3": "unapproved"}


def test_batch_with_problems_cannot_be_approved(imp, messy):
    _edit(messy, "to: studies/S-001-decay/notes/\n", "to: STATE.md\n")
    head = gitutil.head(imp.root)
    with pytest.raises(AdoptError) as e:
        _yes(imp, "B2")
    assert "B2: " in str(e.value)
    assert gitutil.head(imp.root) == head


def test_edit_after_approval_is_stale(imp, messy):
    _yes(imp, "B1")
    _yes(imp, "B2")
    _edit(messy, "meeting notes; their decisions are in the plan",
          "meeting notes; decisions live in the plan")
    s = approval.status(imp)
    assert s["B2"] == "stale" and s["B1"] == "approved"


def test_editing_studies_makes_b0_stale_only(imp, messy):
    _yes(imp, "B0")
    _yes(imp, "B1")
    _edit(messy, "Only three sizes were run", "Just three sizes were run")
    s = approval.status(imp)
    assert s["B0"] == "stale" and s["B1"] == "approved"


def test_unknown_batch(imp):
    with pytest.raises(AdoptError, match="B9"):
        _yes(imp, "B9")


def test_forged_state_yaml_stays_unapproved(imp):
    state = load_adopt_state(imp)
    state.approved["B1"] = batch_hash(load_mapping(imp), "B1")
    save_adopt_state(imp, state)
    _g(imp.root, "add", "-A")
    _g(imp.root, "commit", "-q", "--no-verify", "-m", "forged")
    assert approval.status(imp)["B1"] == "unapproved"


def test_approval_of_vanished_batch_ignored(imp, messy):
    _yes(imp, "B3")
    p = messy.root / MAPPING_FILE
    p.write_text(p.read_text(encoding="utf-8").split("  - id: B3")[0],
                 encoding="utf-8", newline="\n")
    assert "B3" not in approval.status(imp)


def test_approve_one_batch_alone(imp):
    _yes(imp, "B2")
    assert approval.status(imp)["B2"] == "approved"


def test_unsigned_approval_unapproved_when_signatures_required(imp, monkeypatch):
    _yes(imp, "B1")
    assert approval.status(imp)["B1"] == "approved"
    imp.config.require_signed_approvals = True
    monkeypatch.setattr(gitutil, "signature_ok", lambda root, c: False)
    assert approval.status(imp)["B1"] == "unapproved"
    monkeypatch.setattr(gitutil, "signature_ok", lambda root, c: True)
    assert approval.status(imp)["B1"] == "approved"


def test_approve_signs_when_required(imp, monkeypatch):
    imp.config.require_signed_approvals = True
    seen = {}

    def fake_commit(root, paths, subject, trailers, **kw):
        seen.update(kw)
        return "0" * 40

    monkeypatch.setattr(gitutil, "commit", fake_commit)
    _yes(imp, "B1")
    assert seen["sign"] is True
