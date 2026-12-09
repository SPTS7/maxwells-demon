import subprocess

import pytest

from maxwells_demon import gitutil
from maxwells_demon.adopt import BRANCH, AdoptError, load_adopt_state, load_mapping
from maxwells_demon.adopt import inventory as inv
from maxwells_demon.adopt import start as st
from maxwells_demon.adopt.inventory import Item


def _g(root, *a):
    return gitutil.git(root, *a)


def _commit_file(root, rel, text="x\n"):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")
    _g(root, "add", "-A")
    _g(root, "commit", "-q", "--no-verify", "-m", f"add {rel}")


def test_inventory_lists_every_tracked_file_with_size(messy):
    items = inv.inventory(messy.root, messy.base)
    paths = [i.path for i in items]
    assert paths == sorted(paths)
    tracked = [p for p in _g(messy.root, "ls-files", "-z").split("\0") if p]
    assert len(tracked) == len(paths)
    by = {i.path: i for i in items}
    assert by["README.md"].size == len((messy.root / "README.md").read_bytes())
    assert by["README.md"].mode == "100644" and len(by["README.md"].sha) == 40


def test_inventory_handles_spaces_and_non_ascii(messy):
    paths = [i.path for i in inv.inventory(messy.root, messy.base)]
    assert "docs/Notas de reunião/résumé final.md" in paths


def test_summary_flags_large_file_and_caps(messy):
    items = inv.inventory(messy.root, messy.base)
    text = inv.summary(items)
    assert text.splitlines()[0] == f"{len(items)} files, {sum(i.size for i in items)} bytes"
    assert not any("large" in line for line in text.splitlines())  # CLAUDE.md is ~13 KB
    big = items + [Item("data/big.bin", "100644", 150_000, "0" * 40)]
    t2 = inv.summary(big)
    assert any("data/big.bin" in line and "large: outline it, do not read it" in line
               for line in t2.splitlines())
    many = [Item(f"d{n:03d}/f.txt", "100644", 10, "0" * 40) for n in range(300)]
    t3 = inv.summary(many)
    assert "more; raise --depth or list a folder with git ls-files" in t3
    assert len(t3.splitlines()) <= 81


def test_symlink_is_special(messy):
    blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=messy.root,
                          input="target", capture_output=True, text=True,
                          check=True).stdout.strip()
    _g(messy.root, "update-index", "--add", "--cacheinfo", f"120000,{blob},link")
    _g(messy.root, "commit", "-q", "--no-verify", "-m", "link")
    items = {i.path: i for i in inv.inventory(messy.root, "HEAD")}
    assert items["link"].special == "symlink"
    assert items["README.md"].special is None
    lines = inv.summary(list(items.values())).splitlines()
    assert any("link" in line and "symlink" in line for line in lines)


def test_submodule_is_special():
    assert Item("sub", "160000", 0, "0" * 40).special == "submodule"


def test_start_creates_branch_state_and_one_commit(messy):
    proj = st.start(messy.root)
    assert _g(messy.root, "branch", "--show-current") == BRANCH
    state = load_adopt_state(proj)
    assert state.base == messy.base and state.branch == BRANCH and state.from_branch == "main"
    assert _g(messy.root, "rev-parse", "main") == messy.base
    assert _g(messy.root, "rev-parse", "HEAD~1") == messy.base
    files = _g(messy.root, "show", "--name-only", "--format=", "HEAD").splitlines()
    assert sorted(files) == [".demon/adopt/mapping.yaml", ".demon/adopt/state.yaml",
                             ".demon/config.yaml"]
    assert gitutil.commits_with_trailer(messy.root, "Demon-Adopt", "start") == [
        gitutil.head(messy.root)]
    assert _g(messy.root, "log", "-1", "--format=%s") == "adopt: start"
    assert proj.config.setup == "pending"
    assert gitutil.is_clean(messy.root)


def _refused(root, match):
    head, branches = gitutil.head(root), _g(root, "branch", "--list")
    with pytest.raises(AdoptError, match=match):
        st.start(root)
    assert gitutil.head(root) == head and _g(root, "branch", "--list") == branches
    assert not (root / ".demon" / "adopt").exists()


def test_start_refuses_dirty_tree(messy):
    (messy.root / "README.md").write_text("edit\n")
    _refused(messy.root, "clean")


def test_start_refuses_untracked_file(messy):
    (messy.root / "scratch.txt").write_text("x\n")
    _refused(messy.root, "scratch.txt")


def test_start_refuses_existing_demon_project(messy):
    _commit_file(messy.root, ".demon/config.yaml", "toolkit_version: '0'\n")
    head, branches = gitutil.head(messy.root), _g(messy.root, "branch", "--list")
    with pytest.raises(AdoptError, match=r"\.demon"):
        st.start(messy.root)
    assert gitutil.head(messy.root) == head and _g(messy.root, "branch", "--list") == branches


def test_start_refuses_non_repo(tmp_path):
    (tmp_path / "plain").mkdir()
    with pytest.raises(AdoptError, match="git"):
        st.start(tmp_path / "plain")


def test_start_refuses_subdirectory_of_repo(messy):
    with pytest.raises(AdoptError, match="root"):
        st.start(messy.root / "docs")


def test_start_refuses_repo_without_commit(tmp_path):
    subprocess.run(["git", "init", "-q", "-b", "main", str(tmp_path / "e")], check=True)
    with pytest.raises(AdoptError, match="commit"):
        st.start(tmp_path / "e")


def test_start_refuses_when_branch_exists(messy):
    _g(messy.root, "branch", BRANCH)
    _refused(messy.root, BRANCH)


def test_start_refuses_detached_head(messy):
    _g(messy.root, "checkout", "-q", "--detach")
    with pytest.raises(AdoptError, match="detached"):
        st.start(messy.root)
    assert _g(messy.root, "branch", "--list", BRANCH) == ""


def test_start_refuses_shallow_clone(messy, tmp_path):
    dst = tmp_path / "shallow"
    subprocess.run(["git", "clone", "-q", "--depth", "1", messy.root.as_uri(), str(dst)],
                   check=True, capture_output=True)
    with pytest.raises(AdoptError, match="shallow"):
        st.start(dst)


def test_start_refuses_without_identity(messy, monkeypatch, tmp_path):
    for v in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "none"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    with pytest.raises(AdoptError, match="user.name"):
        st.start(messy.root)


def test_failed_start_leaves_nothing_behind(messy, monkeypatch):
    def boom(*a, **k):
        raise gitutil.GitError("commit exploded")
    monkeypatch.setattr(st.gitutil, "commit", boom)
    head, branches = gitutil.head(messy.root), _g(messy.root, "branch", "--list")
    with pytest.raises(AdoptError, match="exploded"):
        st.start(messy.root)
    assert gitutil.head(messy.root) == head
    assert _g(messy.root, "branch", "--list") == branches
    assert _g(messy.root, "branch", "--show-current") == "main"
    assert not (messy.root / ".demon").exists()
    assert gitutil.is_clean(messy.root)


def test_template_parses_as_empty_mapping(messy):
    proj = st.start(messy.root)
    m = load_mapping(proj)
    assert m.name == messy.root.name and m.batches == [] and m.studies == []
    assert "{{" not in st.MAPPING_TEMPLATE.format(name="x")


def test_drift_lists_changed_added_untracked(messy):
    proj = st.start(messy.root)
    state = load_adopt_state(proj)
    assert inv.drift(proj, state) == []
    (messy.root / "README.md").write_text("changed\n")
    _commit_file(messy.root, "x.md")
    (messy.root / "y.txt").write_text("u\n")
    (messy.root / ".demon/adopt/mapping.yaml").write_text("# edited\n")
    assert sorted(inv.drift(proj, state)) == ["README.md", "x.md", "y.txt"]


def test_drift_lists_deleted_and_odd_names(messy):
    proj = st.start(messy.root)
    state = load_adopt_state(proj)
    (messy.root / "docs/Notas de reunião/résumé final.md").unlink()
    (messy.root / "new é.txt").write_text("u\n")
    assert sorted(inv.drift(proj, state)) == [
        "docs/Notas de reunião/résumé final.md", "new é.txt"]


@pytest.mark.parametrize("name", ["2024", "null", "#x", "[draft]", "a: b", "true", "it's \"q\""])
def test_awkward_folder_names_round_trip(tmp_path, monkeypatch, name):
    from messy_repo import build_messy_repo
    for k, v in (("NAME", "Test"), ("EMAIL", "test@example.com")):
        monkeypatch.setenv(f"GIT_AUTHOR_{k}", v)
        monkeypatch.setenv(f"GIT_COMMITTER_{k}", v)
    m = build_messy_repo(tmp_path / name)
    proj = st.start(m.root)
    assert load_mapping(proj).name == name


def test_template_does_not_offer_literature():
    assert "literature" not in st.MAPPING_TEMPLATE.splitlines()[4]


def test_porcelain_paths_keeps_non_utf8_names(messy):
    if not hasattr(__import__("os"), "fsencode"):
        pytest.skip()
    import os, sys
    if sys.platform == "win32":
        pytest.skip("non-UTF-8 names need a POSIX file system")
    bad = os.fsencode(str(messy.root)) + b"/bad\xff.txt"
    with open(bad, "wb") as f:
        f.write(b"x")
    paths = gitutil.porcelain_paths(messy.root)
    assert paths == [os.fsdecode(b"bad\xff.txt")]


def test_summary_lists_top_level_files(messy):
    items = inv.inventory(messy.root, messy.base)
    lines = inv.summary(items).splitlines()
    for name in ("LEDGER.md", "RESEARCH_PLAN.md", "HISTORY.md", "CLAUDE.md", "README.md"):
        size = next(i.size for i in items if i.path == name)
        assert f"{name}  {size} bytes" in lines, name
    assert not any(line.startswith("src/toymodel/sim.py") for line in lines)
    many = [Item(f"f{n:03d}.md", "100644", 10, "0" * 40) for n in range(300)]
    t = inv.summary(many).splitlines()
    assert len(t) <= 81 and any("more top-level files" in line for line in t)


def test_mapping_template_lists_study_status_and_mode():
    from typing import get_args
    from maxwells_demon.model.adopt import StudyDecl
    line = next(ln for ln in st.MAPPING_TEMPLATE.splitlines() if ln.startswith("studies:"))
    for field in ("status", "mode"):
        values = get_args(StudyDecl.model_fields[field].annotation)
        assert "|".join(values) in st.MAPPING_TEMPLATE, field
    assert "mode" in line
