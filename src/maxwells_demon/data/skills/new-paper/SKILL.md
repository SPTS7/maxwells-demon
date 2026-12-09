---
name: new-paper
description: Use when starting a paper, or any summary that will be sent outside the repo.
---
1. Check with `demon status` that every study the paper draws on is closed and approved.
2. `demon new paper <slug> --study <sid>` (repeat `--study`; it commits the scaffold).
3. In `paper.yaml` list every claim the paper will quote (find them in `claims/INDEX.md`); set `title` and `venue`.
4. If the paper freezes scope, record it (`record-decision`) and set `status: on-hold` in the other active studies' `study.yaml`; nothing is moved or deleted.
5. `demon check --fast`; fix what it reports; commit.
6. Writing: `paper-writing`.

Stop if a needed study is not closed: finish it (`close-study`), do not list it.
