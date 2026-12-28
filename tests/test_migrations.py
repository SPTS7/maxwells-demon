import subprocess

import pytest

import maxwells_demon
from maxwells_demon import migrate, migrations
from maxwells_demon.checks import run_checks
from maxwells_demon.frontmatter import read_yaml, write_yaml
from maxwells_demon.managed import END, START, replace_block
from maxwells_demon.migrations import Delete, Migration, Move, Write
from maxwells_demon.migrations import m0001_agents_md_markers as m0001
from maxwells_demon.model.config import DemonConfig
from maxwells_demon.project import Project
from maxwells_demon.scaffold import new_config
from maxwells_demon.versioning import VersionError


def _git(root, *args):
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                          encoding="utf-8", check=True).stdout


def _head(root):
    return _git(root, "rev-parse", "HEAD").strip()


def _status(root):
    return _git(root, "status", "--porcelain", "-uall")


def _reload(project):
    return Project(project.root, DemonConfig(**read_yaml(project.root / ".demon/config.yaml")))


def _commit_all(root, msg):
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", msg)


def _set_layout(project, n):
    cfg = project.root / ".demon/config.yaml"
    text = cfg.read_text(encoding="utf-8")
    lines = [ln for ln in text.splitlines() if not ln.startswith("layout:")]
    lines.append(f"layout: {n}")
    cfg.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    _commit_all(project.root, f"test: layout {n}")
    return _reload(project)


@pytest.fixture
def old(project):
    """A project rewound to layout 0 with a committed notes/a.md."""
    (project.root / "notes").mkdir()
    (project.root / "notes" / "a.md").write_text("# a\n", encoding="utf-8", newline="\n")
    _commit_all(project.root, "test: add notes/a.md")
    return _set_layout(project, 0)


def _fake(monkeypatch, *ops_fns):
    """Install the shipped migrations plus fakes numbered from latest+1."""
    real = migrations.all_migrations()
    fakes = [Migration(len(real) + i + 1, f"fake {i + 1}", fn) for i, fn in enumerate(ops_fns)]
    monkeypatch.setattr(migrations, "all_migrations", lambda: real + fakes)
    return len(real) + len(fakes)


def _move_note(project):
    src = project.root / "notes" / "a.md"
    return [Move("notes/a.md", "log/a.md")] if src.exists() else []


def _yes(text):
    return True


def _no(text):
    return False


def test_shipped_migrations_numbered_from_one():
    ms = migrations.all_migrations()
    assert [m.number for m in ms] == list(range(1, len(ms) + 1))
    assert migrations.latest() == len(ms) >= 1
    assert ms[0].title == "AGENTS.md managed block"


# Release rule: every new migration bumps __version__. Add the new number here with the
# version that first ships it.
INTRODUCED_IN = {1: "0.1.0", 2: "0.6.0"}


def test_each_migration_ships_with_a_version():
    from maxwells_demon.versioning import parse
    assert set(INTRODUCED_IN) == set(range(1, migrations.latest() + 1))
    versions = [parse(INTRODUCED_IN[n]) for n in sorted(INTRODUCED_IN)]
    assert versions == sorted(versions)
    assert parse(maxwells_demon.__version__) >= versions[-1]


def test_non_contiguous_numbers_refused(monkeypatch):
    m = Migration(2, "x", lambda p: [])
    monkeypatch.setattr(migrations, "_registry", {2: m})
    monkeypatch.setattr(migrations, "_import_all", lambda: None)
    with pytest.raises(RuntimeError):
        migrations.all_migrations()


def test_new_project_records_latest_layout(project):
    assert new_config().layout == migrations.latest()
    assert project.config.layout == migrations.latest()
    assert f"layout: {migrations.latest()}" in (
        project.root / ".demon/config.yaml").read_text(encoding="utf-8")


def test_move_uses_git_mv_and_history_follows(old, monkeypatch):
    _fake(monkeypatch, _move_note)
    created = _git(old.root, "log", "-1", "--format=%H", "--", "notes/a.md").strip()
    h = migrate.run(old, confirm=_yes)
    assert h is not None
    assert not (old.root / "notes" / "a.md").exists()
    assert (old.root / "log" / "a.md").read_text(encoding="utf-8") == "# a\n"
    follow = _git(old.root, "log", "--follow", "--format=%H", "--", "log/a.md").split()
    assert created in follow
    assert _status(old.root) == ""


def test_commit_has_trailer_and_bumps_layout_and_version(old, monkeypatch):
    n = _fake(monkeypatch, _move_note)
    monkeypatch.setattr(maxwells_demon, "__version__", "9.9.9")
    h = migrate.run(old, confirm=_yes)
    msg = _git(old.root, "log", "-1", "--format=%B", h)
    assert msg.startswith(f"chore: demon migrate layout 0 -> {n}")
    assert f"Demon-Migrate: {n}" in msg
    cfg = _reload(old).config
    assert cfg.layout == n and cfg.toolkit_version == "9.9.9"
    assert _status(old.root) == ""


def test_plan_shown_before_commit_and_decline_rolls_back(old, monkeypatch):
    _fake(monkeypatch, _move_note)
    head, cfg = _head(old.root), (old.root / ".demon/config.yaml").read_bytes()
    seen = []

    def confirm(text):
        seen.append(text)
        assert (old.root / "log" / "a.md").exists()  # applied in the tree, not committed
        return False

    assert migrate.run(old, confirm=confirm) is None
    assert "mv notes/a.md -> log/a.md" in seen[0]
    assert seen[0].startswith("layout 0 -> ")
    assert _head(old.root) == head and _status(old.root) == ""
    assert (old.root / ".demon/config.yaml").read_bytes() == cfg
    assert (old.root / "notes" / "a.md").exists()


def test_dry_run_changes_nothing_and_fills_last_plan(old, monkeypatch):
    _fake(monkeypatch, _move_note)
    head = _head(old.root)
    called = []
    assert migrate.run(old, dry_run=True, confirm=lambda t: called.append(t)) is None
    assert called == []
    assert "mv notes/a.md -> log/a.md" in migrate.last_plan
    assert "0001 AGENTS.md managed block" in migrate.last_plan
    assert _head(old.root) == head and _status(old.root) == ""


@pytest.mark.parametrize("case", ["missing_source", "existing_destination"])
def test_missing_source_and_existing_destination_stop_cleanly(old, monkeypatch, case):
    # make migration 0001 do something in the tree first
    agents = old.root / "AGENTS.md"
    agents.write_text("# proj\n\nOld text.\n", encoding="utf-8", newline="\n")
    _commit_all(old.root, "test: plan-1 AGENTS.md")
    if case == "missing_source":
        _git(old.root, "mv", "notes/a.md", "notes/b.md")
        _commit_all(old.root, "test: user moved it")
        fn = lambda p: [Move("notes/a.md", "log/a.md")]  # noqa: E731
        path = "notes/a.md"
    else:
        (old.root / "log" / "a.md").write_text("mine\n", encoding="utf-8", newline="\n")
        _commit_all(old.root, "test: destination exists")
        fn = _move_note
        path = "log/a.md"
    n = _fake(monkeypatch, fn)
    head, cfg = _head(old.root), (old.root / ".demon/config.yaml").read_bytes()
    before = agents.read_bytes()
    with pytest.raises(migrate.MigrateError) as e:
        migrate.run(old, confirm=_yes)
    assert f"migration {n:04d}" in str(e.value) and path in str(e.value)
    assert _head(old.root) == head and _status(old.root) == ""
    assert (old.root / ".demon/config.yaml").read_bytes() == cfg
    assert agents.read_bytes() == before


def test_dirty_tree_refused(old, monkeypatch):
    _fake(monkeypatch, _move_note)
    (old.root / "scratch.txt").write_text("x", encoding="utf-8")
    with pytest.raises(migrate.MigrateError) as e:
        migrate.run(old, confirm=_yes)
    assert "scratch.txt" in str(e.value)
    assert (old.root / "notes" / "a.md").exists()


def test_nothing_pending_is_noop(project):
    head = _head(project.root)
    assert migrate.pending(project) == []
    assert migrate.run(project, confirm=lambda t: pytest.fail("asked")) is None
    assert _head(project.root) == head and _status(project.root) == ""


def test_older_demon_refused(old, monkeypatch):
    monkeypatch.setattr(maxwells_demon, "__version__", "0.0.1")
    with pytest.raises(VersionError):
        migrate.run(old, confirm=_yes)


def test_layout_newer_than_demon_refused(project):
    p = _set_layout(project, migrations.latest() + 5)
    with pytest.raises(VersionError) as e:
        migrate.run(p, confirm=_yes)
    assert "newer than this demon knows" in str(e.value)
    assert "uv tool upgrade maxwells-demon" in str(e.value)


def test_second_run_is_noop(old, monkeypatch):
    _fake(monkeypatch, _move_note)
    assert migrate.run(old, confirm=_yes) is not None
    head = _head(old.root)
    assert migrate.run(_reload(old), confirm=lambda t: pytest.fail("asked")) is None
    assert _head(old.root) == head


@pytest.mark.parametrize("op", [Write("../x", "x"), Write("/abs/x", "x"),
                                Move("notes/a.md", "../y.md"), Delete("notes/../../z")])
def test_escape_path_refused(old, monkeypatch, op):
    n = _fake(monkeypatch, lambda p: [op])
    head = _head(old.root)
    with pytest.raises(migrate.MigrateError) as e:
        migrate.run(old, confirm=_yes)
    assert f"migration {n:04d}" in str(e.value)
    assert _head(old.root) == head and _status(old.root) == ""
    assert not (old.root.parent / "x").exists()


def test_write_over_ignored_file_refused(old, monkeypatch):
    ign = old.root / ".demon" / "cache" / "keep.txt"
    ign.parent.mkdir(parents=True, exist_ok=True)
    ign.write_text("user data\n", encoding="utf-8")
    assert _status(old.root) == ""  # ignored
    _fake(monkeypatch, lambda p: [Write(".demon/cache/keep.txt", "new\n")])
    with pytest.raises(migrate.MigrateError) as e:
        migrate.run(old, confirm=_yes)
    assert ".demon/cache/keep.txt" in str(e.value)
    assert ign.read_text(encoding="utf-8") == "user data\n"


def _ignored(old, name="keep.txt"):
    ign = old.root / ".demon" / "cache" / name
    ign.parent.mkdir(parents=True, exist_ok=True)
    ign.write_text("user data\n", encoding="utf-8")
    assert _status(old.root) == ""  # ignored
    return ign


def test_failure_restores_ignored_file_moved_to_unignored_place(old, monkeypatch):
    ign = _ignored(old)
    _fake(monkeypatch, lambda p: [Move(".demon/cache/keep.txt", "notes/keep.txt"),
                                  Delete("does/not/exist")])
    with pytest.raises(migrate.MigrateError) as e:
        migrate.run(old, confirm=_yes)
    assert "does/not/exist" in str(e.value)
    assert ign.read_text(encoding="utf-8") == "user data\n"
    assert not (old.root / "notes" / "keep.txt").exists()
    assert _status(old.root) == ""


def test_decline_restores_ignored_file_moved_to_unignored_place(old, monkeypatch):
    ign = _ignored(old)
    _fake(monkeypatch, lambda p: [Move(".demon/cache/keep.txt", "notes/keep.txt")]
          if (p.root / ".demon/cache/keep.txt").exists() else [])
    assert migrate.run(old, confirm=_no) is None
    assert ign.read_text(encoding="utf-8") == "user data\n"
    assert _status(old.root) == ""


def test_failure_removes_new_ignored_write(old, monkeypatch):
    _fake(monkeypatch, lambda p: [Write(".demon/cache/new.txt", "x\n"),
                                  Delete("does/not/exist")])
    with pytest.raises(migrate.MigrateError):
        migrate.run(old, confirm=_yes)
    assert not (old.root / ".demon" / "cache" / "new.txt").exists()


def test_undo_failure_is_reported(old, monkeypatch):
    ign = _ignored(old)
    _fake(monkeypatch, lambda p: [Move(".demon/cache/keep.txt", "notes/keep.txt"),
                                  Delete("does/not/exist")])
    real = migrate.os.rename
    calls = []

    def rename(a, b):
        calls.append((a, b))
        if len(calls) > 1:  # the undo
            raise OSError("disk says no")
        return real(a, b)

    monkeypatch.setattr(migrate.os, "rename", rename)
    with pytest.raises(migrate.MigrateError) as e:
        migrate.run(old, confirm=_yes)
    assert "disk says no" in str(e.value)
    assert ".demon/cache/keep.txt" in str(e.value) and "notes/keep.txt" in str(e.value)
    assert not ign.exists()
    # not cleaned away: the user's file is still where the move left it
    assert (old.root / "notes" / "keep.txt").read_text(encoding="utf-8") == "user data\n"


def test_failure_restores_moved_ignored_file(old, monkeypatch):
    ign = old.root / ".demon" / "cache" / "keep.txt"
    ign.parent.mkdir(parents=True, exist_ok=True)
    ign.write_text("user data\n", encoding="utf-8")
    _fake(monkeypatch,
          lambda p: [Move(".demon/cache/keep.txt", ".demon/cache/moved.txt"),
                     Delete("does/not/exist")])
    with pytest.raises(migrate.MigrateError):
        migrate.run(old, confirm=_yes)
    assert ign.read_text(encoding="utf-8") == "user data\n"
    assert not (old.root / ".demon" / "cache" / "moved.txt").exists()


def test_delete_and_write(old, monkeypatch):
    _fake(monkeypatch, lambda p: [] if not (p.root / "notes/a.md").exists()
          else [Delete("notes/a.md"), Write("new/b.md", "b\r\nc\n")])
    migrate.run(old, confirm=_yes)
    assert not (old.root / "notes" / "a.md").exists()
    assert (old.root / "new" / "b.md").read_bytes() == b"b\nc\n"
    assert _status(old.root) == ""
    assert "rm notes/a.md" in migrate.last_plan and "write new/b.md" in migrate.last_plan


def test_plan_exception_rolls_back(old, monkeypatch):
    def boom(p):
        raise ValueError("kaputt")
    agents = old.root / "AGENTS.md"
    agents.write_text("# proj\n\nOld.\n", encoding="utf-8", newline="\n")
    _commit_all(old.root, "test: old agents")
    _fake(monkeypatch, boom)
    head = _head(old.root)
    with pytest.raises(migrate.MigrateError) as e:
        migrate.run(old, confirm=_yes)
    assert "kaputt" in str(e.value)
    assert _head(old.root) == head and _status(old.root) == ""
    assert agents.read_text(encoding="utf-8") == "# proj\n\nOld.\n"


def test_m0001_wraps_plan1_agents_md(old):
    (old.root / "AGENTS.md").write_text("# p\n\nPlaceholder text.\n", encoding="utf-8",
                                        newline="\n")
    ops = m0001.plan(old)
    assert ops == [Write("AGENTS.md", ops[0].text)]
    text = ops[0].text
    assert text.startswith("# p\n\n")
    assert text.count(START) == 1 and text.count(END) == 1
    assert text.index(START) < text.index(END) < text.index("## This project")
    assert text.index("## This project") < text.index("Placeholder text.")
    assert replace_block(text, "BLOCK").count("BLOCK") == 1


def test_m0001_heading_fallback_and_stray_markers(old):
    (old.root / "AGENTS.md").write_text(
        f"Some notes.\n{END}\n## This project\n\nMore.\n{START}\n", encoding="utf-8",
        newline="\n")
    text = m0001.plan(old)[0].text
    assert text.startswith(f"# {old.root.name}\n\n{START}\n{END}\n\n## This project\n\n")
    assert text.count(START) == 1 and text.count(END) == 1
    assert text.count("## This project") == 1
    assert "Some notes." in text and "More." in text


def test_m0001_noop_when_markers_present(project):
    assert m0001.plan(project) == []
    (project.root / "AGENTS.md").unlink()
    assert m0001.plan(project) == []


def test_m0001_adds_claude_md(project):
    (project.root / "CLAUDE.md").unlink()
    assert m0001.plan(project) == [Write("CLAUDE.md", "@AGENTS.md\n")]


def test_m0001_end_to_end_then_sync_fills_block(old):
    (old.root / "AGENTS.md").write_text("# proj\n\nPlaceholder.\n", encoding="utf-8",
                                        newline="\n")
    (old.root / "CLAUDE.md").unlink()
    _commit_all(old.root, "test: plan-1 shape")
    assert migrate.run(old, confirm=_yes) is not None
    text = (old.root / "AGENTS.md").read_text(encoding="utf-8")
    body = text[text.index(START) + len(START):text.index(END)]
    assert body.strip()  # sync rendered demon's block
    assert "Placeholder." in text
    assert (old.root / "CLAUDE.md").read_text(encoding="utf-8") == "@AGENTS.md\n"
    assert _status(old.root) == ""


def _as_0_5(project):
    """Rewind to what demon 0.5.0 left: layout 1, no review key, no explore entries."""
    root = project.root
    cfg = root / ".demon/config.yaml"
    data = read_yaml(cfg)
    del data["review"]
    data["layout"] = 1
    data["toolkit_version"] = "0.5.0"
    data["cache_exclude"] = [p for p in data["cache_exclude"] if p != "explore/**"]
    write_yaml(cfg, data)
    (root / ".gitattributes").write_text("* text=auto eol=lf\nstudies/*/runs/** -text\n",
                                         encoding="utf-8", newline="\n")
    _commit_all(root, "test: as 0.5.0")
    return _reload(project)


def test_a_0_5_project_is_brought_up_and_keeps_its_review_rules(project):
    old = _as_0_5(project)
    assert migrate.run(old, confirm=_yes) is not None
    cfg = _reload(old).config
    assert cfg.layout == migrations.latest() == 2
    assert cfg.toolkit_version == maxwells_demon.__version__
    assert cfg.review.policy == "each" and "explore/**" in cfg.cache_exclude
    assert "policy: each" in (old.root / ".demon/config.yaml").read_text(encoding="utf-8")
    assert "explore/** -text\n" in (old.root / ".gitattributes").read_text(encoding="utf-8")
    assert _status(old.root) == ""
    assert [f for f in run_checks(_reload(old)) if f.level == "error"] == []


def test_the_review_migration_keeps_a_policy_already_chosen(project):
    old = _set_layout(project, 1)
    cfg = old.root / ".demon/config.yaml"
    data = read_yaml(cfg)
    data["review"]["policy"] = "paper"
    write_yaml(cfg, data)
    _commit_all(old.root, "test: paper policy")
    migrate.run(_reload(old), confirm=_yes)
    assert _reload(old).config.review.policy == "paper"
