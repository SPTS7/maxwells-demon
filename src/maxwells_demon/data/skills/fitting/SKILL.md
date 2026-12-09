---
name: fitting
description: Use when fitting a model to data or claiming a power law or scaling exponent.
---
# Fitting

1. Fix the candidate models and the fit range (xmin, window) in `prereg.md` before looking
   at the data. Changing them afterwards is an amendment.
2. For a power law, pipe `{"x": [...], "xmin": 1.0, "n_sim": 500, "seed": 0}` to `python`
   on this skill's `scripts/powerlaw.py` (continuous data, x ≥ xmin):
   - `fit_alpha`: maximum-likelihood exponent and its standard error;
   - `gof_pvalue`: share of synthetic power laws fitting at least as badly. If p < 0.1
     a power law is not supported;
   - `compare_exponential`: Vuong statistic z; z > 0 favours the power law, z < 0 the
     exponential, and only a small p makes either preference meaningful.
3. Integer data (counts, sizes) bias the continuous fit badly; the script then warns and
   gives 1 + n/Σ ln(x/(xmin − ½)), accurate only for xmin ≳ 6.
4. Report exponent ± sigma, xmin, the number of points above xmin, the goodness-of-fit p
   and the comparison (z, p).
5. Never fit a straight line to a log-log histogram or CCDF: the exponent is biased and
   its error bar is meaningless.
