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
   Take N and burn-in from an exploratory pilot, recorded in `study.md`: variance per resampling unit, burn-in, τ_int, wall time per run. For a half-width δ ≤ tol/2, including syst, N ≈ (2 σ_unit / δ)² units at 95 %; samples from one chain count as N_eff = N / (2 τ_int), not N, and each chain runs at least 150 (τ_int + 2 δτ_int) after burn-in. Each prediction states its basis: a derivation, a claim, `[@<key>]` or the pilot.
2. Commit, then get an L1 review (`review` skill; a subagent returns to the PI there); fix every FATAL and MAJOR finding.
3. `demon lock <sid>`; it names any empty section and refuses a Predictions or Falsification criterion section with no number.

Stop if a prediction lacks a number and tolerance, or the criterion cannot fail.
