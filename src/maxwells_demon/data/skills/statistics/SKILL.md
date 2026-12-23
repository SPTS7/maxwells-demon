---
name: statistics
description: Use when a number needs an error bar, a fit, an extrapolation, a units or limits check, or when two values disagree.
---
Each script in `scripts/` reads JSON on stdin and prints JSON. Its thresholds are the ones to use.

| Need | Script and input |
|---|---|
| Error of a mean, one correlated chain | `blocking.py` `{"x": [...]}`, burn-in removed: `err`, τ_int, N_eff |
| Error across independent units | `bootstrap.py` `{"values", "units", "stat": "mean", "level": 0.95, "seed": 0}` |
| Power-law exponent | `powerlaw.py` `{"x", "xmin", "n_sim": 500, "seed": 0}` |
| Step or mesh to zero | `richardson.py` `{"f": [coarse, medium, fine], "r": 2}` |
| Size to infinity | `fss.py` `{"L", "f", "sigma"}`, optional `"omega"` |
| Dimensions, limits | `units.py` `{"check": "dimension", "expr", "units", "expected"}` or `{"check": "limit", "expr", "symbol", "to", "expected"}` |

- Resampling unit: independent runs, seeds, or blocks of at least 20 τ_int. Never raw samples of one chain.
- `"plateau": false` from `blocking.py`: the chain is shorter than 150 (τ_int + 2 δτ_int). Run longer; until then `err` is only a lower bound.
- Under about 10 units, report the spread, not an interval.
- Power law: maximum likelihood only, never a line through a log-log histogram. p < 0.1 means it is not supported. Report the comparison with the exponential too.
- Convergence: three resolutions at a constant ratio, or five sizes (drop-one refit) for a free exponent. "Not in the asymptotic range", a significant drop-smallest shift, or `chi2_p` < 0.01 means not converged: say so and do not extrapolate.
- Systematic error: vary each source (step, size, burn-in, fit window) and take the shift. Report value ± stat ± syst, with units and the resampling unit. If syst was not estimated, say so.
- More than one test: report how many, and correct for them.

**Two values disagree** (z = |a − b| / √(σa² + σb²) above 2; add the covariance if they share data): write down, in order, whether you can reproduce both; same quantity, units and convention; code checked on a known answer; converged; honest errors; same regime. Only then is it physics, and then it is a hypothesis for a new study.
