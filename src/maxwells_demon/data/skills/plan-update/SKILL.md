---
name: plan-update
description: Use when a question is added or changed, or a study changes status.
---
1. If scope changes, run `record-decision` first and cite its ID.
2. Edit the row in the `PLAN.md` questions table: `ID | question | status | studies`; status is `open`, `active`, `answered` or `dropped`.
3. New questions take the next unused `Q-nn`; a dropped one gets status `dropped` and keeps its row.
4. Keep the table last and `PLAN.md` at most 300 lines; detail goes in the study's `study.md`.
5. Run `demon check --fast`; commit with `--trailer "Demon-Role: <your role>"`.

Stop if you would reuse an ID or delete a row.
