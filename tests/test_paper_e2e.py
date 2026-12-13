"""A paper end to end through the CLI: new paper -> figure -> check -> L2 review -> export."""
import json
import sys

import pytest
from paperkit import approved_claim, closed_study, commit_all, l2_review
from typer.testing import CliRunner

from maxwells_demon.cli import app
from maxwells_demon.frontmatter import read_yaml, write_yaml

pytestmark = pytest.mark.slow

runner = CliRunner()

PAPER_SKILLS = ("new-paper", "paper-writing", "figure-style", "export-paper")

# Writes the bytes of every declared output into the figure (no plotting library needed).
SCRIPT = (
    "import json, os, pathlib\n"
    "inp = json.loads(pathlib.Path(os.environ['DEMON_FIGURE_INPUTS'])"
    ".read_text(encoding='utf-8'))\n"
    "data = b''\n"
    "for ref, run in inp['runs'].items():\n"
    "    for rel, path in sorted(run['outputs'].items()):\n"
    "        data += pathlib.Path(path).read_bytes()\n"
    "pathlib.Path(os.environ['DEMON_FIGURE_OUT']).write_bytes(data)\n"
)


def demon(*args, expect=0):
    r = runner.invoke(app, [str(a) for a in args])
    assert r.exit_code == expect, f"demon {' '.join(map(str, args))} -> {r.exit_code}\n{r.output}"
    return r.output


def _rules(output: str) -> set[str]:
    return {line.split()[1] for line in output.splitlines()
            if line.startswith(("ERROR ", "WARNING ", "INFO "))}


def _paper_rules(output: str) -> set[str]:
    return {r for r in _rules(output)
            if r.startswith("paper-") or r in ("figures", "numbers", "untagged-number")}


def _next(output: str) -> str:
    return output[output.index("Next:"):] if "Next:" in output else ""


def _write(path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def test_paper_cycle(project, tmp_path, monkeypatch):
    sid, rid = closed_study(project)
    cid = approved_claim(project, sid, rid)
    monkeypatch.chdir(project.root)

    # new paper -> list the claim, declare the figure, write the manuscript and script
    assert "papers/paper-a" in demon("new", "paper", "paper-a", "--study", sid)
    pdir = project.root / "papers" / "paper-a"
    meta = read_yaml(pdir / "paper.yaml")
    assert meta["studies"] == [sid]
    meta.update(claims=[cid], figure_command=[sys.executable],
                figures={"fig1": {"output": "figures/fig1.txt", "script": "figures/fig1.py",
                                  "runs": [f"{sid}/{rid}"]}})
    write_yaml(pdir / "paper.yaml", meta)
    main = pdir / "manuscript" / "main.md"
    text = (f"# A toy paper\n\nWe find $x = 1.234$ [{cid}] in the toy model.\n\n"
            "![Figure 1](../figures/fig1.txt)\n")
    _write(main, text)
    _write(pdir / "figures" / "fig1.py", SCRIPT)
    commit_all(project, "paper: paper-a")

    # figure -> check
    assert "wrote papers/paper-a/figures/fig1.txt" in demon("figure", "paper-a")
    assert (pdir / "figures" / "fig1.prov.json").is_file()
    commit_all(project, "figure: fig1")
    out = demon("check")
    assert "0 errors" in out and not _paper_rules(out), out
    assert "demon export" not in _next(demon("status"))
    assert "paper-a draft, not reviewed → L2 review (`export-paper`)" in _next(demon("status"))

    # export refuses without the L2 review
    dest = tmp_path / "companion"
    out = demon("export", "paper-a", "--out", dest, expect=1)
    assert "no passed L2 review" in out and "demon new review paper-a --level L2" in out
    assert not dest.exists()

    # L2 review -> status suggests export -> export
    l2_review(project, "paper-a")
    assert ("paper-a L2-reviewed → `demon export` (if not done), then set status: "
            "submitted once sent") in _next(demon("status"))
    out = demon("export", "paper-a", "--out", dest)
    assert "Not pushed" in out
    for rel in ("CLAIMS.md", "PROVENANCE.md", "EXPORT.json", "manuscript/main.md",
                "figures/fig1.txt", "figures/fig1.prov.json", "figures/fig1.py"):
        assert (dest / rel).is_file(), rel
    exported = (dest / "manuscript" / "main.md").read_text(encoding="utf-8")
    assert "[C-" not in exported and "$x = 1.234$ in the toy model" in exported
    assert cid in (dest / "CLAIMS.md").read_text(encoding="utf-8")
    manifest = json.loads((dest / "EXPORT.json").read_text(encoding="utf-8"))
    assert manifest["paper"] == "paper-a" and manifest["review"]
    assert not (dest / "papers").exists()  # the export is the paper folder, not the repo

    # a number that no longer matches its claim
    _write(main, text.replace("1.234", "1.25"))
    commit_all(project, "paper: wrong number")
    assert "numbers" in _rules(demon("check", expect=1))

    # restored, then submitted: the review predates the manuscript edits
    _write(main, text)
    meta = read_yaml(pdir / "paper.yaml")
    meta["status"] = "submitted"
    write_yaml(pdir / "paper.yaml", meta)
    commit_all(project, "paper: submitted")
    out = demon("check", expect=1)
    assert "paper-review" in _rules(out) and "numbers" not in _rules(out)

    # a fresh review clears it; a submitted paper is not suggested for export
    l2_review(project, "paper-a")
    out = demon("check")
    assert "0 errors" in out and not _paper_rules(out), out
    assert "paper-a" not in _next(demon("status"))


def test_paper_with_nothing_in_it(project, tmp_path, monkeypatch):
    monkeypatch.chdir(project.root)
    demon("new", "paper", "empty")
    commit_all(project, "paper: empty")
    out = demon("check")
    assert "0 errors" in out and not _paper_rules(out), out
    r = runner.invoke(app, ["figure", "empty"])
    assert r.exit_code == 0 and r.output == "", r.output
    out = demon("export", "empty", "--out", tmp_path / "x", expect=1)
    lines = [ln for ln in out.splitlines() if ln.strip()]
    assert lines == ["error: empty has no passed L2 review after its last change; "
                     "run: demon new review empty --level L2"], out


@pytest.fixture
def fresh(tmp_path, monkeypatch):
    for k in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{k}_NAME", "Test")
        monkeypatch.setenv(f"GIT_{k}_EMAIL", "test@example.com")
    monkeypatch.chdir(tmp_path)
    demon("init", "p")
    monkeypatch.chdir(tmp_path / "p")
    return tmp_path / "p"


def test_fresh_project_syncs_paper_skills(fresh):
    skills = fresh / ".claude" / "skills"
    for name in PAPER_SKILLS:
        assert (skills / name / "SKILL.md").is_file(), name
    assert (skills / "figure-style" / "scripts" / "paper.mplstyle").is_file()
    out = demon("check")
    assert not _rules(out) & {"sync-current", "budgets"}, out
