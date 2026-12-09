---
name: cite-check
description: Use when a literature claim is recorded, or text that cites sources is about to leave the repo.
needs:
  paper-fulltext: "pdftotext on literature/refs/<key>.pdf"
---
1. Run `demon check`; clear every `citations` finding first.
2. For each citation read the summary, then the page its map gives, then the full text. Confirm the source states what is attributed to it: value, units, sign and normalisation conventions, parameter regime.
3. Set the claim's `checks.citation`: `verified` (read in the full text), `inferred` (abstract or a secondary source only), `blocked` (no full text: `demon refs want <key> --priority high`, and tell the user the paper waits in `literature/WANTED.md`), `unverified` (not checked).
4. Write `literature/checks/<target>.md`: one row per citation with where it is cited, where the source says it (page, equation or table), and the verdict.
5. Commit with `--trailer "Demon-Role: librarian"`.

Stop if the source does not say it: report the mismatch, do not reword the claim yourself.
