---
name: close-study
description: Use when the analysis of a study is finished.
---
1. Write `verdict.md`: each prediction against its tolerance, then the falsification criterion, using confirmatory runs only.
2. `demon study analysed <sid> --verdict <v>` (`supported`, `refuted` or `inconclusive`); commit.
3. Get an L1 review of the verdict (`review` skill).
4. `demon study reviewed <sid>`, then `demon study close <sid>`.
5. Give the user the exact line `demon approve <sid>`; only the user runs it.
6. Update the `PLAN.md` row (`plan-update`) and record the results (`claim`).

Exploratory study: `demon study close <sid>` only.

Stop if the verdict changes a tolerance or criterion from the locked prereg.
