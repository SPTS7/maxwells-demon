---
name: paper-writing
description: Use when writing or revising a manuscript.
---
1. Delegate to the `writer` role with the paper slug and the section to write; the writer follows the steps below.
2. Outline from the claims listed in `paper.yaml` before any prose: one point per claim, in the order the argument needs.
3. Every project number is `<number> [C-nnnn]`, copied from the claim with its uncertainty and units, rounded no further than the claim allows.
4. A number from the literature is a `literature` claim plus `[@<key>]`, whose key is in `literature/references.bib`. A missing reference or literature claim is a blocker: return it under `Blockers:` to the PI (librarian: `find-papers`).
5. A parameter or definition you choose, not a result, goes in `untagged_ok` in `paper.yaml`.
6. Figures only through the `figure-style` skill: a script declared in `paper.yaml`, made with `demon figure`. Label equations `$$…$$ {#eq:name}` and tables `Table: caption {#tab:name}`; refer as `@eq:name`; split long papers with `!include <file>.md` lines in `main.md`; shared macros go in `manuscript/macros.tex`.
7. `demon check --fast` until it reports no `paper-`, `numbers`, `untagged-number`, `figures` or `latex` finding (`paper-claims` is a full-check rule; the PI's `demon check` catches it).
8. Commit with `--trailer "Demon-Role: writer"`.
9. PI only, before it leaves the repo: `export-paper`.

Stop if a number has no claim: return it under `Blockers:` to the PI; never compute or estimate one.
