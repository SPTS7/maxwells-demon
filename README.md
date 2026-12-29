<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo/lockup/maxwells-demon-lockup-on-dark.svg">
    <img src="assets/logo/lockup/maxwells-demon-lockup.svg" alt="maxwells-demon" width="480">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/SPTS7/maxwells-demon/actions/workflows/tests.yml"><img src="https://github.com/SPTS7/maxwells-demon/actions/workflows/tests.yml/badge.svg?branch=main" alt="tests"></a>
  <a href="https://github.com/SPTS7/maxwells-demon-demo/actions/workflows/demon-check.yml"><img src="https://github.com/SPTS7/maxwells-demon-demo/actions/workflows/demon-check.yml/badge.svg?branch=main" alt="demo: demon check"></a>
  <a href="https://github.com/SPTS7/maxwells-demon/tags"><img src="https://img.shields.io/github/v/tag/SPTS7/maxwells-demon?sort=semver&label=release" alt="latest release"></a>
  <img src="https://img.shields.io/badge/python-3.12%2B-blue" alt="Python 3.12+">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/SPTS7/maxwells-demon" alt="MIT licence"></a>
  <img src="https://img.shields.io/badge/agents-Claude%20Code%20%7C%20Gemini%20CLI%20%7C%20Antigravity%20%7C%20OpenCode%20%7C%20pi%20%7C%20AGENTS.md-informational" alt="supported agents">
</p>

# maxwells-demon

**A command-line tool (`demon`) that makes AI-assisted physics research follow the scientific
method — enforced by code, not by prompts.**

Language-model agents are good at writing plausible prose. Physics needs more than that: a
prediction stated before the result, a run anyone can repeat, and every number in the paper
traceable to the data that produced it. `demon` turns those habits into checks that refuse to
pass when they are broken:

- **Predictions are locked before the run.** A preregistration is hashed and committed; editing
  it later is reported, and confirmatory runs need a locked study and a clean tree.
- **Every run is recorded.** Code commit, parameters, environment and output hashes; anyone can
  re-run it with `demon run --verify <run_id>` and get the same bytes.
- **Every number in the paper is checked.** A result is written `1.23 [C-0001]`; `demon check`
  compares it with the claim, and the claim with the exact place in the run's output it was read
  from (`result.json#fit.alpha`). Untagged result numbers are reported.
- **A person signs off.** One independent reviewer audits each paper with the studies and claims
  behind it; a human types `demon approve` once, and only then is the paper exported.
- **The model does the work.** One role, three short skills and a 200-word standing prompt. `demon`
  records and checks; it does not teach a capable model statistics or split it into a team.
- **Markdown in, LaTeX out.** You write in Markdown; `demon export` builds a standalone companion
  folder with a LaTeX draft.

It works with the agent you already use (Claude Code, Gemini CLI, Antigravity, OpenCode, pi, or any tool that
reads `AGENTS.md`), and it can import an existing research repository.

> **Status:** pre-1.0 (current release in the badge above). The project layout may still change;
> `demon migrate` upgrades existing projects. Feedback and issues are welcome.

**Contents:** [Proof](#proven-on-a-real-problem) ·
[Install](#install) · [Quick start](#quick-start) · [Agents](#using-it-with-your-agent) ·
[Life cycle](#life-cycle) · [Commands](#commands) · [Importing a repository](#importing-an-existing-repository) ·
[Papers](#papers) · [Literature](#literature) · [Harnesses](#harnesses) · [Limits](#limits) ·
[Licence](#licence)

## Proven on a real problem

[maxwells-demon-demo](https://github.com/SPTS7/maxwells-demon-demo) runs the whole life cycle on the 2D Ising model, where the exact
answers are known. Every number in its paper is tied to a locked preregistration, a recorded
run, a review and a human approval, and `demon check` passes on the result.

| Study | Prediction, locked before the run | Verdict |
|---|---|---|
| S-001 | The Binder-cumulant crossing gives T_c within 0.010 of the exact 2.2692 for L <= 32 | Supported: T_c = 2.2675 ± 0.0013 (statistical) |
| S-002 | Mean-field theory: the slope of log<abs m> against log L at T_c is -1 | Refuted: slope -0.1238, 95% interval -0.1294 to -0.1199 |
| S-003 | None. Exploratory look at the susceptibility peak | Confirms nothing; no claim |

- S-002 is a refutation, and it went through review, approval and the paper like a supported result.
- S-003 is exploratory. The tool refused to let it back a claim: a claim sourced from its run is
  caught by `demon check` and stopped by the pre-commit hook.
- [TAMPER.md](https://github.com/SPTS7/maxwells-demon-demo/blob/main/TAMPER.md) lists the attempts to cheat the rules (edit a locked
  prediction, forge the lock hash, run on a dirty tree, change a number in the manuscript, back a
  claim with an exploratory run). Every one was refused or caught.
- [FRICTION.md](https://github.com/SPTS7/maxwells-demon-demo/blob/main/FRICTION.md) lists the 11 problems the demo found in the tool.
  All 11 are fixed: 10 in 0.3.0, and F-11 in 0.3.1.
- Both confirmatory runs reproduce bit for bit with `demon run --verify <run_id>`, and the
  figures reproduce byte for byte.
- The paper is [paper/ising-demo.pdf](https://github.com/SPTS7/maxwells-demon-demo/blob/main/paper/ising-demo.pdf).
- The demo was last re-proved with maxwells-demon 0.3.1.

The uncertainties are statistical only. The claims say so, and the finite-size error of S-001 is
not estimated.

## Install

Prerequisites:

- Python >= 3.12 and git. `uv` installs a suitable Python itself.
- `uv` (recommended) or `pip`.
- Optional: `poppler-utils` (`pdftotext`), to match literature PDFs by content.
- Optional: `latexmk` and a TeX distribution, to build the LaTeX draft that `demon export` writes.
- Optional: GPG or SSH signing, for signed approvals (see [Limits](#limits)).

Debian/Ubuntu:

```bash
sudo apt install git poppler-utils latexmk texlive-latex-recommended
curl -LsSf https://astral.sh/uv/install.sh | sh
```

macOS (Homebrew):

```bash
brew install git uv poppler
brew install --cask mactex-no-gui
```

Install `demon`:

```bash
uv tool install git+https://github.com/SPTS7/maxwells-demon
# or: pip install git+https://github.com/SPTS7/maxwells-demon
```

Nothing is pinned by default. To pin a release, add its tag:
`uv tool install git+https://github.com/SPTS7/maxwells-demon@v0.6.0`.

Check it:

```bash
demon --version
```

Upgrade with `uv tool upgrade maxwells-demon`, then run `demon migrate` in each project
(`--dry-run` shows the plan). Projects made by an older demon keep working until then; `demon check`
warns when they are behind. A tool installed from a pinned tag does not move: reinstall with
`uv tool install --force git+https://github.com/SPTS7/maxwells-demon@<tag>`.

Uninstall with `uv tool uninstall maxwells-demon` (or `pip uninstall maxwells-demon`). Projects are
plain git repositories and stay as they are.

From a checkout, for development:

```bash
git clone https://github.com/SPTS7/maxwells-demon
cd maxwells-demon
uv sync
uv run pytest -m "not slow"
uv tool install .
```

## Quick start

```bash
demon init my-project --author "Your Name <you@example.com>"   # 1. project, git repo, hooks, harness files
cd my-project && claude          # 2. the agent interviews you and writes PLAN.md (Q-01)
demon new study first --question Q-01    # 3. creates studies/S-001-first/
$EDITOR studies/S-001-first/prereg.md    # 4. hypothesis, predictions, falsification criterion
git add -A && git commit -m "prereg"     # 5. a locked study needs a clean tree
#                                        # 6. ask the agent to have `reviewer` read S-001
demon lock S-001                         # 7. commits the lock; the prereg hash is now the proof
```

`--author` is optional; without it the first commit uses your global git identity. Step 2 is an
agent session: the agent runs `demon setup done` itself when the interview is over. With another
harness, open the folder in your tool and ask the agent to follow `setup.md` of the `demon` skill; see
[Using it with your agent](#using-it-with-your-agent). `demon lock` refuses a prediction or
falsification criterion that contains no number.

Or clone the demo and run `demon check`:

```bash
git clone https://github.com/SPTS7/maxwells-demon-demo
cd maxwells-demon-demo && demon check
```

It prints `0 errors, 0 warnings`. Then `demon run --verify <run_id>` re-runs a confirmatory run at
its own commit (the demo README lists the two run IDs).

## Using it with your agent

Set `harnesses` in `.demon/config.yaml` (a list; `demon init` starts with `claude-code`), run
`demon sync`, and open the project folder in your tool. `demon sync` writes the files in the
[table below](#harnesses). In every harness you speak plainly (see
[Just say what you want](#just-say-what-you-want)). Facts about each tool are in
[docs/harnesses.md](docs/harnesses.md).

### Claude Code (`claude-code`)

`demon sync` writes the managed block of `AGENTS.md` (with a `CLAUDE.md` that points to it), skills
in `.claude/skills/`, roles as subagents in `.claude/agents/`, MCP servers in `.mcp.json`, and
`demon hook` entries in `.claude/settings.json`. Run `claude` in the project; the session opens the
setup conversation. This is the only harness with hooks.

### Gemini CLI (`gemini-cli`)

Gemini CLI reads `GEMINI.md`, not `AGENTS.md`, so `demon sync` adds `AGENTS.md` to `context.fileName`
in `.gemini/settings.json`. It also writes skills in `.gemini/skills/`, roles as `role-<name>`
skills, and MCP servers under `mcpServers` in `.gemini/settings.json`. No hooks. Run `gemini` in the
project and ask it to follow `setup.md` of the `demon` skill.

Its documentation says Gemini CLI was succeeded by the Antigravity CLI (`agy`) on 2026-06-18; the
adapter stays for projects still on it.

### Antigravity (`antigravity`)

Antigravity reads `AGENTS.md` unprompted. `demon sync` writes skills in `.agents/skills/`, roles as
`role-<name>` skills, and MCP servers in `.agents/mcp_config.json` (servers that need env vars are
printed as notes instead). No hooks. Run `agy` in the project and ask it to follow `setup.md` of the `demon` skill.

### OpenCode (`opencode`)

OpenCode reads `AGENTS.md` unprompted. `demon sync` writes skills in `.opencode/skills/`, roles as
`role-<name>` skills, and MCP servers under `mcp.servers` in `opencode.json`. If your
`opencode.json` uses the flat V1 `mcp` shape, or you only have an `opencode.jsonc`, demon does not
edit it and prints the servers as notes. No hooks. Run `opencode` in the project and ask it to follow
`setup.md` of the `demon` skill.

### pi (`pi`)

pi reads `AGENTS.md` without any setup. `demon sync` writes skills in `.pi/skills/`, roles as
`role-<name>` skills (pi has no subagents), and MCP servers in `.pi/mcp.json`. pi loads `.pi/skills`
and `.pi/mcp.json` only after you trust the project, so answer the prompt when you run `pi` (or run
`/trust`). No hooks. Then ask it to follow `setup.md` of the `demon` skill.

### Any tool that reads `AGENTS.md` (`generic`)

`demon sync` writes the `AGENTS.md` block, skills in `.agents/skills/` and roles as `role-<name>`
skills. MCP servers are printed as notes for you to configure by hand. No hooks. Open the project
in your tool and ask it to follow `setup.md` of the `demon` skill.

## Just say what you want

In an agent session you never need to type `demon` commands: the agent
runs them itself (only `demon approve` stays yours; it prints that line
ready to paste). Say "test whether the avalanche exponent depends on lattice size" and it opens
a study, writes the preregistration and locks it; say "I dropped two PDFs in
literature/refs" and it runs `demon refs` and summarises them. Each reply that changes the
project ends with `Next:` and the step `demon status` suggests. The commands below are what it
runs for you.

## Life cycle

1. `demon init <name> [--author "Name <email>"]` creates a project (git repo, pre-commit hook running `demon check --fast`,
   harness files). Open an agent session in it: the agent interviews you, writes the
   `## This project` block of `AGENTS.md` and the first `PLAN.md` questions (`Q-01`), then
   `demon setup done`. Without `--author`, the first commit uses your global git identity
   (printed after init); `--author` writes it into the new repository's local config first.
2. `demon new study <slug> --question Q-01` (commits the generated folder), then fill in
   `prereg.md` (hypothesis, predictions, falsification). Lock refuses a Predictions or
   Falsification criterion section that contains no number.
3. An independent reviewer reads the draft (`demon new review S-001`); `demon lock` asks for a passed
   review. `demon lock S-001` then commits `prereg.md` and `study.yaml`. The prereg hash is now the proof of
   precedence; later changes go in amendments locked with `demon lock S-001 --amendment <file>`.
4. `demon run S-001 -- <cmd>` makes a confirmatory run (clean tree, cached, provenance recorded,
   locked amendments noted). Use `--exploratory` to look around; it never confirms anything.
   The script reads its parameters from the JSON file named by `DEMON_PARAMS` and must write its
   outputs into the directory `DEMON_RUN_DIR`; files written anywhere else are not recorded.
   What the command prints (stdout and stderr) is committed as `console.log` in the run folder; off a
   terminal, as with an agent, only the last 40 lines are shown. A log over `large_file_bytes` stays
   in `.demon/store/`. `--explore` runs keep one too.
5. Write `verdict.md`, commit it, and `demon study close S-001 --verdict supported` (or `refuted`,
   `inconclusive`).
6. `demon new claim "<statement>" --run <run_id> --value "x=result.json#fit.x+-fit.x_err"` reads the
   values from the run's JSON output and records where each came from; commit it. A claim holds exactly
   the run's number, and a measured value typed by hand fails the check.
7. Quote numbers in papers as `1.23 [C-0001]` (see [Papers](#papers)). A draft may quote a claim
   before it is approved; `demon check` warns.
   Before drafting, fill `papers/<slug>/story.md`: the question, the answer in one sentence, why it
   matters, the limits, and where each claim goes (main article, supplement, left out). `demon check`
   warns about a draft that is ahead of this page. Four readers help, each starting fresh and seeing
   only what its job needs: `referee` (the page, before drafting), then `outsider` (the article alone),
   `source-checker` (citations) and `reviewer` (the evidence). Only the last is required.
8. `demon new review <paper>`: an independent reviewer reads the paper, its claims and its studies.
   After fixes, the next review lists only what changed and the earlier findings.
9. `demon approve <paper>` (a person, in a terminal) signs off the paper and every claim and study
   it lists. The screen shows each study's prediction, verdict and outputs. Any later edit needs a
   fresh review and approval.
10. `demon check` verifies it all. Editing a locked prediction is reported as `prereg-integrity`.

To look around before any of this, `demon run --explore -- <cmd>` records a run in `explore/` with
its commit, uncommitted diff and outputs. It needs no study, and no check lets it back a claim.

Two settings under `review` in `.demon/config.yaml` make this stricter:

| Setting | Values |
|---|---|
| `policy` | `paper` (new projects): one review and one approval per paper. `each`: every study and claim is reviewed and approved on its own, through `demon study analysed`, `reviewed` and `close`. `demon migrate` writes `each` into projects made before 0.6, so their rules do not change until you change the key. |
| `prereg` | `required` (new projects): `demon lock` refuses a preregistration that has no passed review of its present text. `optional` (projects without the key): the review is up to you. |

Each review records whether a person or a model wrote it (`by`, `reviewer`).

## Commands

| Command | Purpose |
|---|---|
| `demon init <name> [--author "Name <email>"]` | Create a project in `./<name>`; `--author` sets the project's git identity before the first commit |
| `demon setup done` | Mark the setup conversation finished |
| `demon new study\|claim\|decision\|review\|summary\|paper` | Create a record (`summary <key> --type <t> [--abstract-only]`, `paper <slug> [--study S-001]…`) |
| `demon lock <study> [--amendment F]` | Lock a preregistration or amendment |
| `demon run <study> [--exploratory] [--no-cache] -- <cmd>` | Run with provenance |
| `demon run --explore -- <cmd>` | Record a run outside any study; it never backs a claim |
| `demon run --verify <run_id>` | Re-run a recorded run at its own commit (temporary git worktree; any checkout with the full history) and compare output hashes; records nothing, leaves your working tree alone |
| `demon study close <study> --verdict <v>` | Close a study (`supported`, `refuted`, `inconclusive`) |
| `demon study analysed\|reviewed <study>` | The two extra steps of `policy: each` |
| `demon approve <paper>` | Human sign-off (interactive only); also takes a study or claim |
| `demon check [--fast] [--full]` | Run the deterministic rules; exit 1 on errors. `--full` prints every finding instead of a capped summary |
| `demon figure <paper> [<name>]` | Make a paper's figures from its declared runs, with provenance sidecars |
| `demon export <paper> --out <dir> [--include <glob>]… [--dry-run]` | Export an L2-reviewed paper as a standalone folder outside the project; refusals are listed together, and `--dry-run` runs every gate and writes nothing |
| `demon index` | Regenerate `claims/INDEX.md`, `library/REGISTRY.md` and `archive/INDEX.md` |
| `demon status` | Active studies, pending approvals, open decisions, and up to three `Next:` steps |
| `demon save` | Rewrite `STATE.md`, append to the monthly log |
| `demon sync [--dry-run] [--no-commit]` | Regenerate harness files (agents, skills, hooks, MCP, CI) |
| `demon adopt <path>` | Start importing an existing repository on branch `demon-adopt` (same as `demon adopt start <path>`) |
| `demon adopt guide\|inventory\|status\|report` | The agent's procedure, the file map, mapping progress, the coverage report |
| `demon adopt outline <file> [--level N] [--grep RE]` | Headings of a file at the start commit, with line ranges |
| `demon adopt show <batch>` | One batch of the mapping, for review |
| `demon adopt approve <batch>` | The user signs off a batch (interactive only) |
| `demon adopt apply [--dry-run]` | Move, archive and split as mapped, in one commit |
| `demon alias <old-id>` | Find the claim that carries an ID from before the import |
| `demon migrate [--dry-run] [--yes]` | Bring a project made by an older demon up to this one |
| `demon mcp add <preset>` | Declare an MCP server (or a custom one: `--command`/`--url`, `--capability`), then sync |
| `demon mcp list` | Declared servers and available presets |
| `demon refs [--commit]` | File PDFs dropped in `literature/refs/`, settle statuses, regenerate `WANTED.md`, `references.bib`, `summaries/INDEX.md` |
| `demon refs add --title … \| want <key> \| show <key>` | Add a reference (the command makes the key), record who wants it, show one |
| `demon refs fetch [<key>…]` | Download open-access arXiv PDFs (only with `auto_fetch_open_access: true`) |

## Importing an existing repository

1. `demon adopt <path>` (a clean git repository) makes branch `demon-adopt`; your branch is never touched.
2. Open the folder in your agent and ask it to follow `demon adopt guide`. It reads the repository and writes `.demon/adopt/mapping.yaml`: every file is moved, kept or archived; long notes are split into claims, logs and decisions (by heading, table row or list item). Anything it had to assume is listed under `pending`, and an amendment whose `results_seen` it could not learn is marked `ask`; `demon adopt status` shows both.
3. You review each batch (`demon adopt show B1` says how many records each split rule makes) and approve it yourself (`demon adopt approve B1`, typing `yes`); a batch with an `ask` is refused until it is answered, and approving B0 shows the assumed answers again.
4. `demon adopt apply` does it all in one commit (`--dry-run` first lists every new record; `--full` lifts its cap), then prints the coverage report; `demon adopt report` repeats it.
5. Review and merge the branch yourself. Nothing is deleted: originals of split files go to `archive/`, old IDs live on as claim aliases (`demon alias <old-id>`).

Apply installs demon's git pre-commit hook on the branch; the hook does nothing on branches without `.demon/`. LaTeX files move as opaque files; only Markdown is parsed.
Until apply has run, the repository has no agent hooks: the guards are `demon adopt approve`'s terminal check (an interactive terminal and a typed `yes`) and `demon adopt guide`.

## Papers

`demon new paper <slug>` creates `papers/<slug>/`: `paper.yaml` lists its studies, claims and
figures, and the Markdown manuscript lives in `manuscript/*.md`. Every result number is tagged
`1.23 [C-0001]` and `demon check` compares it with the claim; parameters and definitions go in
`untagged_ok`. `demon figure <slug>` runs each figure script on the declared confirmatory runs
only and records hashes in `figures/<name>.prov.json`. A figure script reads its inputs from the
file named by `DEMON_FIGURE_INPUTS` and writes the figure to the path in `DEMON_FIGURE_OUT`. A paper leaves the repo only through
`demon export <slug> --out <dir>`, and only after a passed L2 review of the whole paper made after
its last change (`status: submitted` needs the same). The export holds the tag-free manuscript,
figures, the listed studies, runs, claims and library code, `CLAIMS.md` (number -> claim),
`PROVENANCE.md` and `EXPORT.json`. Nothing is committed or pushed. The export also holds `latex/`, a
LaTeX draft of the manuscript (`latexmk -pdf main.tex`) for you to finish by hand. A re-export refuses
while any file in `latex/` differs from what demon wrote (LaTeX build products such as `.aux`, `.log` and `.pdf` are ignored, so compiling in place is safe). `demon check` reports Markdown the draft
cannot convert (rule `latex`). The converter supports `$…$`, `$$…$$ {#eq:name}`, `@eq:`/`@fig:`/`@tab:`
references, `[@key]`, figure and table labels, `latex` fenced blocks and `!include`, inline `<sub>`, `<sup>`
and `<br>`, Greek letters and the common symbols (`≤ ≥ ≠ ≈ × ± − → ∞ · ° µ`, en and em dashes, non-breaking
space), and drops horizontal rules (`---`, `***`, `___`). Other inline HTML is reported.

`demon check` lists at most 8 untagged numbers per file with a per-section count; `demon check --full` lists
them all. Section numbers in headings (`3.2.1 Setup`) and `[@key]` citations are not counted. A manuscript
that already carries its own claim ids can name that form in `paper.yaml` while it migrates:

```yaml
legacy_tags:
  pattern: '\[(L [\d.]+)\]'   # one group: the old id, which `demon alias` resolves to a claim
```

A number followed by such a tag is checked against the claim like a `[C-NNNN]` tag, an old id with no alias
is an error, and `demon check` warns until every legacy tag is retagged as `[C-NNNN]`. Without
`legacy_tags`, a manuscript with more than 20 other bracketed tags gets a warning pointing here.

## Literature

Agents list the papers they need in `literature/WANTED.md` (`demon refs add`, never from memory).
Download them into `literature/refs/` under any name and run `demon refs --commit`: each PDF is
renamed to its key by DOI, arXiv ID or title, and the record and summary index are regenerated.
Agents read `literature/summaries/INDEX.md`, then a summary, and the full text only when needed;
they cite as `[@<key>]` in Markdown, and `demon check` flags unknown keys.
`literature/references.bib` is generated for the LaTeX draft and reference managers. PDFs are git-ignored. Matching by
content needs `pdftotext` (poppler-utils); without it files are matched by name only. Set
`auto_fetch_open_access: true` in `.demon/config.yaml` to let `demon refs fetch` download arXiv
papers. The template of `demon new summary` is adapted from academic-article-summarizer (MIT); see
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Harnesses

`demon sync` owns only what it generated: the files listed in `.demon/generated.json`
(each harness's agents and skills, the CI workflow), the managed block of `AGENTS.md`, its
`demon hook …` entries in `.claude/settings.json`, its servers in the MCP files below, and the git
pre-commit hook. Your own keys, hooks, servers and files are left alone. To add a project role
or skill, put it in `.demon/agents/<name>.md` or `.demon/skills/<name>/SKILL.md` (same format
as the shipped ones) and run `demon sync`. Set `harnesses` in `.demon/config.yaml` to any of the
names below, then run `demon sync`: it writes the new harness's files and removes the dropped
one's (files you edited are left in place).

| Harness | Instruction file | Skills | Roles | MCP | Hooks |
|---|---|---|---|---|---|
| `claude-code` | `AGENTS.md` block | `.claude/skills/` | `.claude/agents/` | `.mcp.json` | `.claude/settings.json` |
| `generic` | `AGENTS.md` block | `.agents/skills/` | `role-<name>` skills | notes printed by `demon sync` | none |
| `gemini-cli` | `AGENTS.md`, made readable by `context.fileName` in `.gemini/settings.json` | `.gemini/skills/` | `role-<name>` skills | `mcpServers` in `.gemini/settings.json` | none |
| `antigravity` | `AGENTS.md` (read unprompted) | `.agents/skills/` | `role-<name>` skills | `.agents/mcp_config.json`; servers that need env vars are printed as notes | none |
| `opencode` | `AGENTS.md` (read unprompted) | `.opencode/skills/` | `role-<name>` skills | `mcp.servers` in `opencode.json` (V1 or `.jsonc` configs: notes) | none |
| `pi` | `AGENTS.md` (read without trust) | `.pi/skills/` | `role-<name>` skills | `mcpServers` in `.pi/mcp.json` | none |

Gemini CLI, Antigravity, OpenCode and pi support was written from their official documentation, not tried in
the tools; the sources, and what is unverified, are in [docs/harnesses.md](docs/harnesses.md).
Only Claude Code gets hooks; for the other harnesses what binds is the CLI, the git hook and CI,
as it does for Claude Code too.
A hook that fails lets the action through and appends the error to `.demon/store/hook-errors.log`.

Approvals are only as strong as their signatures. By default a `Demon-Approved` commit is
unsigned, so anything that can run git (an agent with a shell, for instance) can forge one. The
real guarantee is `require_signed_approvals: true` in `.demon/config.yaml`: approvers sign their
commits (GPG or SSH) and CI needs the signers' public keys (for SSH, an allowed-signers file set
as `gpg.ssh.allowedSignersFile`) so that the signatures verify.

## Limits

Enforced by code: a locked prediction cannot change unnoticed (`prereg-integrity`); a confirmatory
run needs a clean tree and a locked study; a measured claim needs a confirmatory run behind it;
tagged numbers in a paper must match their claim; `lock` refuses predictions with no number;
`approve` needs a passed review that postdates the last change; export needs a passed review and a person's approval.
`demon check` runs these as deterministic rules, and the pre-commit hook and CI run it.

Left to reviewers: whether a prediction is a good one, whether the analysis answers the question,
whether a review was careful, and whether a claim's wording says no more than the data does.

- Approvals are unsigned by default, so an agent with a shell can forge one. The guarantee is
  `require_signed_approvals: true` (see [Harnesses](#harnesses)). The interactive-terminal check on
  `demon approve` guards against accidents, not against a determined agent.
- The local pre-commit hook can be bypassed with `--no-verify`; CI is the backstop.
- When importing an existing repository, LaTeX files move as opaque files; only Markdown is parsed.
- Gemini CLI, Antigravity, OpenCode and pi support was written from their official documentation
  and has not yet been tried in the tools themselves. Unverified: demon's hook commands (not
  rendered), subagent tool names and formats (roles are skills instead), `${VAR}` expansion in
  Antigravity MCP env values, and whether an installed OpenCode takes the V1 or V2 config shape. See [docs/harnesses.md](docs/harnesses.md).

## Notes

- The run cache keys git-tracked files only: when a run reads git-ignored data, use `--no-cache`.
  Run outputs are kept by content hash in `.demon/store/objects/`; large ones are not committed.
- Provenance lives in commit trailers (`Demon-Lock`, `Demon-Run`, `Demon-Approved`, and other `Demon-*` trailers): merge
  branches with merge commits (no squash or rebase merges) and use full-depth clones in CI.

## Logo

The mark and its variants (light/dark, monochrome, favicon, avatar, PNG sizes) are in
[`assets/logo/`](assets/logo/); [`assets/logo/README.md`](assets/logo/README.md) says which file to use at which size.

## Licence

[MIT](LICENSE). The logo is covered by the same licence; its wordmark uses JetBrains Mono
(SIL Open Font License), converted to outlines. Third-party notices are in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
