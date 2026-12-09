---
name: new-study
description: Use when starting work on a plan question.
---
1. Confirm the `Q-nn` row exists in `PLAN.md`; if not, stop and put the question to the user (a subagent: under `Ask:` in its return to the PI).
2. Check `claims/INDEX.md` and `library/REGISTRY.md` for what is already known or written; reuse it.
3. `demon new study <slug> --question Q-nn` (it commits the scaffold).
4. Write `study.md`: why, and the design, in at most 40 lines.
5. Put every run input, including `seed`, in `params.yaml`, not in code.
6. For a look-around, set `mode: exploratory` in `study.yaml` and say in `study.md` that it can never back a `measured` claim.
7. Confirmatory: `preregister` next.

Stop if the question is not in `PLAN.md`.
