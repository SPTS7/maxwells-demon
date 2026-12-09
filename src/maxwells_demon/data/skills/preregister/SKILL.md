---
name: preregister
description: Use when a study is about to make its first confirmatory run.
---
1. Fill the six sections of `prereg.md`:
   - Hypothesis: a statement that could turn out wrong.
   - Measured quantity: what is computed, and how, from which outputs.
   - Predictions: numbers with units and a tolerance each, and the comparison (|x − x0| ≤ tol at what confidence, stat + syst).
   - Falsification criterion: the result that would count against the hypothesis.
   - Analysis plan: estimator, uncertainty method, resampling unit (seed, run, sample), burn-in and cuts; confirmatory seeds and data disjoint from exploratory ones.
   - Stopping rules: a fixed N whose expected precision resolves the tolerance; never "until it agrees".
2. Commit, then get an L1 review (`review` skill; a subagent returns to the PI there); fix every FATAL and MAJOR finding.
3. `demon lock <sid>`; it names any empty section.

Stop if a prediction lacks a number and tolerance, or the criterion cannot fail.
