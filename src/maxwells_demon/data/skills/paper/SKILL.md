---
name: paper
description: Use when writing up results, making a paper's figures, finding or citing sources, or exporting a paper.
---
**Start.** `demon new paper <slug> --study <sid>`. List its studies, claims and figures in `paper.yaml`. Studies must be closed.

**Story first.** Fill `story.md` with the user before drafting: the question, the answer in one sentence, the figure that shows it, why it matters, the limits, and a place for every claim (main article, supplement, left out). Be strict: a claim is in the main article only if the answer falls without it. Delegate to `referee` with the slug. Show the user the page and the questions; for each question they choose to run something, answer it in the text, or state a limit. Do not draft until they agree to the page. If their advisor will read the paper, this page is the thing to send first.

**Write** in `manuscript/main.md`, Markdown with `$…$`.
- Every project number is `<number> [C-nnnn]`, copied from its claim with uncertainty and units. A number with no claim is a gap to report, never one to estimate. Chosen parameters go in `untagged_ok`.
- Word a statement no more strongly than its claim. Report refuted and inconclusive studies, deviations from the preregistration, and other analyses tried.
- Follow the page: problem, idea, what was done, result, what it means, limits. A detail the answer does not need goes to the supplement (`manuscript/supplement.md`), with a pointer. Say what a result means before how it was checked.
- Labels: `$$…$$ {#eq:name}`, `![caption](../figures/<file>){#fig:name}`, `Table: caption {#tab:name}`; refer as `@eq:name`. Sources: `[@<key>]`.

**Figures.** One script each, `papers/<slug>/figures/<name>.py`, declared in `paper.yaml` with `output`, `script` and `runs` (`<sid>/<run id>`). It reads the JSON named by `DEMON_FIGURE_INPUTS` and saves to `DEMON_FIGURE_OUT`; no hard-coded numbers. `scripts/paper.mplstyle` is the house style (copy it beside the script). Label axes with units; the caption says what the error bars are. Make them with `demon figure <slug>`.

**Sources.** `demon refs add --title … --author "Family, Given" --year …`, with details copied from the record you found, never from memory. The user drops PDFs in `literature/refs/`; do not download them. Read the page you cite: `demon new summary <key> --type <type>` records what the source says, with page numbers. A literature value is a claim with `status: literature`, `source: {ref: <key>}`; leave `checks.citation` unverified. Someone other than you checks it: `source-checker` reads the source, and you set `verified` only for a claim it reports **supported**.

**Send.**
1. `demon check` until clean, commit.
2. Delegate to `outsider` with only the slug. Compare the message it understood with `story.md`; where they differ, the article is wrong, not the reader. Revise, then delegate to `source-checker`, fix what is not supported and record its verdicts on literature claims.
3. Delegate to `reviewer` with only the slug. Fix FATAL and MAJOR findings, commit, and ask again; it then reads only what changed.
4. Give the user `demon approve <slug>`: one approval covers the paper and its claims.
5. `demon export <slug> --out <dir outside the project>`. Tell them nothing was sent.
