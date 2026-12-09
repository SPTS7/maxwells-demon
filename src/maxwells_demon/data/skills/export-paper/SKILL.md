---
name: export-paper
description: Use when a paper is about to be sent to anyone; make a summary a paper first (`new-paper`).
---
1. `demon figure <slug>`, then `demon check`; fix what it reports and commit.
2. If the paper cites literature, the PI has the librarian run `cite-check` first.
3. The PI delegates the `reviewer` via the `review` skill, target `<slug>`, at L2.
4. Fix every FATAL and MAJOR finding, commit, and get a new review: any edit needs one.
5. `demon export <slug> --out <dir>`, with `<dir>` outside the project. Run scripts in the repo (`library/` or the study folder) are exported automatically; a `warning:` about untracked run code means commit that code and export again.
6. Tell the user what was written where, and that nothing was pushed or sent.
7. If the user wants LaTeX, it is a one-off step outside demon: in the export, `pandoc manuscript/main.md --natbib -s -o main.tex` (`[@key]` → `\citep{key}`, math passes through, figures are PDF); for cross-references write `{#fig:name}` / `{#eq:name}` labels in the Markdown and add `--filter pandoc-crossref`. The journal template, authors and tables are done by hand; check every number against `CLAIMS.md`.
8. Set `status: submitted` in `paper.yaml` and commit only after the user says it was sent.

Stop if `demon export` refuses: fix what it names; never copy files out by hand.
