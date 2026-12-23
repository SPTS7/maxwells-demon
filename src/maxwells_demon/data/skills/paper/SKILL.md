---
name: paper
description: Use when writing up results, making a paper's figures, finding or citing sources, or exporting a paper.
---
**Start.** `demon new paper <slug> --study <sid>`. List its studies, claims and figures in `paper.yaml`. Studies must be closed.

**Write** in `manuscript/main.md`, Markdown with `$…$`.
- Every project number is `<number> [C-nnnn]`, copied from its claim with uncertainty and units. A number with no claim is a gap to report, never one to estimate. Chosen parameters go in `untagged_ok`.
- Word a statement no more strongly than its claim. Report refuted and inconclusive studies, deviations from the preregistration, and other analyses tried.
- Labels: `$$…$$ {#eq:name}`, `![caption](../figures/<file>){#fig:name}`, `Table: caption {#tab:name}`; refer as `@eq:name`. Sources: `[@<key>]`.

**Figures.** One script each, `papers/<slug>/figures/<name>.py`, declared in `paper.yaml` with `output`, `script` and `runs` (`<sid>/<run id>`). It reads the JSON named by `DEMON_FIGURE_INPUTS` and saves to `DEMON_FIGURE_OUT`; no hard-coded numbers. `scripts/paper.mplstyle` is the house style (copy it beside the script). Label axes with units; the caption says what the error bars are. Make them with `demon figure <slug>`.

**Sources.** `demon refs add --title … --author "Family, Given" --year …`, with details copied from the record you found, never from memory. The user drops PDFs in `literature/refs/`; do not download them. Read the page you cite: `demon new summary <key> --type <type>` records what the source says, with page numbers. A literature value is a claim with `status: literature`, `source: {ref: <key>}`; set `checks.citation: verified` only after reading it in the full text.

**Send.**
1. `demon check` until clean, commit.
2. Delegate to `reviewer` with only the slug. Fix FATAL and MAJOR findings, commit, and ask again; it then reads only what changed.
3. Give the user `demon approve <slug>`: one approval covers the paper and its claims.
4. `demon export <slug> --out <dir outside the project>`. Tell them nothing was sent.
