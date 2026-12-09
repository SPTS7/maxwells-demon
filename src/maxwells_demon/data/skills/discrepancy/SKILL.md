---
name: discrepancy
description: Use when a number disagrees with a prediction, the literature, a claim or another run, or agrees without the checks having been done.
---
Work through the steps in order and write each outcome in the study's `analysis/` before you offer any explanation. Never pick the explanation first.

1. Reproduce: recompute both numbers from what they cite: run outputs by run ID, the claim, the source's page or table. Is the other number the same quantity, or only one with the same name?
2. Units, conventions and normalisation: compare the conventions section of the source's summary in `literature/summaries/` with ours: unit system, factors of 2, π, ħ, k_B, per site or per bond, sign of the coupling, definition of the observable. Convert one side explicitly, with `sanity-check`.
3. Code: was it checked on a known answer (`validate-code`)? If not, do that now.
4. Convergence and finite size: is either number still drifting with resolution, size, burn-in or run length (`convergence`, `uncertainty`)?
5. Statistics: z = |a − b| / √(σa² + σb²), each σ with stat and syst combined. z below about 2 is not a disagreement; say "consistent". Check the error bars themselves: autocorrelation, resampling unit.
6. A different regime? Compare parameters, ensemble, boundary conditions, model variant and limit (L → ∞ first or t → ∞ first)?
7. Only now physics: a new effect is the explanation left when steps 1–6 are clean. State it as a hypothesis for a new study, not as a result.
8. Return the step at which the difference was explained, or "unexplained" with the z value.

Stop if you are about to explain the difference before steps 1–6 are written down.
