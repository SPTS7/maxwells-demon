"""Shared builders for paper tests: real code paths, no mocks.

Import as `from paperkit import ...` (tests/ is on sys.path, it is not a package)."""
import json
import re
import sys

from maxwells_demon import gitutil
from maxwells_demon.approve import approve
from maxwells_demon.frontmatter import read_md, read_yaml, write_md, write_yaml
from maxwells_demon.index import write_claims_index
from maxwells_demon.lock import lock_study
from maxwells_demon.new import new_claim, new_paper, new_review, new_study
from maxwells_demon.papers import PaperRecord, get_paper
from maxwells_demon.runs import run_study
from maxwells_demon.transitions import advance

PREREG = ("## Hypothesis\n\nx is 1.234.\n\n## Measured quantity\n\nx\n\n"
          "## Predictions\n\nx = 1.23 +- 0.01\n\n## Falsification criterion\n\n"
          "x outside 1.20-1.26\n\n## Analysis plan\n\nread x\n\n## Stopping rules\n\nsingle run\n")


class _Tty:
    def isatty(self):
        return True


def commit_all(project, msg: str) -> str:
    gitutil.git(project.root, "add", "-A")
    gitutil.git(project.root, "commit", "-q", "--allow-empty", "-m", msg)
    return gitutil.head(project.root)


def _pass_review(project, target: str, level: str = "L1") -> None:
    p = new_review(project, target, level)
    meta, body = read_md(p)
    meta["result"] = "passed"
    write_md(p, meta, body)
    commit_all(project, f"review: {target} passed")


def _approve(project, target: str) -> None:
    approve(project, target, stdin=_Tty(), input_fn=lambda _: "yes")


def closed_study(project, slug: str = "toy",
                 outputs: dict[str, str] | None = None,
                 command: list[str] | None = None) -> tuple[str, str]:
    """A confirmatory study with one run, closed (supported) and approved. `command`
    replaces the inline script that writes `outputs` (it must write its own)."""
    outputs = {"x.txt": "1.234"} if outputs is None else outputs
    sdir = new_study(project, slug, "Q-01")
    sid = re.match(r"^(S-\d+)-", sdir.name).group(1)
    (sdir / "prereg.md").write_text(PREREG, encoding="utf-8", newline="\n")
    commit_all(project, f"study: {slug} prereg")
    lock_study(project, sid)
    script = ("import json,os,pathlib\n"
              f"for k,v in json.loads({json.dumps(json.dumps(outputs))}).items():\n"
              "    p=pathlib.Path(os.environ['DEMON_RUN_DIR'],k)\n"
              "    p.parent.mkdir(parents=True,exist_ok=True)\n"
              "    p.write_text(v,encoding='utf-8')\n")
    meta = run_study(project, sid, command or [sys.executable, "-c", script], False, False)
    (sdir / "verdict.md").write_text("# Verdict\n\nSupported: x = 1.234 as predicted.\n",
                                     encoding="utf-8", newline="\n")
    commit_all(project, f"study: {sid} verdict")
    advance(project, sid, "analysed", "supported")
    _pass_review(project, sid)
    advance(project, sid, "reviewed")
    advance(project, sid, "closed")
    _approve(project, sid)
    return sid, meta.run_id


def approved_claim(project, sid: str, run_id: str, values: dict | None = None) -> str:
    """A `measured` claim backed by `run_id`, reviewed (L1, passed) and approved."""
    values = {"x": 1.234} if values is None else values
    cpath = new_claim(project, "x equals 1.234")
    cid = cpath.stem
    meta, body = read_md(cpath)
    meta.update(status="measured", values=values, source={"study": sid, "run": run_id})
    write_md(cpath, meta, body)
    write_claims_index(project)
    commit_all(project, f"claim: {cid}")
    _pass_review(project, cid)
    _approve(project, cid)
    return cid


def make_paper(project, slug: str = "paper-a", *, studies=(), claims=(),
               files: dict[str, str] | None = None, **meta) -> PaperRecord:
    """`new_paper`, then overwrite paper.yaml fields and write `files`, then commit."""
    d = new_paper(project, slug)
    data = read_yaml(d / "paper.yaml")
    data.update(studies=list(studies), claims=list(claims), **meta)
    write_yaml(d / "paper.yaml", data)
    files = {"manuscript/main.md": "# t\n"} if files is None else files
    for rel, text in files.items():
        p = d / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="")
    commit_all(project, f"paper: {slug}")
    return get_paper(project, slug)


def l2_review(project, slug: str, result: str = "passed") -> str:
    """`new_review` of paper `slug` at L2, `result` set, committed; returns the review ID."""
    p = new_review(project, slug, "L2")
    meta, body = read_md(p)
    meta["result"] = result
    write_md(p, meta, body)
    commit_all(project, f"review: {slug} {result}")
    return meta["id"]
