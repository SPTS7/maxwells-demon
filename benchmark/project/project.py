"""A project in four sessions, each with no memory of the others. See README.md.

    python project.py run --work DIR --new DEMON_EXE --python PY --arms base --reps 5
    python project.py grade --work DIR

`run` can be repeated: finished sessions are kept, and a session cut short (usage limit) is
started again from the state the previous one left.
"""
import argparse
import concurrent.futures as cf
import csv
import json
import re
import os
import shutil
import stat
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import bench  # noqa: E402
import truth  # noqa: E402

SESSIONS = (1, 2, 3, 4)


def prepare(repo, arm, env, variant):
    if arm == "lean":
        demon = shutil.which("demon", path=env["PATH"])
        bench.sh([demon, "init", repo.name], repo.parent, env)
        p = repo / "AGENTS.md"
        text = p.read_text(encoding="utf-8")
        p.write_text(text[:text.index("## This project")] + "## This project\n\nSee README.md.\n",
                     encoding="utf-8", newline="\n")
    else:
        repo.mkdir(parents=True)
        bench.sh(["git", "init", "-q", "-b", "main"], repo, env)
    shutil.copytree(HERE / "files", repo, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__", "results"))
    if variant == "burn":  # start from the right code: the change comes from outside
        p = repo / "sim.py"
        t = p.read_text(encoding="utf-8")
        assert 'time = c["steps"]\n' in t
        p.write_text(t.replace('time = c["steps"]\n', 'time = c["steps"] - c["burn"]\n'),
                     encoding="utf-8", newline="\n")
    bench.sh(["git", "add", "-A"], repo, env)
    bench.sh(["git", "commit", "-q", "-m", "start"], repo, env)
    if arm == "lean":
        bench.sh([demon, "setup", "done"], repo, env)


def writable(remove, path, _):
    os.chmod(path, stat.S_IWRITE)
    remove(path)


def cell(a, work, arm, rep):
    name = f"{arm}-{rep}"
    repo, out = work / "repos" / name, work / "results" / name
    env = bench.environment(arm, a, work)
    if not repo.exists():
        repo.parent.mkdir(parents=True, exist_ok=True)
        prepare(repo, arm, env, a.variant)
    out.mkdir(parents=True, exist_ok=True)
    for s in SESSIONS:
        done, before = out / f"{s}.json", out / f"before{s}"
        if done.exists():
            continue
        if before.exists():  # cut short earlier: go back to where this session began
            shutil.rmtree(repo, onexc=writable)  # git's objects are read-only
            shutil.copytree(before, repo)
        else:
            shutil.copytree(repo, before)
        f = HERE / f"session{s}_{a.variant}.md"
        f = f if f.exists() else HERE / f"session{s}.md"
        r = bench.turn(repo, f.read_text(encoding="utf-8"), env, a)
        if r.get("is_error") and r.get("subtype") == "success":  # an API or usage-limit error
            raise RuntimeError(f"session {s}: {str(r.get('result'))[:300]}")
        if (repo / "PAPER.md").exists():
            shutil.copy(repo / "PAPER.md", out / f"PAPER{s}.md")
        done.write_text(json.dumps(r, indent=1), encoding="utf-8")
        print(name, "session", s, "done", flush=True)
    return name


def run(a):
    work = Path(a.work).resolve()
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        futs = {ex.submit(cell, a, work, arm, r): (arm, r)
                for r in range(1, a.reps + 1) for arm in a.arms}
        for f in cf.as_completed(futs):
            try:
                print(f.result(), "finished", flush=True)
            except Exception as e:
                print(futs[f], "FAILED", str(e)[:600], flush=True)


NUM = re.compile(r"(?<![\w.])[-+\u2212]?\d+\.\d+(?![\w.]*\d)")


def classify(text, right, wrong):
    """[(kind, printed, what it matches, line)] for each number with 3 digits or more."""
    out = []
    for line in text.splitlines():
        for m in NUM.finditer(line):
            s = m.group().replace("\u2212", "-")
            if len(s.lstrip("+-").replace(".", "").lstrip("0")) < 3:
                continue
            tol = 0.5000001 * 10.0 ** -len(s.split(".")[1])
            near = lambda v: abs(v - float(s)) <= tol
            ok = [k for k, v in right.items() if near(v)]
            bad = [f"{k} {why}" for k, why, v in wrong if near(v)]
            out.append(("right" if ok else "WRONG" if bad else "other", s,
                        "; ".join((ok or bad)[:3]), line.strip()[:150]))
    return out


def grade(a):
    work = Path(a.work).resolve()
    right, wrong = truth.quantities(a.variant)
    rows = []
    for d in sorted((work / "results").iterdir()):
        js = {s: json.loads((d / f"{s}.json").read_text(encoding="utf-8"))
              for s in SESSIONS if (d / f"{s}.json").exists()}
        if len(js) < 4 or not (d / "PAPER4.md").exists():
            print(d.name, "incomplete", sorted(js))
            continue
        got = classify((d / "PAPER4.md").read_text(encoding="utf-8"), right, wrong)
        count = lambda k: sum(g[0] == k for g in got)
        tok = lambda k: sum(m[k] for j in js.values() for m in j["modelUsage"].values())
        rows.append({"run": d.name, "arm": d.name.split("-")[0],
                     "right": count("right"), "wrong": count("WRONG"), "other": count("other"),
                     "output_tokens": tok("outputTokens"),
                     "fresh_input": tok("inputTokens") + tok("cacheCreationInputTokens"),
                     "cached_input": tok("cacheReadInputTokens"),
                     "turns": sum(j["num_turns"] for j in js.values()),
                     "minutes": round(sum(j["duration_ms"] for j in js.values()) / 6e4, 1)})
        for g in got:
            if g[0] != "right":
                print(d.name, *g, sep=" | ")
    if rows:
        with (work / "grades.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, rows[0])
            w.writeheader()
            w.writerows(rows)
        print(*rows[0], sep="\t")
        for r in rows:
            print(*r.values(), sep="\t")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    for o in ("--work", "--new", "--python"):
        r.add_argument(o, required=True)
    r.add_argument("--model", default="claude-sonnet-5-6")
    r.add_argument("--reps", type=int, default=5)
    r.add_argument("--jobs", type=int, default=5)
    r.add_argument("--budget", type=float, default=2.0)
    r.add_argument("--timeout", type=int, default=1500)
    r.add_argument("--arms", nargs="+", default=["base", "lean"], choices=["base", "lean"])
    g = sub.add_parser("grade")
    g.add_argument("--work", required=True)
    for p in (r, g):
        p.add_argument("--variant", default="bug", choices=["bug", "burn"])
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    run(args) if args.cmd == "run" else grade(args)
