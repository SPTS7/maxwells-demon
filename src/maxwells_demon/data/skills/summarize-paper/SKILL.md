---
name: summarize-paper
description: Use when a source is about to be read for the first time, or the full text has arrived for a source summarised from its abstract
needs:
  paper-fulltext: "pdftotext on literature/refs/<key>.pdf"
---
1. `demon refs show <key>`: if it has a summary, update that file; start no other. A key not in the record: `find-papers` first.
2. Text: `pdftotext -layout literature/refs/<key>.pdf -` (`-f`/`-l` for a page range once the map exists). No `pdftotext`: return under `Ask:` that poppler-utils must be installed, stop. No PDF: a `paper-fulltext` server if configured, else the abstract only. Empty text (a scanned PDF): say so, fall back to the abstract only.
3. `demon new summary <key> --type <type>` (`--abstract-only` if only the abstract was read). Type: `empirical`, `review`, `theory`, `numerical`, or `preprint` if not peer-reviewed.
4. Fill the sections. Method by type (empirical: design, sample, measures; review: search, selection; theory: approach, assumptions; numerical: model, algorithm, sizes). Findings: the paper's own numbers, each with page, equation or table. Also definitions and conventions (symbols, signs, units, normalisations), key equations by number, parameter regimes, a map of the full text (section to page), limitations (the authors' and the obvious, or none stated).
5. Upgrading from the abstract: fill the remaining sections, set `read: full-text`.
6. At most 600 words; paraphrase; at most one quotation, under 15 words.
7. `demon refs`; commit with `--trailer "Demon-Role: librarian"`.

Stop if a detail is not in the text you read: leave it out and say so; never supply a sample size, statistic or conclusion from memory.

Adapted from academic-article-summarizer v0.0.8 by Fernando França (furansa), MIT licence, codeberg.org/furansa/agent-skills. Licence text: LICENSE-academic-article-summarizer.txt in this folder.
