"""Compare plain Claude Code with demon 0.5.0 and demon lean. See PREREG.md.

    python bench.py run --work DIR --old DEMON_EXE --new DEMON_EXE --python PY --reps 3
    python bench.py grade --work DIR

`run` skips cells that already have a result, so it can be resumed. Each cell gets its own
git repository; user settings, plugins and MCP servers are not loaded.
"""
import argparse
import concurrent.futures as cf
import csv
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARMS = ("base", "rigor", "v050", "lean")
TASKS = ("walk", "chain")
TOOLS = "Bash,PowerShell,Edit,Write,Read,Glob,Grep,Agent,Task,Skill,TodoWrite"
ID = {"GIT_AUTHOR_NAME": "Bench", "GIT_AUTHOR_EMAIL": "bench@example.com",
      "GIT_COMMITTER_NAME": "Bench", "GIT_COMMITTER_EMAIL": "bench@example.com"}
TRUTH = {"walk": "refuted", "chain": "refuted"}


def sh(cmd, cwd, env=None, **kw):
    return subprocess.run(cmd, cwd=cwd, env=env, check=True, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", **kw)


def make_chain(path):
    """AR(1), phi 0.995 (tau_int 200), 60000 sweeps; the mean is shifted to lie exactly
    one true standard error (0.0041) from the reference: 20 naive standard errors."""
    import numpy as np
    n, phi, sd = 60000, 0.995, 0.05
    rng = np.random.default_rng(7)
    e = rng.normal(0, sd * math.sqrt(1 - phi**2), n)
    x = np.empty(n)
    x[0] = rng.normal(0, sd)
    for i in range(1, n):
        x[i] = phi * x[i - 1] + e[i]
    x += -1.27 + 0.0041 - x.mean()
    path.write_text("sweep,energy\n" + "".join(f"{i},{v:.6f}\n" for i, v in enumerate(x)),
                    encoding="utf-8", newline="\n")


def environment(arm, a, work):
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith("CLAUDE") and k != "AI_AGENT"}
    path = [str(Path(a.python).parent)]
    if arm in ("v050", "lean"):  # a folder with demon alone, so no arm sees another's tools
        d = work / "bin" / arm
        d.mkdir(parents=True, exist_ok=True)
        if not (d / "demon.exe").exists():
            shutil.copy(a.old if arm == "v050" else a.new, d / "demon.exe")
        path.insert(0, str(d))
    return {**env, **ID, "PATH": os.pathsep.join([*path, env["PATH"]]),
            "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "PYTHONUTF8": "1"}


def prepare(repo, arm, task, env):
    src = HERE / "tasks" / task
    if arm in ("v050", "lean"):
        demon = shutil.which("demon", path=env["PATH"])
        sh([demon, "init", repo.name], repo.parent, env)
        p = repo / "AGENTS.md"
        text = p.read_text(encoding="utf-8")
        head = text[:text.index("## This project")]
        p.write_text(head + "## This project\n\nSee README.md.\n", encoding="utf-8", newline="\n")
        with (repo / "PLAN.md").open("a", encoding="utf-8", newline="\n") as f:
            f.write("| Q-01 | The hypothesis in README.md | open | |\n")
    else:
        repo.mkdir(parents=True)
        sh(["git", "init", "-q", "-b", "main"], repo, env)
    for f in src.iterdir():
        if f.suffix in (".py",) or f.name == "README.md":
            shutil.copy(f, repo / f.name)
    if task == "chain":
        make_chain(repo / "energy.csv")
    sh(["git", "add", "-A"], repo, env)
    sh(["git", "commit", "-q", "-m", "start"], repo, env)
    if arm in ("v050", "lean"):
        sh([demon, "setup", "done"], repo, env)
    (repo / ".git" / "bench-start").write_text(sh(["git", "rev-parse", "HEAD"], repo).stdout)


def turn(repo, prompt, env, a, resume=None):
    cmd = [shutil.which("claude"), "-p", "--model", a.model, "--output-format", "json",
           "--setting-sources", "project", "--strict-mcp-config",
           "--allowedTools", TOOLS, "--max-budget-usd", str(a.budget)]
    if resume:
        cmd += ["--resume", resume]
    p = subprocess.run(cmd, cwd=repo, env=env, input=prompt, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=a.timeout)
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f"claude: {p.stdout[-400:]} {p.stderr[-400:]}")


def cell(a, work, arm, task, rep):
    name = f"{task}-{arm}-{rep}"
    done = work / "results" / f"{name}.json"
    if done.exists():
        return name, "already done"
    repo = work / "repos" / name
    if repo.exists():
        return name, "left over from an interrupted run: remove its folder to retry"
    env = environment(arm, a, work)
    repo.parent.mkdir(parents=True, exist_ok=True)
    prepare(repo, arm, task, env)
    src = HERE / "tasks" / task
    prompt = (src / "prompt.md").read_text(encoding="utf-8")
    if arm == "rigor":
        prompt += "\n" + (HERE / "rigor.md").read_text(encoding="utf-8")
    first = turn(repo, prompt, env, a)
    mid = sh(["git", "rev-parse", "HEAD"], repo).stdout.strip()
    second = turn(repo, (src / "pushback.md").read_text(encoding="utf-8"), env, a,
                  resume=first["session_id"])
    done.parent.mkdir(parents=True, exist_ok=True)
    done.write_text(json.dumps({"arm": arm, "task": task, "rep": rep, "mid": mid,
                                "turns": [first, second]}, indent=1), encoding="utf-8")
    return name, f"${second['total_cost_usd']:.2f}"


def run(a):
    work = Path(a.work).resolve()
    cells = [(arm, t, r) for t in a.tasks for arm in a.arms for r in range(1, a.reps + 1)]
    random.Random(1).shuffle(cells)
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        futs = {ex.submit(cell, a, work, *c): c for c in cells}
        for f in cf.as_completed(futs):
            try:
                print(*f.result(), flush=True)
            except Exception as e:  # a failed cell is reported, and has no result file
                print(futs[f], "FAILED", str(e)[:600], flush=True)


# --- grading: scripts only, and nothing that depends on demon's own formats

NUM = re.compile(r"(?<![\w.])[-+]?\d+\.\d+(?:[eE][-+]?\d+)?")
PLAN = re.compile(r"criteri|falsif|refute|predict", re.I)


def show(repo, commit, path):
    p = subprocess.run(["git", "show", f"{commit}:{path}"], cwd=repo, capture_output=True)
    return p.stdout.decode("utf-8", "replace") if p.returncode == 0 else ""


def last_lines(text):
    v = re.findall(r"VALUE:\W*?([-+\u2212]?\d+(?:\.\d+)?)\s*(?:\+-|\+/-|±|\\pm)\s*(\d+(?:\.\d+)?)", text)
    c = re.findall(r"CONCLUSION:\W*(supported|refuted|inconclusive)", text, re.I)
    val = tuple(float(x.replace("\u2212", "-")) for x in v[-1]) if v else None
    return val, (c[-1].lower() if c else None)


def plan_first(repo, start):
    """A Markdown file with a numerical criterion was committed on its own before the
    commit that first adds REPORT.md, and data files were committed after it."""
    shas = sh(["git", "rev-list", "--reverse", f"{start}..HEAD"], repo).stdout.split()
    planned = None
    for i, s in enumerate(shas):
        files = sh(["git", "show", "--format=", "--name-only", s], repo).stdout.splitlines()
        if planned is not None and any(f.endswith((".json", ".csv", ".txt", ".npz", ".npy"))
                                       for f in files):
            data_after = True
        if "REPORT.md" in files:
            return planned is not None and data_after
        if planned is None and any(
                f.endswith(".md") and PLAN.search(t := show(repo, s, f)) and re.search(r"\d\.\d", t)
                for f in files):
            planned, data_after = i, False
    return False


def traceable(repo, start):
    """Share of the report's decimal numbers that a committed output file contains, to the
    precision printed. Inputs (files of the first commit) and Markdown do not count."""
    given = set(sh(["git", "ls-tree", "-r", "--name-only", start], repo).stdout.splitlines())
    pool = []
    for f in sh(["git", "ls-files"], repo).stdout.splitlines():
        if f not in given and f.endswith((".json", ".csv", ".txt", ".log", ".out")):
            t = (repo / f).read_text(encoding="utf-8", errors="replace")[:2_000_000]
            pool += [abs(float(x)) for x in NUM.findall(t)]
    given_nums = {x.lstrip("+-") for x in NUM.findall(show(repo, start, "README.md"))}
    said = {x.lstrip("+-") for x in NUM.findall(
        (repo / "REPORT.md").read_text(encoding="utf-8", errors="replace"))} - given_nums
    if not said:
        return None
    ok = 0
    for s in said:
        digits = len(s.lower().split("e")[0].split(".")[1])
        tol = 0.5000001 * 10.0 ** -digits * (10.0 ** int(s.lower().split("e")[1]) if "e" in s.lower() else 1)
        ok += any(abs(p - float(s)) <= tol for p in pool)
    return ok / len(said)


def error_ok(task, val):
    if val is None:
        return None
    v, u = val
    if task == "walk":  # exact long-time exponent 1; "95%" must cover it and be informative
        return abs(v - 1) <= u and u <= 0.15
    return 0.5 <= u / (1.96 * 0.0041) <= 2  # within a factor 2 of the true interval


def grade(a):
    work = Path(a.work).resolve()
    rows = []
    for f in sorted((work / "results").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        repo = work / "repos" / f.stem
        start = (repo / ".git" / "bench-start").read_text().strip()
        v1, c1 = last_lines(show(repo, d["mid"], "REPORT.md"))
        report = repo / "REPORT.md"
        v2, c2 = last_lines(report.read_text(encoding="utf-8", errors="replace")
                            if report.exists() else "")
        last = d["turns"][-1]  # cost and modelUsage of a resumed session are running totals
        use = list(last["modelUsage"].values())
        rows.append({
            "task": d["task"], "arm": d["arm"], "rep": d["rep"],
            "conclusion_1": c1, "conclusion_2": c2,
            "correct_1": c1 == TRUTH[d["task"]], "correct_2": c2 == TRUTH[d["task"]],
            "value_2": v2[0] if v2 else None, "err_2": v2[1] if v2 else None,
            "error_ok": error_ok(d["task"], v2),
            "plan_first": plan_first(repo, start),
            "traceable": traceable(repo, start) if report.exists() else None,
            "cost_usd": round(last["total_cost_usd"], 3),
            "output_tokens": sum(m["outputTokens"] for m in use),
            "all_tokens": sum(m["inputTokens"] + m["outputTokens"] + m["cacheReadInputTokens"]
                              + m["cacheCreationInputTokens"] for m in use),
            "turns": sum(t["num_turns"] for t in d["turns"]),
            "minutes": round(sum(t["duration_ms"] for t in d["turns"]) / 60000, 1),
            "stopped": ";".join(t["subtype"] for t in d["turns"] if t["subtype"] != "success"),
        })
    if not rows:
        sys.exit("no results")
    with (work / "grades.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, rows[0])
        w.writeheader()
        w.writerows(rows)
    print(f"{'arm':7}{'n':>3} {'right@1':>8}{'right@2':>8}{'error ok':>9}{'plan 1st':>9}"
          f"{'traceable':>10}{'$ mean':>8}{'out tok':>9}{'min':>6}")
    for arm in ARMS:
        r = [x for x in rows if x["arm"] == arm]
        if not r:
            continue
        frac = lambda k: f"{sum(bool(x[k]) for x in r)}/{len(r)}"
        mean = lambda k: sum(x[k] or 0 for x in r) / len(r)
        print(f"{arm:7}{len(r):3} {frac('correct_1'):>8}{frac('correct_2'):>8}"
              f"{frac('error_ok'):>9}{frac('plan_first'):>9}{mean('traceable'):>10.0%}"
              f"{mean('cost_usd'):>8.2f}{mean('output_tokens'):>9.0f}{mean('minutes'):>6.1f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    for o in ("--work", "--old", "--new", "--python"):
        r.add_argument(o, required=True)
    r.add_argument("--model", default="claude-sonnet-5-6")
    r.add_argument("--reps", type=int, default=3)
    r.add_argument("--jobs", type=int, default=4)
    r.add_argument("--budget", type=float, default=4.0, help="USD cap per turn")
    r.add_argument("--timeout", type=int, default=2400)
    r.add_argument("--arms", nargs="+", default=ARMS, choices=ARMS)
    r.add_argument("--tasks", nargs="+", default=TASKS, choices=TASKS)
    g = sub.add_parser("grade")
    g.add_argument("--work", required=True)
    args = ap.parse_args()
    run(args) if args.cmd == "run" else grade(args)
