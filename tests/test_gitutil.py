import subprocess

import pytest

from maxwells_demon import gitutil
from maxwells_demon.gitutil import GitError


def _write(root, rel, text="x\n"):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def test_commit_with_trailers_found(project):
    root = project.root
    p = _write(root, "a.txt")
    h = gitutil.commit(root, [p], "lock", {"Demon-Lock": "S-001"})
    assert h == gitutil.head(root)
    assert gitutil.commits_with_trailer(root, "Demon-Lock", "S-001") == [h]
    assert gitutil.commits_with_trailer(root, "Demon-Lock", "S-0011") == []


def test_commit_with_repeated_trailer(project):
    root = project.root
    p = _write(root, "a.txt")
    h = gitutil.commit(root, [p], "lock", {"Demon-Lock": ["S-001", "S-001/A-01"],
                                           "Demon-Role": "pi"})
    assert gitutil.commits_with_trailer(root, "Demon-Lock", "S-001") == [h]
    assert gitutil.commits_with_trailer(root, "Demon-Lock", "S-001/A-01") == [h]
    msg = gitutil.git(root, "log", "-1", "--format=%B")
    assert msg.count("Demon-Lock:") == 2
    with pytest.raises(GitError):
        gitutil.commit(root, [], "m", {"Demon-Lock": ["ok", "bad\nEvil: x"]}, allow_empty=True)
    with pytest.raises(GitError):
        gitutil.commit(root, [], "m", {"Demon-Lock": []}, allow_empty=True)


def test_is_ancestor_order(project):
    root = project.root
    a = gitutil.head(root)
    b = gitutil.commit(root, [_write(root, "a.txt")], "b", {})
    assert gitutil.is_ancestor(root, a, b)
    assert not gitutil.is_ancestor(root, b, a)
    assert gitutil.is_ancestor(root, a, a)


def test_last_commit_touching(project):
    root = project.root
    p = _write(root, "a.txt")
    h = gitutil.commit(root, [p], "a", {})
    gitutil.commit(root, [_write(root, "b.txt")], "b", {})
    assert gitutil.last_commit_touching(root, p) == h
    assert gitutil.last_commit_touching(root, root / "nope.txt") is None


def test_is_clean_detects_untracked(project):
    root = project.root
    assert gitutil.is_clean(root)
    _write(root, "u.txt")
    assert not gitutil.is_clean(root)


def test_tracked_tree_excludes(project):
    root = project.root
    a = _write(root, "log/x.md")
    b = _write(root, "library/a.py")
    gitutil.commit(root, [a, b], "files", {})
    paths = [p for p, _ in gitutil.tracked_tree(root, ["log/*"])]
    assert "library/a.py" in paths
    assert "log/x.md" not in paths
    assert paths == sorted(paths)


def test_tracked_tree_double_star_prefix_matches_top_level(project):
    root = project.root
    files = [_write(root, "STATE.md"), _write(root, "d/n.md"), _write(root, "k.py")]
    gitutil.commit(root, files, "f", {})
    paths = [p for p, _ in gitutil.tracked_tree(root, ["**/*.md"])]
    assert "STATE.md" not in paths
    assert "d/n.md" not in paths
    assert "k.py" in paths


def test_commit_only_stages_given_paths(project):
    root = project.root
    a = _write(root, "a.txt")
    _write(root, "other.txt")
    subprocess.run(["git", "add", "other.txt"], cwd=root, check=True)
    gitutil.commit(root, [a], "only a", {})
    out = gitutil.git(root, "show", "--name-only", "--format=", "HEAD")
    assert out.split() == ["a.txt"]


def test_commit_empty_paths_allow_empty_and_staged_guard(project):
    root = project.root
    h = gitutil.commit(root, [], "approve", {"Demon-Approve": "S-001"}, allow_empty=True)
    assert gitutil.commits_with_trailer(root, "Demon-Approve", "S-001") == [h]
    _write(root, "s.txt")
    subprocess.run(["git", "add", "s.txt"], cwd=root, check=True)
    with pytest.raises(GitError):
        gitutil.commit(root, [], "approve2", {}, allow_empty=True)


@pytest.mark.parametrize("trailers", [
    {"Demon-Lock": "S-001\nEvil: x"},
    {"Demon\nX": "v"},
    {"Demon:Lock": "v"},
    {"Demon Lock": "v"},
])
def test_commit_rejects_bad_trailers(project, trailers):
    with pytest.raises(GitError):
        gitutil.commit(project.root, [], "m", trailers, allow_empty=True)


def test_git_error_and_user_name(project):
    with pytest.raises(GitError):
        gitutil.git(project.root, "nonsense-cmd")
    assert gitutil.user_name(project.root) == "Test"


def test_tracked_tree_matching_is_case_sensitive_everywhere(project, monkeypatch):
    import os
    root = project.root
    f = _write(root, "log/x.md")
    gitutil.commit(root, [f], "f", {})
    # Simulate a case-folding OS (Windows): fnmatch would normalise case.
    monkeypatch.setattr(os.path, "normcase", lambda s: s.lower())
    paths = [p for p, _ in gitutil.tracked_tree(root, ["LOG/*"])]
    assert "log/x.md" in paths


def test_glob_star_does_not_cross_slash():
    m = gitutil.glob_match
    assert m("studies/S-001-x/runs/R-1/metadata.json", "studies/*/runs/**")
    assert not m("studies/S-001-x/code/runs/x.py", "studies/*/runs/**")
    assert m("README.md", "**/*.md") and m("a/b/c.md", "**/*.md")
    assert not m("a/b.py", "**/*.md")
    assert m("log/2026/12.md", "log/**") and not m("logs/x", "log/**")
    assert m("studies/S-001-x/study.yaml", "studies/*/study.yaml")
    assert not m("studies/S-001-x/sub/study.yaml", "studies/*/study.yaml")
    assert not m("log/a/b", "log/*") and m("log/a", "log/*")
    assert m("a/x/y/b.txt", "a/**/b.txt") and m("a/b.txt", "a/**/b.txt")
    assert m("f1.txt", "f?.txt") and m("fa.txt", "f[a-c].txt") and not m("fd.txt", "f[!d].txt")


def test_tracked_tree_keeps_code_under_a_runs_folder(project):
    root = project.root
    code = _write(root, "studies/S-001-x/code/runs/x.py")
    out = _write(root, "studies/S-001-x/runs/R-1/metadata.json")
    gitutil.commit(root, [code, out], "f", {})
    paths = [p for p, _ in gitutil.tracked_tree(root, project.config.cache_exclude)]
    assert "studies/S-001-x/code/runs/x.py" in paths
    assert "studies/S-001-x/runs/R-1/metadata.json" not in paths
