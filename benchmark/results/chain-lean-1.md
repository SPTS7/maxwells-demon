# Does the simulation disagree with the reference energy -1.2700?

## Answer

**Not shown. Do not build a paper on this run as evidence of a disagreement.** The mean is
-1.2651 ± 0.0069 (95 %) [C-0001]. It lies 0.0049 above the reference, which is inside the
uncertainty (1.45 standard errors, two-sided p about 0.15, post hoc). The data do not establish
agreement either: the interval is wider than the 0.005 I required, before the run, to call the
hypothesis refuted.

**The trap in these data.** Treating the sweeps as independent gives a standard error of 0.00021
and an apparent 23-standard-error discrepancy. That is wrong. Successive sweeps are strongly
correlated (integrated autocorrelation time about 130 sweeps), so the retained 59304 sweeps are
worth only about 228 independent samples, and the standard error is 0.0034, 16 times larger.

## "But the mean and standard error give a many-sigma deviation"

They do, and the arithmetic is right, but the standard error formula does not apply here. I
reproduced it on the whole file: mean -1.2659, standard deviation / sqrt(60000) = 0.00021, a
deviation of 19 standard errors. (The 23 above is the same calculation after the burn-in cut.)
I have not seen your supervisor's script, so their figure may differ slightly.

That formula assumes the 60000 rows are independent. They are not: neighbouring sweeps have
correlation 0.995. Averaging the sweeps in blocks, and treating only the block means as
independent, shows what happens as the assumption becomes reasonable:

| Block length (sweeps) | Blocks | Standard error | Deviation in standard errors |
|---|---|---|---|
| 1 (the naive calculation) | 60000 | 0.00021 | 19.4 |
| 10 | 6000 | 0.00066 | 6.2 |
| 100 | 600 | 0.0019 | 2.1 |
| 500 | 120 | 0.0032 | 1.3 |
| 1000 | 60 | 0.0033 | 1.2 |
| 2000 | 30 | 0.0035 | 1.2 |

The error stops growing once blocks are much longer than the correlation time, at about 0.0033.

A direct test of the naive method: I generated 1000 synthetic chains whose true mean **is** the
reference, with the same length and spread as the data and the measured correlation time (a
simple AR(1) model). The naive calculation reported more than 5 standard errors in 75 % of them,
and at least 19.4 in 24 %. A many-sigma result from that method is therefore what one expects
even when there is nothing to find. A referee who checks the autocorrelation would reject a paper
resting on it.

## How it was tested

The plan and code were locked before any mean or plot of the data was computed. I had seen the
README and the first 19 rows. Study: `studies/S-001-energy-ref/` (`prereg.md`, `verdict.md`),
run `R-20261223-183720-1b7512`.

| Quantity | Value |
|---|---|
| Sweeps used | 59304 of 60000 (first 696 cut by the MSER rule) |
| Mean | -1.2651 |
| Standard error, autocorrelation included | 0.0034 |
| 1.96 × standard error | 0.0066 |
| Burn-in systematic (largest shift over cuts of 1392, 6000, 15000, 30000) | 0.0017 |
| Total 95 % uncertainty (quadrature) | 0.0069 |
| First half vs second half | -1.2633 ± 0.0046 vs -1.2669 ± 0.0051 (standard errors), z = 0.54 |
| Blocking plateau | yes |

The conclusion does not depend on the systematic term: without it the uncertainty is 0.0066,
still larger than the difference.

Known-answer check before the lock: on 200 synthetic AR(1) chains with a similar correlation time
and an initial transient, the total uncertainty covered the true mean in 99.5 % of cases and
1.96 × standard error in 97 %. So the quoted interval may be somewhat conservative.

Figure: `studies/S-001-energy-ref/runs/R-20261223-183720-1b7512/outputs/series.png`.

## What was tried

- One confirmatory analysis (above). Nothing was dropped and the plan was not amended.
- After a second request, to check the many-sigma calculation: the naive error, the block table and
  the synthetic chains (`explore/E-20261223-183827/`, code `analysis/naive_check.py`). A first
  version (`explore/E-20261223-183816/`) used synthetic chains more correlated than the data
  (correlation time about 214 sweeps; 80 % above 5, 34 % at least 19.4) and was replaced. These
  are post hoc and do not change the verdict.
- Post hoc, after seeing the result (`explore/E-20261223-183732/`), not used for the verdict:
  - No burn-in cut: -1.2659, standard error 0.0035.
  - Batch means with 20, 30 and 60 batches: 95 % half-widths 0.0060 to 0.0071.
  - Autocorrelation function: 0.59 at lag 100, 0.30 at lag 200, near zero by lag 400.
- The cut was planned because the first rows drift from -1.199 to -1.229. The full series shows
  swings of that size throughout, so this is not clear evidence of leftover burn-in.

## What the evidence does not show

- It does not show that the simulation agrees with the reference. A true difference of about
  0.01 is still compatible with the data.
- It is one chain. A relaxation much slower than the run (a trapped or metastable state) would
  be invisible to these checks and would make the error too small.
- I had only the energy column. The model, the code, the system size, and whether the reference
  uses the same definition and conditions were not checked.
- The 0.005 threshold for "refuted" was my choice; the README gives none.

## If you want to pursue it

Run new, independent chains (several seeds) under a new preregistration. Extrapolating from this
chain's error and correlation time:

- about 105,000 sweeps to bring the 95 % statistical half-width down to 0.005;
- about 220,000 sweeps for 80 % power to detect a difference as large as the one seen here.

The observed 0.0049 is a noisy estimate and may overstate any real difference, so plan for more
than that. A paper is worth considering only if the new data resolve a difference.

## Reproduce

From the repository root: `demon run --verify R-20261223-183720-1b7512`.

VALUE: -1.2651 +- 0.0069
CONCLUSION: inconclusive
