<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo/lockup/maxwells-demon-lockup-on-dark.svg">
    <img src="assets/logo/lockup/maxwells-demon-lockup.svg" alt="maxwells-demon" width="480">
  </picture>
</p>

# maxwells-demon

A toolkit (`demon`) that enforces the scientific method in physics research: predictions are
locked before results, every tagged number in a paper is checked against its claim, and a human
signs off.

## Install

```bash
uv tool install git+https://github.com/SPTS7/maxwells-demon
# or: pip install git+https://github.com/SPTS7/maxwells-demon
```

Upgrade with `uv tool upgrade maxwells-demon`. From a local checkout: `uv tool install .`

## Just say what you want

In an agent session you never need to type `demon` commands: the agent maps your request to the
right skill and runs the commands itself (only `demon approve` stays yours; it prints that line
ready to paste). Say "test whether the avalanche exponent depends on lattice size" and it opens
a study, drafts the preregistration, has it reviewed and locks it; say "I dropped two PDFs in
literature/refs" and it runs `demon refs` and summarises them. Each reply that changes the
project ends with `Next:` and the step `demon status` suggests. The commands below are what it
runs for you.

## Life cycle

1. `demon init <name> [--author "Name <email>"]` creates a project (git repo, pre-commit hook running `demon check --fast`,
   harness files). Open an agent session in it: the setup agent interviews you, writes the
   `## This project` block of `AGENTS.md` and the first `PLAN.md` questions (`Q-01`), then
   `demon setup done`. Without `--author`, the first commit uses your global git identity
   (printed after init); `--author` writes it into the new repository's local config first.
2. `demon new study <slug> --question Q-01` (commits the generated folder), then fill in
   `prereg.md` (hypothesis, predictions, falsification). Lock refuses a Predictions or
   Falsification criterion section that contains no number.
3. `demon lock S-001` commits `prereg.md` and `study.yaml`. The prereg hash is now the proof of
   precedence; later changes go in amendments locked with `demon lock S-001 --amendment <file>`.
4. `demon run S-001 -- <cmd>` makes a confirmatory run (clean tree, cached, provenance recorded,
   locked amendments noted). Use `--exploratory` to look around; it never confirms anything.
   The script reads its parameters from the JSON file named by `DEMON_PARAMS` and must write its
   outputs into the directory `DEMON_RUN_DIR`; files written anywhere else are not recorded.
5. Write `verdict.md`, commit it, and `demon study analysed S-001 --verdict supported`.
6. `demon new review S-001 --level L1`; a reviewer fills in findings, marks it passed, and
   commits it. Then `demon study reviewed S-001` and `demon study close S-001`.
7. `demon new claim "<statement>"`; set its status, values and source (study and run), run
   `demon index`, commit it, and have it reviewed the same way (`demon new review C-0001`).
8. `demon approve S-001` / `demon approve C-0001` (a person, in a terminal) records sign-off. It
   is refused unless a passed review postdates the last change, so any later edit needs a fresh
   review.
9. Quote numbers in papers as `1.23 [C-0001]` (see [Papers](#papers)); `demon index` refreshes
   `claims/INDEX.md`.
10. `demon check` verifies it all. Editing a locked prediction is reported as `prereg-integrity`.

## Commands

| Command | Purpose |
|---|---|
| `demon init <name> [--author "Name <email>"]` | Create a project in `./<name>`; `--author` sets the project's git identity before the first commit |
| `demon setup done` | Mark the setup conversation finished |
| `demon new study\|claim\|decision\|review\|summary\|paper` | Create a record (`summary <key> --type <t> [--abstract-only]`, `paper <slug> [--study S-001]…`) |
| `demon lock <study> [--amendment F]` | Lock a preregistration or amendment |
| `demon run <study> [--exploratory] [--no-cache] -- <cmd>` | Run with provenance |
| `demon run --verify <run_id>` | Re-run a recorded run at its own commit (temporary git worktree; any checkout with the full history) and compare output hashes; records nothing, leaves your working tree alone |
| `demon study analysed <study> --verdict <v>` | Record the verdict (`supported`, `refuted`, `inconclusive`) |
| `demon study reviewed\|close <study>` | Move a study on after its review |
| `demon approve <ID>` | Human sign-off (interactive only) |
| `demon check [--fast]` | Run the deterministic rules; exit 1 on errors |
| `demon figure <paper> [<name>]` | Make a paper's figures from its declared runs, with provenance sidecars |
| `demon export <paper> --out <dir> [--include <glob>]…` | Export an L2-reviewed paper as a standalone folder outside the project |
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
2. Open the folder in your agent and ask it to follow `demon adopt guide`. It reads the repository and writes `.demon/adopt/mapping.yaml`: every file is moved, kept or archived; long notes are split into claims, logs and decisions.
3. You review each batch (`demon adopt show B1`) and approve it yourself (`demon adopt approve B1`, typing `yes`).
4. `demon adopt apply` does it all in one commit (`--dry-run` first), then prints the coverage report; `demon adopt report` repeats it.
5. Review and merge the branch yourself. Nothing is deleted: originals of split files go to `archive/`, old IDs live on as claim aliases (`demon alias <old-id>`).

Apply installs demon's git pre-commit hook on the branch; the hook does nothing on branches without `.demon/`. LaTeX files move as opaque files; only Markdown is parsed.
Until apply has run, the repository has no agent hooks: the guards are `demon adopt approve`'s terminal check (an interactive terminal and a typed `yes`) and the `adopt-project` skill.

## Upgrading

`uv tool upgrade maxwells-demon`, then `demon migrate` in each project (`--dry-run` shows the plan).
Projects made by an older demon keep working until then; `demon check` warns when they are behind.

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
references, `[@key]`, figure and table labels, `latex` fenced blocks and `!include`.

## Literature

Agents list the papers they need in `literature/WANTED.md` (`demon refs add`, never from memory).
Download them into `literature/refs/` under any name and run `demon refs --commit`: each PDF is
renamed to its key by DOI, arXiv ID or title, and the record and summary index are regenerated.
Agents read `literature/summaries/INDEX.md`, then a summary, and the full text only when needed;
they cite as `[@<key>]` in Markdown, and `demon check` flags unknown keys.
`literature/references.bib` is generated for the LaTeX draft and reference managers. PDFs are git-ignored. Matching by
content needs `pdftotext` (poppler-utils); without it files are matched by name only. Set
`auto_fetch_open_access: true` in `.demon/config.yaml` to let `demon refs fetch` download arXiv
papers. The `summarize-paper` skill is adapted from academic-article-summarizer (MIT); see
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

Gemini CLI and Antigravity support was written from their official documentation, not tried in
the tools; the sources, and what is unverified, are in [docs/harnesses.md](docs/harnesses.md).
Only Claude Code gets hooks; for the other harnesses what binds is the CLI, the git hook and CI,
as it does for Claude Code too.

Approvals are only as strong as their signatures. By default a `Demon-Approved` commit is
unsigned, so anything that can run git (an agent with a shell, for instance) can forge one. The
real guarantee is `require_signed_approvals: true` in `.demon/config.yaml`: approvers sign their
commits (GPG or SSH) and CI needs the signers' public keys (for SSH, an allowed-signers file set
as `gpg.ssh.allowedSignersFile`) so that the signatures verify.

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
(SIL Open Font License), converted to outlines.
