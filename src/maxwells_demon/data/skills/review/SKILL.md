---
name: review
description: Use when a prereg, verdict or claim needs an L1 review, or a number is leaving the repo (L2).
---
1. The target must be committed.
2. Delegate to the `reviewer` role with the target ID only (`S-nnn` or `C-nnnn`), never the conversation.
3. The reviewer runs `demon new review <target> --level L1` (or `L2`) and checks:
   - the criterion and tolerances were fixed before any confirmatory run;
   - the resampling unit matches the analysis plan;
   - the stopping rules were followed;
   - every number matches the run outputs;
   - nothing rests on an exploratory run.
4. Findings ranked FATAL, MAJOR, MINOR, NIT; set the counts and `result` (`passed` or `blocked`).
5. The reviewer commits the review file alone with `Demon-Role: reviewer`.
6. FATAL blocks. Any later change to the target needs a new review.

Stop if the reviewer was given anything beyond the target ID.
