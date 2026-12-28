"""The whole import of the synthetic repository, through the CLI, as the skill drives it."""
import subprocess

import pytest
from typer.testing import CliRunner

from maxwells_demon import gitutil, migrations
from maxwells_demon.adopt import MAPPING_FILE, approval
from maxwells_demon.cli import app
from maxwells_demon.migrations import Migration, Write
from maxwells_demon.project import Project
from maxwells_demon.resources import data_dir
from messy_repo import mapping_yaml

pytestmark = pytest.mark.slow

runner = CliRunner()
BATCHES = ("B0", "B1", "B2", "B3")
PROJECT_BLOCK = """## This project

Return times of a simple random walk on a line. Times are in walker steps;
uncertainties are one standard error. Open boundaries unless a study says otherwise.
The walker code lives in `src/toymodel/` and is tested in `tests/`.
"""


class _Tty:
    def isatty(self):
        return True


def demon(*args):
    r = runner.invoke(app, list(args))
    return r


def _git(root, *args):
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,
                          encoding="utf-8", check=True).stdout


def _tree(root, rev):
    """path -> blob hash of every file tracked at `rev`."""
    out = subprocess.run(["git", "ls-tree", "-r", "-z", rev], cwd=root, capture_output=True,
                         check=True).stdout.decode("utf-8")
    tree = {}
    for rec in filter(None, out.split("\0")):
        meta, path = rec.split("\t", 1)
        tree[path] = meta.split()[2]
    return tree


def _rules(output):
    return {ln.split()[1] for ln in output.splitlines()
            if ln.startswith(("ERROR ", "WARNING "))}


@pytest.fixture
def adopted(messy, monkeypatch):
    """The messy repository imported through the CLI, up to a successful apply."""
    monkeypatch.chdir(messy.root)
    r = demon("adopt", str(messy.root))
    assert r.exit_code == 0, r.output
    r = demon("adopt", "guide")
    assert r.exit_code == 0, r.output
    assert "1. `demon adopt inventory`" in r.output
    assert r.output.strip() == (data_dir() / "guides" / "adopt.md").read_text(encoding="utf-8").strip()
    (messy.root / MAPPING_FILE).write_text(mapping_yaml(messy), encoding="utf-8",
                                           newline="\n")
    r = demon("adopt", "status")
    assert r.exit_code == 0, r.output
    assert sum(ln.startswith(BATCHES) and ln.endswith(": unapproved")
               for ln in r.output.splitlines()) == 4
    assert "unmapped: 0" in r.output.splitlines()
    proj = Project.find(messy.root)
    for b in BATCHES:  # the user's step; a fake TTY stands in for their terminal
        approval.approve(proj, b, stdin=_Tty(), input_fn=lambda p: "yes")
    r = demon("adopt", "apply", "--dry-run")
    assert r.exit_code == 0, r.output
    r = demon("adopt", "apply")
    assert r.exit_code == 0, r.output
    r = demon("adopt", "report")
    assert r.exit_code == 0 and r.output.splitlines()[-1] == "OK", r.output
    return messy


def test_import_end_to_end(adopted):
    root, base = adopted.root, adopted.base
    head = gitutil.head(root)
    r = demon("check")
    assert r.exit_code == 0, r.output
    assert not _rules(r.output) & {"lock-provenance", "import-provenance", "sync-current",
                                   "generated-current"}, r.output
    r = demon("alias", "ledger 4.2")
    assert r.exit_code == 0 and r.output.split()[0] == "C-0002", r.output
    r = demon("status")
    assert r.exit_code == 0, r.output
    nxt = r.output.split("Next:\n", 1)[1].splitlines()
    assert nxt[0] == "- write the `## This project` block (`demon adopt guide`, step 7)", r.output
    assert "setup-project" not in r.output
    assert _git(root, "log", "--grep=Demon-Lock", "--format=%H").split() == [head]
    assert _git(root, "branch", "--show-current").strip() == "demon-adopt"
    assert _git(root, "rev-parse", "main").strip() == base

    prereg = root / "studies" / "S-001-decay" / "prereg.md"
    original = prereg.read_bytes()
    prereg.write_bytes(original + b"\nA late change.\n")
    r = demon("check", "--fast")
    assert r.exit_code == 1 and "prereg-integrity" in _rules(r.output), r.output
    prereg.write_bytes(original)

    agents = root / "AGENTS.md"
    text = agents.read_text(encoding="utf-8")
    start = text.index("## This project")
    # Step 7, literally: the project block and STATE.md, shown to the user (here: assumed
    # yes), committed with the setup trailer, then `demon setup done`.
    agents.write_text(text[:start] + PROJECT_BLOCK, encoding="utf-8", newline="\n")
    state = root / "STATE.md"
    st_text = state.read_text(encoding="utf-8")
    st_text = st_text.replace("## Half-done work\n", "## Half-done work\n\n- S-001 on hold.\n")
    st_text = st_text.replace("## Next steps\n", "## Next steps\n\n- review C-0001.\n")
    state.write_text(st_text, encoding="utf-8", newline="\n")
    _git(root, "add", "AGENTS.md", "STATE.md")
    _git(root, "commit", "-q", "-m", "setup: describe the imported project",
         "--trailer", "Demon-Role: setup")
    r = demon("setup", "done")
    assert r.exit_code == 0, r.output
    assert "setup: done" in (root / ".demon" / "config.yaml").read_text(encoding="utf-8")
    assert _git(root, "diff", "--stat", base, "HEAD", "--", "src", "tests") == ""
    assert _git(root, "status", "--porcelain") == ""


def test_no_file_lost(adopted):
    root = adopted.root
    before, after = _tree(root, adopted.base), _tree(root, "HEAD")
    blobs_after = set(after.values())
    for path, blob in before.items():
        if path in (".gitignore", ".gitattributes"):
            old = _git(root, "show", f"{adopted.base}:{path}").splitlines()
            new = (root / path).read_text(encoding="utf-8").splitlines()
            assert new[:len(old)] == old, path  # only gained lines
            continue
        assert blob in blobs_after, path


def test_upgrade_after_adoption(adopted, monkeypatch):
    root = adopted.root
    real = migrations.all_migrations()
    n = len(real) + 1

    def plan(project):
        note = project.root / "log" / "LAYOUT.md"
        return [] if note.exists() else [Write("log/LAYOUT.md", "# Layout\n\nA later layout.\n")]

    monkeypatch.setattr(migrations, "all_migrations",
                        lambda: [*real, Migration(n, "fake layout", plan)])
    head = gitutil.head(root)
    r = demon("migrate", "--yes")
    assert r.exit_code == 0, r.output
    assert gitutil.head(root) != head
    assert f"Demon-Migrate: {n}" in _git(root, "log", "-1", "--format=%B")
    assert (root / "log" / "LAYOUT.md").is_file()
    assert _git(root, "status", "--porcelain") == ""
    r = demon("check")
    assert r.output.splitlines()[-1].startswith("0 errors"), r.output
