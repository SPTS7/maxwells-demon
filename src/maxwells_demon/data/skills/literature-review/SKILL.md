---
name: literature-review
description: Use when a question needs the state of the literature, before designing a study or writing an introduction.
---
1. Scan `literature/summaries/INDEX.md`; open only the summaries that bear on the question.
2. Open full text only for what a summary lacks, at the page its map gives.
3. Gaps go to the `find-papers` skill, unread sources to `summarize-paper`.
4. Write `literature/reviews/<slug>.md` (at most 800 words): what is established, where sources disagree, what is open, what was not read. Cite every statement as `[@<key>]` and mark abstract-only sources.
5. A literature value the project will rely on becomes a claim (`claim` skill, `status: literature`, `source: {ref: <key>}`).
6. Commit with `--trailer "Demon-Role: <your role>"`.

Stop if a statement rests on a source with no summary.
