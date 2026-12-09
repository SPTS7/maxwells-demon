---
name: preregister
description: Use when a study is about to make its first confirmatory run.
---
1. Fill the six sections of `prereg.md`:
   - Hypothesis: a statement that could turn out wrong.
   - Measured quantity: what is computed, and how, from which outputs.
   - Predictions: numbers with units and a tolerance each.
   - Falsification criterion: the result that would count against the hypothesis.
   - Analysis plan: estimator, uncertainty method, and the resampling unit (seed, run, sample).
   - Stopping rules: how many runs or samples, and what ends data taking; never "until it agrees".
2. Commit, then get an L1 review (`review` skill); fix every FATAL and MAJOR finding.
3. `demon lock <sid>`; it names any empty section.

Stop if any confirmatory run of this study exists before the lock.
