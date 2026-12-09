---
name: close-study
description: Use when the analysis of a study is finished.
---
1. Write `verdict.md`: each prediction against its tolerance, then the falsification criterion, from confirmatory runs only; commit it.
2. `demon study analysed <sid> --verdict <v>` (`supported`, `refuted` or `inconclusive`; it commits).
3. Get an L1 review of the study (`review` skill; a subagent returns to the PI there); fix FATAL and MAJOR findings and get a new review.
4. `demon study reviewed <sid>`.
5. Record the results (`claim`).
6. `demon study close <sid>`; give the user the exact line `demon approve <sid>` (a subagent returns that line to the PI).
7. Update the `PLAN.md` row (`plan-update`).

Exploratory study: `demon study close <sid>` only.

Stop if the verdict changes a tolerance or criterion from the locked prereg.
