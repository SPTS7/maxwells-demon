---
name: discrepancy
description: Use when a number disagrees with a prediction, the literature, a claim or another run, or agrees without the checks having been done.
---
Work through the steps in order and write each outcome in `studies/<sid>/analysis/discrepancy-<n>.md` (or the analysis note being written) before you offer any explanation. Never pick the explanation first. Recomputing a known number is allowed here, to check it; quote the claim's value, never your recomputation.

1. Triage: z = |a − b| / √(σa² + σb²), each σ with stat and syst combined. The formula assumes the two are independent; if they share runs, seeds, inputs or a reference value, include the covariance: σ² = σa² + σb² − 2 cov(a, b). z below about 2 is not a disagreement: write "consistent" and stop, unless the checks below were never done for the agreeing number.
2. Reproduce: recompute both numbers from what they cite: run outputs by run ID, the claim, the source's page or table. Is the other number the same quantity, or only one with the same name?
3. Units, conventions and normalisation: compare the conventions section of the source's summary in `literature/summaries/` with ours: unit system, factors of 2, π, ħ, k_B, per site or per bond, sign of the coupling, definition of the observable. Convert one side explicitly, with `sanity-check`.
4. Code: was it checked on a known answer (`validate-code`)? If not, do that now.
5. Convergence and finite size: is either number still drifting with resolution, size, burn-in or run length (`convergence`, `uncertainty`)?
6. Error bars: are both honest? Autocorrelation handled, the right resampling unit, syst not silently zero. Recompute z with the corrected errors.
7. A different regime? Compare parameters, ensemble, boundary conditions, model variant and order of limits (L → ∞ first or t → ∞ first).
8. Only now physics: a new effect is the explanation left when steps 2–7 are clean. State it as a hypothesis for a new study, not as a result.
9. Return the step at which the difference was explained, or "unexplained" with the z value, and the file path.

Stop if you are about to explain the difference before steps 2–7 are written down.
