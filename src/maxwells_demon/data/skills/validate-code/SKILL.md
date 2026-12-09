---
name: validate-code
description: Use when simulation or analysis code is new or changed and before its first confirmatory run.
---
1. Pick a known answer the code must reproduce: an exact solution, a limiting case (zero coupling, infinite temperature, one particle), a standard benchmark from `AGENTS.md`, or a published value with `[@<key>]`. Prefer one that exercises the same path as the measured quantity.
2. Run it exploratory: `demon run <sid> --exploratory -- <cmd>`. Agreement means within the combined error, stat + syst (`uncertainty`); without an error bar, it is not agreement.
3. Check conservation and symmetry: energy, norm, charge, momentum or particle number is constant where it must be: exactly up to round-off, or bounded with no secular drift for a symplectic integrator; a quantity zero by symmetry averages to zero within its error.
4. Step stability: halve the time step or mesh twice (three resolutions); the result moves at the method's expected order (`convergence`), not erratically.
5. Randomness: each run takes its RNG seed from `params.yaml`; different seeds give independent streams (spawned or hashed from the seed, never seed + 1 into a weak generator); the same seed reproduces the run bit for bit.
6. Floating point: accumulate long sums in float64 with pairwise or compensated summation; test the accumulator on a long sum with a closed form, such as Σ 1/k² for k ≤ N against π²/6 − ψ′(N + 1) (`scipy.special.polygamma(1, N + 1)`), N = 10⁷.
7. Keep the check: a fast regression test under `tests/` that asserts the known answer within a stated tolerance, run before every confirmatory batch.
8. Record in `study.md`: the known answer, its source, the value obtained with its error, and the run ID.

Stop if the code fails a known answer: fix it before any confirmatory run, and never tune a parameter to make it pass.
