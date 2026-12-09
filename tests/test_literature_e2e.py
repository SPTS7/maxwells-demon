"""Literature, end to end through the CLI: wanted → summary → PDF → summarized → cited."""
import subprocess
import urllib.request

import pytest
from typer.testing import CliRunner

from maxwells_demon import gitutil
from maxwells_demon.cli import app
from maxwells_demon.frontmatter import read_md, read_yaml, write_md
from maxwells_demon.literature import pdfs
from maxwells_demon.literature.summaries import HEADINGS

runner = CliRunner()

KEY = "christensen1996tracer"
TITLE = "Tracer dispersion in a self-organized critical system"
DOI = "10.1103/PhysRevLett.77.107"
LIT_RULES = {"literature", "literature-generated", "citations"}


def demon(*args, expect=0):
    r = runner.invoke(app, list(args))
    assert r.exit_code == expect, f"demon {' '.join(args)} -> {r.exit_code}\n{r.output}"
    return r.output


def _findings(output):
    """(level, rule, path: message) for every finding line of `demon check`."""
    out = []
    for line in output.splitlines():
        if line.startswith(("ERROR ", "WARNING ", "INFO ")):
            level, rule, rest = line.split(" ", 2)
            out.append((level, rule, rest))
    return out


def _by_rule(output, rules=LIT_RULES):
    return [f for f in _findings(output) if f[1] in rules]


def _status(root, key=KEY):
    return read_yaml(root / "literature" / "refs.yaml")[key].get("status", "wanted")


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("network used in a test")
    monkeypatch.setattr(urllib.request, "urlopen", refuse)


@pytest.fixture
def fresh(tmp_path, monkeypatch):
    for k in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{k}_NAME", "Test")
        monkeypatch.setenv(f"GIT_{k}_EMAIL", "test@example.com")
    monkeypatch.chdir(tmp_path)
    demon("init", "p")
    root = tmp_path / "p"
    monkeypatch.chdir(root)
    return root


def _fill(path, sections, read):
    meta, body = read_md(path)
    meta["read"] = read
    biblio = body.split("\n## ", 1)[0].rstrip()
    text = "\n\n".join(f"{h}\n\nSome words about {h[3:].lower()}." for h in sections)
    write_md(path, meta, biblio + "\n\n" + text + "\n")


def _cycle(root, monkeypatch):
    """The literature cycle; returns the claim ID."""
    out = demon("check")
    assert not _by_rule(out), out

    with (root / "PLAN.md").open("a", encoding="utf-8", newline="\n") as f:
        f.write("| Q-01 | how do tracers spread | active | |\n")
    out = demon("refs", "add", "--title", TITLE, "--author", "Christensen, Kim",
                "--author", "Corral, Álvaro", "--year", "1996", "--why", "tracer background",
                "--doi", DOI, "--venue", "Phys. Rev. Lett.", "--wanted-by", "Q-01")
    assert KEY in out
    demon("refs")
    assert KEY in (root / "literature" / "WANTED.md").read_text(encoding="utf-8")

    # abstract-only summary: status stays wanted, the index says so
    out = demon("new", "summary", KEY, "--type", "empirical", "--abstract-only")
    assert f"literature/summaries/{KEY}.md" in out
    summary = root / "literature" / "summaries" / f"{KEY}.md"
    _fill(summary, ("## TL;DR", "## Relevance to this project"), "abstract-only")
    demon("refs")
    assert _status(root) == "wanted"
    index = (root / "literature" / "summaries" / "INDEX.md").read_text(encoding="utf-8")
    row = next(line for line in index.splitlines() if KEY in line)
    assert "abstract-only" in row

    # a note citing a known and an unknown key
    note = root / "papers" / "note.md"
    note.parent.mkdir(exist_ok=True)
    note.write_text(f"Tracers spread anomalously [@{KEY}] and [@nobody1999x].\n",
                    encoding="utf-8", newline="\n")
    out = demon("check", expect=1)
    errors = [f for f in _findings(out) if f[0] == "ERROR"]
    assert len(errors) == 1 and errors[0][1] == "citations", out
    assert "nobody1999x" in errors[0][2]
    note.write_text(f"Tracers spread anomalously [@{KEY}].\n", encoding="utf-8", newline="\n")

    # the user drops the PDF under its download name
    monkeypatch.setattr(pdfs, "first_pages",
                        lambda path, pages=2: f"{TITLE}\nDOI: {DOI}\nKim Christensen\n")
    refs_dir = root / "literature" / "refs"
    refs_dir.mkdir(parents=True, exist_ok=True)
    (refs_dir / "download.pdf").write_bytes(b"%PDF-1.4\nfake")
    out = demon("refs")
    assert f"renamed: download.pdf -> {KEY}.pdf" in out
    assert (refs_dir / f"{KEY}.pdf").is_file() and not (refs_dir / "download.pdf").exists()
    assert _status(root) == "have"

    # read in full: summarized, and the commit carries the counts
    _fill(summary, HEADINGS, "full-text")
    demon("refs", "--commit", expect=1)  # the summary itself is not committed yet
    gitutil.commit(root, [summary], "summary", {})
    out = demon("refs", "--commit")
    assert "committed" in out, out
    assert _status(root) == "summarized"
    msg = gitutil.git(root, "log", "-1", "--format=%B")
    assert "Demon-Refs: 0/0/1" in msg

    # a literature claim on that source
    out = demon("new", "claim", "Tracer dispersion is anomalous")
    cid = next(p.stem for p in (root / "claims").glob("C-*.md"))
    cpath = root / "claims" / f"{cid}.md"
    meta, body = read_md(cpath)
    meta["status"] = "literature"
    meta["source"] = {"ref": KEY}
    meta["checks"] = {"citation": "verified"}
    write_md(cpath, meta, body)
    demon("index")
    out = runner.invoke(app, ["check"]).output
    assert not [f for f in _by_rule(out) if f[0] == "ERROR"], out

    out = demon("refs", "show", KEY)
    used = next(line for line in out.splitlines() if line.startswith("used by:"))
    assert cid in used and "papers/note.md" in used
    return cid


def test_literature_cycle(fresh, monkeypatch):
    _cycle(fresh, monkeypatch)


def test_fresh_clone_without_pdfs_is_clean(fresh, tmp_path, monkeypatch):
    _cycle(fresh, monkeypatch)
    gitutil.git(fresh, "add", "-A")
    gitutil.git(fresh, "commit", "-q", "--no-verify", "-m", "literature: note and claim",
                "--trailer", "Demon-Role: pi")
    assert gitutil.is_clean(fresh)
    original = _findings(runner.invoke(app, ["check"]).output)

    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", str(fresh), str(clone)], check=True)
    assert not list((clone / "literature" / "refs").glob("*.pdf"))
    monkeypatch.chdir(clone)

    def unread(*a, **k):
        raise AssertionError("first_pages called in the clone")
    monkeypatch.setattr(pdfs, "first_pages", unread)
    assert _findings(runner.invoke(app, ["check"]).output) == original
    assert "up to date" in demon("refs")
    assert _status(clone) == "summarized"
    porcelain = subprocess.run(["git", "status", "--porcelain"], cwd=clone,
                               capture_output=True, text=True, check=True).stdout
    assert porcelain == ""


def test_synced_project_carries_literature_skills(fresh):
    skill = fresh / ".claude" / "skills" / "summarize-paper"
    assert (skill / "SKILL.md").is_file()
    assert (skill / "LICENSE-academic-article-summarizer.txt").is_file()
    assert "demon refs" in (fresh / ".claude" / "agents" / "librarian.md").read_text(
        encoding="utf-8")


def _tools(root):
    meta, _ = read_md(root / ".claude" / "agents" / "librarian.md")
    tools = meta.get("tools", "")
    return tools if isinstance(tools, str) else ", ".join(tools)


def test_capability_warning_follows_needs(fresh):
    from maxwells_demon.resources import data_dir
    src = (data_dir() / "skills" / "find-papers" / "SKILL.md").read_text(encoding="utf-8")
    assert 'literature-search: "' in src
    override = fresh / ".demon" / "skills" / "find-papers" / "SKILL.md"
    override.parent.mkdir(parents=True)
    lines = [("  literature-search: null" if line.startswith("  literature-search:")
              else line) for line in src.splitlines()]
    override.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    gitutil.git(fresh, "add", "-A")
    gitutil.git(fresh, "commit", "-q", "--no-verify", "-m", "override find-papers",
                "--trailer", "Demon-Role: pi")

    out = runner.invoke(app, ["check"]).output
    warns = [f for f in _findings(out) if f[1] == "mcp-capabilities"]
    assert warns and warns[0][0] == "WARNING", out

    demon("mcp", "add", "papers", "--command", "uvx papers-mcp",
          "--capability", "literature-search")
    out = runner.invoke(app, ["check"]).output
    assert not [f for f in _findings(out) if f[1] == "mcp-capabilities"], out
    assert "mcp__papers__" in _tools(fresh)
