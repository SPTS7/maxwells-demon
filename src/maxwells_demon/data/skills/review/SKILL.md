---
name: review
description: Use when a prereg, verdict or claim needs an L1 review, or a number is leaving the repo (L2).
---
1. Commit the target first.
2. If you are a subagent, stop and return `<ID> ready for L1 review` to the PI.
3. Delegate to the `reviewer` role with only the target ID (`S-nnn` or `C-nnnn`) and the level, never the conversation. It runs `demon new review <target> --level <L>` and follows its role.
4. Fix every FATAL and MAJOR finding, commit, and get a new review: any change to the target needs one.

Prereg checklist (the reviewer, for a study at `draft`):
- Hypothesis falsifiable: some outcome of this study would count against it.
- Each prediction has a number, units, a tolerance and the comparison: |x − x0| ≤ tol at what confidence, stat + syst.
- Each prediction states its basis: a derivation, a claim, `[@<key>]` or the pilot. None is a guess.
- The tolerance could realistically be violated, and is wider than the known systematic errors.
- The criterion can actually fail.
- The resampling unit is independent: seeds, runs or samples, never correlated steps within a run.
- Fixed N whose expected precision, from the pilot, resolves the tolerance; burn-in and cuts fixed.
- The stopping rules are fixed; never "until it agrees".
- Confirmatory seeds and data disjoint from exploratory ones.
- The code was checked on a known answer (`validate-code`), or the plan says when it will be.

Stop if the reviewer was given anything beyond the target ID and level.
