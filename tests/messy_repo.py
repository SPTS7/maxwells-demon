"""A synthetic grown research repository for the adopt tests.

Import as `from messy_repo import build_messy_repo, mapping_yaml` (tests/ is on sys.path).
The project is invented: the return exponent of a simple random walk. Every name in it
is made up. Five commits with fixed dates, so hashes depend only on the git version and
the identity in the environment."""

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Messy:
    root: Path
    c_prereg: str
    c_results: str
    c_amend: str
    base: str


def _git(root: Path, *args: str, env: dict | None = None) -> str:
    proc = subprocess.run(
        ["git", "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args],
        cwd=root, capture_output=True, text=True, encoding="utf-8", env=env)
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout.strip()


def _write(root: Path, rel: str, text: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")


def _commit(root: Path, day: str, subject: str) -> str:
    env = dict(os.environ)
    env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = f"{day}T12:00:00+00:00"
    _git(root, "add", "-A", env=env)
    _git(root, "commit", "-q", "--no-verify", "-m", subject, env=env)
    return _git(root, "rev-parse", "HEAD")


_RULE_TOPICS = [
    "Always run the unit tests before trusting a new simulation result.",
    "Never change the random seed policy without writing it down in the history file.",
    "Report every exponent with a one-standard-error uncertainty and the fit window used.",
    "Keep the walker code free of global state; pass the generator explicitly.",
    "Do not delete old notes; move them to the outdated folder with a short reason.",
    "Plots go next to the script that made them, never into the repository root.",
    "When a fit window changes after seeing data, record it as an amendment, not an edit.",
    "Prefer open boundaries; periodic boundaries make returns trivially frequent.",
    "Every claim in the ledger names the run folder that supports it.",
    "Write the expected value before running the analysis, not after.",
    "Long runs must print progress at most once per minute to keep logs readable.",
    "Treat a result as provisional until a second seed reproduces it within errors.",
]


def _claude_md() -> str:
    parts = ["# Working rules for assistants\n",
             "These rules grew over months of work on the walk project. Read all of them.\n"]
    n = 0
    while sum(len(p) for p in parts) < 13_000:
        topic = _RULE_TOPICS[n % len(_RULE_TOPICS)]
        parts.append(f"\n## Rule {n + 1}\n\n{topic} This applies to every session, "
                     f"including short ones, and to every helper that edits files here. "
                     f"If a rule seems to conflict with another, ask before acting and "
                     f"note the answer in the history file under today's date.\n")
        n += 1
    return "".join(parts)


LEDGER_C1 = """# Research ledger

## 1. Conventions

Uncertainties are one standard error. Times are in walker steps.
The return exponent alpha is defined by P(first return at t) ~ t^(-alpha).

## 2. Preregistrations

## 4. Claims
"""

PREREG = """### 2a. PR-1 return exponent

Question: how fast does the first-return probability of a simple walk decay?
Method: 10^6 walks of 10^4 steps, open boundaries, fit window t in [10, 1000].
Prediction: alpha = 1.50 +/- 0.05
Stop rule: one run per seed, two seeds.

"""

AMENDMENT = """### 2a-A1. Amendment 1 to PR-1 (results seen)

The fit window is narrowed to t in [20, 1000] because the first decade bends.
Written after the first run was analysed.

"""

CLAIMS = """
### 4.1 [CONFIRMED] Return exponent alpha = 1.52

alpha = 1.52 +/- 0.03 from 10^6 walks (run folder 2025-01-decay).

### 4.2 [CONFIRMED] The mean return time diverges

The running mean grows without bound with the cutoff, as expected for alpha < 2.

### 4.3 [REFUTED] The exponent depends on the step-length spread

Three spreads gave the same alpha within errors.

### 4.4 [OPEN] The finite-size plateau scales linearly with system size

Not yet measured.
"""

PLAN_C1 = """# Research plan

We want to know two things. First, how fast does the probability that a walker
has not yet come back to the origin decay with time? Second, how does the plateau
seen in finite systems scale with the system size?

## Decision 2025-01-10: use open boundaries

Periodic boundaries make returns trivially frequent and hide the exponent.
"""

PLAN_C3 = """
## Decision 2025-02-03: freeze scope

The first question is answered well enough; no new step distributions.
"""

HISTORY_C1 = """# History

## 2025-01-10 project start

Set up the walker code and the ledger.
"""

HISTORY_C3 = """
## 2025-02-03 first results

Exponent measured; three claims recorded.
"""

HISTORY_C5 = """
## 2025-03-09 paper draft

Started a short paper on the exponent.
"""


def build_messy_repo(path: Path) -> Messy:
    root = Path(path)
    root.mkdir(parents=True, exist_ok=True)
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "core.autocrlf", "false")
    _git(root, "config", "commit.gpgsign", "false")

    _write(root, "LEDGER.md", LEDGER_C1)
    _write(root, "RESEARCH_PLAN.md", PLAN_C1)
    _write(root, "HISTORY.md", HISTORY_C1)
    _write(root, "CLAUDE.md", _claude_md())
    _write(root, "README.md", "# toymodel\n\nRandom walks and their return times.\n")
    _write(root, "pyproject.toml",
           '[project]\nname = "toymodel"\nversion = "0.1.0"\nrequires-python = ">=3.12"\n')
    _write(root, ".gitignore", "__pycache__/\n*.pyc\n.venv/\n")
    _write(root, "src/toymodel/__init__.py", "")
    _write(root, "src/toymodel/sim.py",
           "import random\n\n\ndef walk(steps: int, rng: random.Random) -> list[int]:\n"
           "    x, out = 0, []\n    for _ in range(steps):\n"
           "        x += rng.choice((-1, 1))\n        out.append(x)\n    return out\n")
    _write(root, "tests/test_sim.py",
           "import random\n\nfrom toymodel.sim import walk\n\n\ndef test_length():\n"
           "    assert len(walk(10, random.Random(0))) == 10\n")
    _write(root, "docs/theory/derivation.md",
           "# Derivation\n\nThe generating function gives alpha = 3/2 in one dimension.\n")
    _write(root, "docs/Notas de reunião/résumé final.md",
           "# Résumé final\n\nReunião de janeiro: decidimos usar fronteiras abertas.\n")
    _write(root, "outdated/PATHS.md", "# Paths\n\nOld layout notes; no longer accurate.\n")
    _commit(root, "2025-01-10", "start the walk project")

    ledger = LEDGER_C1.replace("## 4. Claims", PREREG + "## 4. Claims")
    _write(root, "LEDGER.md", ledger)
    _write(root, "docs/research/work/2025-01-decay/notes.md",
           "# Decay run\n\nTwo seeds, open boundaries.\n")
    _write(root, "docs/research/work/2025-01-decay/run.py",
           "SEEDS = (1, 2)\nSTEPS = 10_000\n")
    c_prereg = _commit(root, "2025-01-14", "preregister the return exponent")

    ledger += CLAIMS
    _write(root, "LEDGER.md", ledger)
    _write(root, "docs/research/work/2025-01-decay/result.json",
           '{"alpha": 1.52, "alpha_err": 0.03}\n')
    _write(root, "docs/research/work/2025-02-scaling/notes.md",
           "# Scaling\n\nPlateau looks linear in L; only three sizes so far.\n")
    _write(root, "HISTORY.md", HISTORY_C1 + HISTORY_C3)
    _write(root, "RESEARCH_PLAN.md", PLAN_C1 + PLAN_C3)
    c_results = _commit(root, "2025-02-03", "first results")

    ledger = ledger.replace("## 4. Claims", AMENDMENT + "## 4. Claims")
    _write(root, "LEDGER.md", ledger)
    c_amend = _commit(root, "2025-03-02", "amend the fit window")

    _write(root, "HISTORY.md", HISTORY_C1 + HISTORY_C3 + HISTORY_C5)
    _write(root, "paper_x/main.tex",
           "\\documentclass{article}\n\\begin{document}\nReturn exponent.\n\\end{document}\n")
    _write(root, "paper_x/figs/fig1.py", "# draws the survival curve\n")
    _write(root, "paper_x/research/extra.md", "# Extra\n\nPlateau sizes for the paper.\n")
    _write(root, ".claude/agents/verifier.md",
           "---\nname: verifier\n---\nCheck each claim. Search the literature with "
           "mcp__paperfinder__search before saying anything is new.\n")
    base = _commit(root, "2025-03-09", "paper draft")
    return Messy(root=root, c_prereg=c_prereg, c_results=c_results, c_amend=c_amend,
                 base=base)


def _span(lines: list[str], start: str, stop: str) -> tuple[int, int]:
    """1-based inclusive range from the line starting with `start` up to the line before
    the one starting with `stop`, trailing blank lines dropped."""
    a = next(i for i, x in enumerate(lines) if x.startswith(start))
    b = next(i for i, x in enumerate(lines) if i > a and x.startswith(stop))
    while b > a + 1 and not lines[b - 1].strip():
        b -= 1
    return a + 1, b


def mapping_yaml(m: Messy) -> str:
    """The canonical mapping for the messy repository, as YAML text."""
    text = _git(m.root, "show", f"{m.base}:LEDGER.md")
    lines = text.split("\n")
    pa, pb = _span(lines, "### 2a. PR-1", "### 2a-A1.")
    aa, ab = _span(lines, "### 2a-A1.", "## 4. Claims")
    return f"""version: 1
name: toy-walk
status_map: {{CONFIRMED: measured, REFUTED: refuted, OPEN: open}}
questions:
  - id: Q-01
    question: How fast does the first-return probability of a walk decay?
  - id: Q-02
    question: How does the finite-size plateau scale with system size?
studies:
  - id: S-001
    slug: decay
    question: Q-01
    status: on-hold
    why: Preregistered and measured before the import; amended after results.
  - id: S-002
    slug: scaling
    question: Q-02
    status: dropped
    why: Only three sizes were run before the scope was frozen.
batches:
  - id: B1
    title: monoliths
    entries:
      - from: LEDGER.md
        action: split
        reason: one file held conventions, the preregistration and all claims
        sections:
          - kind: claim
            heading: '^### (?P<alias>4\\.\\d+) \\[(?P<label>[A-Z]+)\\] (?P<statement>.+)$'
            alias_prefix: 'ledger '
        parts:
          - kind: prereg
            study: S-001
            lines: [{pa}, {pb}]
          - kind: amendment
            study: S-001
            results_seen: true
            lines: [{aa}, {ab}]
      - from: RESEARCH_PLAN.md
        action: split
        reason: decisions were kept as sections of the plan
        sections:
          - kind: decision
            heading: '^## Decision (?P<date>\\d{{4}}-\\d{{2}}-\\d{{2}}): (?P<title>.+)$'
      - from: HISTORY.md
        action: split
        reason: the history is a dated log
        sections:
          - kind: log
            heading: '^## (?P<date>\\d{{4}}-\\d{{2}}-\\d{{2}})'
  - id: B2
    title: work
    entries:
      - from: 'docs/research/work/2025-01-decay/**'
        action: move
        to: studies/S-001-decay/notes/
        reason: working notes and code of the decay study
      - from: 'docs/research/work/2025-02-scaling/**'
        action: move
        to: studies/S-002-scaling/notes/
        reason: working notes of the scaling study
      - from: 'docs/theory/**'
        action: move
        to: studies/S-001-decay/notes/theory/
        reason: the derivation behind the predicted exponent
      - from: 'docs/Notas de reunião/**'
        action: archive
        reason: meeting notes; their decisions are in the plan
      - from: 'outdated/**'
        action: archive
        reason: already marked outdated by the authors
  - id: B3
    title: paper and harness
    entries:
      - from: paper_x/main.tex
        action: move
        to: papers/paper-x/manuscript/main.tex
        reason: the paper draft
      - from: 'paper_x/figs/**'
        action: move
        to: papers/paper-x/figures/
        reason: figure scripts of the paper
      - from: 'paper_x/research/**'
        action: move
        to: studies/S-002-scaling/notes/paper/
        reason: scaling notes written for the paper
      - from: CLAUDE.md
        action: archive
        reason: old assistant rules; demon writes its own
      - from: '.claude/agents/**'
        action: archive
        reason: old agent definitions; demon generates its own
      - from: 'src/**'
        action: keep
        reason: the simulation package
      - from: 'tests/**'
        action: keep
        reason: tests of the simulation package
      - from: pyproject.toml
        action: keep
        reason: package metadata
      - from: README.md
        action: keep
        reason: the project readme
      - from: .gitignore
        action: keep
        reason: ignore rules
"""
