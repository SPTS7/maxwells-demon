import shutil

import pytest
from typer.testing import CliRunner

from maxwells_demon import gitutil
from maxwells_demon.adopt import MAPPING_FILE, approval
from maxwells_demon.adopt import start as st
from maxwells_demon.cli import app
from maxwells_demon.hooks import APPROVE_RE
from messy_repo import build_messy_repo, mapping_yaml
from test_adopt_apply import _approve_all, ready

runner = CliRunner()


def run(root, monkeypatch, *args):
    monkeypatch.chdir(root)
    return runner.invoke(app, ["adopt", *args])


def test_adopt_path_is_start(messy, tmp_path, monkeypatch):
    other = build_messy_repo(tmp_path / "other")
    r1 = runner.invoke(app, ["adopt", str(messy.root)])
    r2 = runner.invoke(app, ["adopt", "start", str(other.root)])
    for r, m in ((r1, messy), (r2, other)):
        assert r.exit_code == 0, r.output
        assert f"import started on branch demon-adopt (from {m.base[:7]})" in r.output
        assert "files," in r.output
        assert r.output.rstrip().endswith(
            "Next: open this folder in your agent and ask it to follow: demon adopt guide")
        assert gitutil.git(m.root, "branch", "--show-current") == "demon-adopt"


def test_inventory_and_outline(messy, monkeypatch):
    st.start(messy.root)
    r = run(messy.root, monkeypatch, "inventory", "--depth", "1")
    assert r.exit_code == 0 and "files," in r.output
    r = run(messy.root, monkeypatch, "outline", "LEDGER.md", "--grep", "^### 4")
    assert r.exit_code == 0, r.output
    assert len(r.output.strip().splitlines()) == 4


def test_outline_unknown_file_exits_1(messy, monkeypatch):
    st.start(messy.root)
    r = run(messy.root, monkeypatch, "outline", "nope.md")
    assert r.exit_code == 1 and "error:" in r.output and "nope.md" in r.output


def test_status_lists_batches_and_unmapped(messy, monkeypatch):
    proj = st.start(messy.root)
    (messy.root / MAPPING_FILE).write_text(mapping_yaml(messy), encoding="utf-8", newline="\n")
    r = run(messy.root, monkeypatch, "status")
    assert r.exit_code == 0, r.output
    assert "B0" in r.output and "unapproved" in r.output
    assert "B1" in r.output and "unmapped:" in r.output
    assert "stage: mapping" in r.output
    approval.approve(proj, "B1", stdin=_Tty(), input_fn=lambda p: "yes")
    assert "B1" in run(messy.root, monkeypatch, "status").output
    assert ": approved" in run(messy.root, monkeypatch, "status").output


class _Tty:
    def isatty(self):
        return True


def test_status_unmapped_before_mapping(messy, monkeypatch):
    st.start(messy.root)
    r = run(messy.root, monkeypatch, "status")
    assert r.exit_code == 0
    assert "unmapped: 21\n" in r.output


def test_approve_without_tty_exits_1(messy, monkeypatch):
    st.start(messy.root)
    (messy.root / MAPPING_FILE).write_text(mapping_yaml(messy), encoding="utf-8", newline="\n")
    head = gitutil.head(messy.root)
    r = run(messy.root, monkeypatch, "approve", "B1")
    assert r.exit_code == 1 and "interactive terminal" in r.output
    assert gitutil.head(messy.root) == head


def test_show_batch(messy, monkeypatch):
    st.start(messy.root)
    (messy.root / MAPPING_FILE).write_text(mapping_yaml(messy), encoding="utf-8", newline="\n")
    r = run(messy.root, monkeypatch, "show", "B1")
    assert r.exit_code == 0 and r.output.strip()
    r = run(messy.root, monkeypatch, "show", "B9")
    assert r.exit_code == 1 and "error:" in r.output


def test_apply_dry_run_blocked_exits_1(messy, monkeypatch):
    st.start(messy.root)
    (messy.root / MAPPING_FILE).write_text(mapping_yaml(messy), encoding="utf-8", newline="\n")
    r = run(messy.root, monkeypatch, "apply", "--dry-run")
    assert r.exit_code == 1
    assert "blocked" in r.output and "demon adopt approve B1" in r.output


@pytest.mark.slow
def test_apply_prints_report_and_exit_code(messy, monkeypatch):
    ready(messy)
    r = run(messy.root, monkeypatch, "apply", "--dry-run")
    assert r.exit_code == 0 and "moves" in r.output
    head = gitutil.head(messy.root)
    r = run(messy.root, monkeypatch, "apply")
    assert r.exit_code == 0, r.output
    assert gitutil.head(messy.root) != head
    assert f"applied ({gitutil.head(messy.root)[:7]})" in r.output
    assert "OK" in r.output.splitlines()[-1]
    r = run(messy.root, monkeypatch, "report")
    assert r.exit_code == 0 and r.output.splitlines()[-1] == "OK"
    r = run(messy.root, monkeypatch, "status")
    assert r.exit_code == 0 and "stage: applied" in r.output


@pytest.mark.slow
def test_apply_exits_1_when_report_not_ok(messy, monkeypatch):
    ready(messy)
    r = run(messy.root, monkeypatch, "apply")
    assert r.exit_code == 0
    gitutil.git(messy.root, "rm", "-q", "claims/C-0002.md")
    r = run(messy.root, monkeypatch, "report")
    assert r.exit_code == 1 and "NOT OK" in r.output


def test_apply_blocked_without_approval_exits_1(messy, monkeypatch):
    st.start(messy.root)
    (messy.root / MAPPING_FILE).write_text(mapping_yaml(messy), encoding="utf-8", newline="\n")
    head = gitutil.head(messy.root)
    r = run(messy.root, monkeypatch, "apply")
    assert r.exit_code == 1 and "error:" in r.output
    assert gitutil.head(messy.root) == head


def test_commands_outside_an_import(project, monkeypatch):
    for sub in ("status", "report", "inventory"):
        r = run(project.root, monkeypatch, sub)
        assert r.exit_code == 1, (sub, r.output)
        assert "no import in progress" in r.output


def test_guide_prints_the_shipped_guide(messy, monkeypatch):
    from maxwells_demon.resources import data_dir
    st.start(messy.root)
    r = run(messy.root, monkeypatch, "guide")
    assert r.exit_code == 0, r.output
    assert r.output.strip() == (data_dir() / "guides" / "adopt.md").read_text(
        encoding="utf-8").strip()


def test_guide_uses_project_override(messy, monkeypatch):
    st.start(messy.root)
    d = messy.root / ".demon" / "skills" / "adopt-project"
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(
        "---\nname: adopt-project\ndescription: Use when importing.\n---\nOVERRIDE BODY\n",
        encoding="utf-8")
    r = run(messy.root, monkeypatch, "guide")
    assert r.exit_code == 0 and "OVERRIDE BODY" in r.output


@pytest.mark.parametrize("cmd", [
    "demon adopt approve B1", "cd p && demon adopt approve B1", "uv run demon adopt approve B2",
    "demon.exe adopt approve B1", "demon -v adopt   approve B1", "demon adopt \\\n approve B1", "demon \"adopt\" approve B1", "demon 'adopt' approve B1",
    "python -m maxwells_demon adopt approve B1"])
def test_hook_blocks_adopt_approve(cmd):
    assert APPROVE_RE.search(cmd)


@pytest.mark.parametrize("cmd", ["demon adopt status", "demon adopt show B1",
                                 "demon adopt apply --dry-run", "demon adopt guide",
                                 "demon adopt outline approve.md"])
def test_hook_allows_other_adopt_commands(cmd):
    assert not APPROVE_RE.search(cmd)


def _bash(project, cmd):
    from maxwells_demon import hooks
    return hooks.pre_tool_use({"cwd": str(project.root), "tool_name": "Bash",
                               "tool_input": {"command": cmd}})


@pytest.mark.parametrize("cmd", [
    'git commit --allow-empty -m "adopt: approve B1" --trailer "Demon-Adopt: approved B1"',
    "git commit -m x -m 'demon-adopt:approved B2'",
    'git commit --trailer "Demon-Adopt=approved B1" -m x',
    "printf 'DEMON-ADOPT:  approved B3' > msg"])
def test_hook_blocks_forged_adopt_approval_trailer(project, cmd):
    code, out, err = _bash(project, cmd)
    assert code == 2 and "Demon-Adopt: approved" in err and "demon adopt approve" in err


@pytest.mark.parametrize("cmd", ["git log --grep='Demon-Adopt: start'",
                                 'git commit -m x --trailer "Demon-Adopt: applied"'])
def test_hook_allows_other_adopt_trailers(project, cmd):
    assert _bash(project, cmd) == (0, "", "")
