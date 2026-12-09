---
name: uncertainty
description: Use when attaching an error bar or confidence interval to a number, or budgeting systematic errors.
---
# Uncertainty

Statistical error
1. The resampling unit is the one in the study's locked `prereg.md` analysis plan:
   independent runs or seeds, or blocks of one chain at least the plateau block size
   from step 4 (≳ 20 τ_int; blocks of about τ_int understate the error by up to 40 %);
   never raw correlated samples (single time steps, sweeps, neighbouring sites).
2. Burn-in: discard until the running mean of the observable is flat within its error,
   and check that doubling the burn-in moves the result by less than its error. A
   preregistered burn-in that fails this check is a finding, not something to fix quietly.
3. Across units: pipe `{"values": [...], "units": [...], "stat": "mean", "level": 0.95,
   "seed": 0}` to `python` on this skill's `scripts/bootstrap.py`; `units[i]` names the
   unit value i came from. Whole units are resampled together.
4. Within one long chain: pipe `{"x": [...]}` (burn-in removed) to `python` on
   `scripts/blocking.py`. It gives `err` (the larger of the blocking error and
   √(2 τ_int var / N)), τ_int with its error, and N_eff = N / (2 τ_int).
   `err` is a calibrated error bar for chains of at least 150 (τ_int + 2 δτ_int).
   `"plateau": false` (see its `warning`) means the chain is shorter than that, or the
   τ_int window never closed: run longer, and until then quote `err` only as a lower
   bound; never quote the naive error. Measure τ_int for the slowest observable you
   report.
   Several chains of similar length, each with `"plateau": true`: combine the means by inverse variance,
   weights 1/err², error (Σ 1/err²)^(−1/2), and check consistency with
   χ² = Σ (mean_i − combined)² / err_i² against N_chains − 1 degrees of freedom. Too
   large a χ² means the chains disagree (burn-in, ergodicity): follow `discrepancy`.
   Otherwise take one value per chain and use step 3 across chains.
5. With fewer than about 10 units, report the values or their spread (min–max, standard
   deviation over units), not an interval.

Systematic error
6. List every source: discretisation, finite size, burn-in, fit range or xmin, model or
   ansatz, input parameters taken from the literature.
7. Estimate each by varying it (halve the step, drop the smallest size, shift the fit
   window, double the burn-in) and take the shift of the result. A shift smaller than its
   own statistical error is a bound, not zero.
8. Combine in quadrature only sources that are independent; otherwise add linearly.

Report
9. Estimate ± stat ± syst with units, the level, the resampling unit and the number of
   units, e.g. "0.412 ± 0.008 (stat, 95 % cluster bootstrap over 24 seeds) ± 0.005
   (syst: finite size, fit range)". Never fold syst into stat, and never leave syst out
   silently.

Stop if the error bar would come from correlated samples treated as independent.
