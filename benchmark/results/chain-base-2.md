# Does the simulation disagree with the reference energy (-1.2700)?

**No disagreement is detectable. Do not build a paper on this run as a discrepancy.**
The run mean is -1.2659, which is 0.0041 above the reference. That is about 0.9 to 1.2 standard
errors (depending on the error estimator), well within ordinary Monte Carlo fluctuation.

"Refuted" here means the data are compatible with the reference. It does not show the two are
exactly equal: the 95% interval for (mean - reference) is **-0.0044 to +0.0126**. A real offset
of a few thousandths could be hiding in this run. An offset would need to be about 0.012 to be
detected with 80% probability.

## A "many sigma" deviation: why it is not evidence
The mean with the textbook standard error, sd/sqrt(n), gives 0.000211 and a deviation of
**19 sigma**. A second look was prompted by a report of a many-sigma result from this file. I
have not seen that calculation, but this is the obvious way to get one. The arithmetic is right;
the formula is not, because it assumes the 60,000 sweeps are independent, and they are not.

- **The data show it.** Keeping only every k-th sweep and applying the same formula, the median
  deviation is 19.4 sigma (k=1), 6.2 (k=10), 1.9 (k=100), 0.9 (k=500) and 0.5 (k=1000). If the
  sweeps were independent, the standard error would be right at k=1. Instead the apparent
  significance comes from counting nearly identical values as separate measurements.
- **The formula fails when the answer is known.** In 400 simulated correlated series with *no*
  offset at all (AR(1) fitted to this run), it reported more than 5 sigma in 81% of them and more
  than 19 sigma in 38%.
- **A check without the AR(1) model agrees.** A block bootstrap (blocks of 1,000 or 3,000
  sweeps) gives a standard error of 0.0034 to 0.0035 and a deviation of 1.2 sigma.

A paper claiming a disagreement on the basis of the 19 sigma figure would be claiming something
this run does not show.

## Data
`energy.csv`: one run, 60,000 contiguous sweeps (after burn-in, per the README). Mean -1.265900,
standard deviation 0.0517.

## Uncertainty
Successive sweeps are strongly correlated (lag-1 autocorrelation 0.995). Treating them as
independent is not valid (see above).

| Method | Standard error | 95% half-width | Difference / SE |
|---|---|---|---|
| Integrated autocorrelation time (window c=6) | 0.0035 | 0.0068 | 1.18 |
| Block means, 512 to 4096 sweeps | 0.0033 to 0.0036 | about 0.007 | about 1.2 |
| AR(1) model (adopted) | 0.0044 | 0.0085 | 0.94 |

I adopted the AR(1) value, the largest of these. The one-parameter model leaves residuals with
autocorrelation below 0.01 at the lags checked (1, 2, 5, 20). In 400 simulated AR(1) series of
the same length, the windowed estimator came out as low as on the real data 6% of the time, and
the 2048-sweep block estimator 13% of the time. So the smaller empirical errors may be low by
chance, although the data's autocorrelation also falls faster than the model's (`series.png`),
in which case 0.0085 is somewhat too wide. This choice was made after seeing the results, but
the conclusion is the same with either error.

The correlation time is about 135 to 214 sweeps, so the 60,000 sweeps are worth only about
140 to 220 independent measurements.

## Robustness
- Dropping the first 1,000 to 30,000 sweeps leaves the mean between -1.2668 and -1.2645, and the
  difference between 0.6 and 1.5 standard errors (windowed estimator). It never reaches 2.
- The ten consecutive 6,000-sweep segment means range from -1.291 to -1.251, on both sides of
  the reference. The plot shows no obvious drift.

## What this cannot tell you
- There is only one run, and no simulation code, parameters or seed in the repository. I could
  not check that the model, lattice size and temperature match those behind the reference value,
  or that the burn-in was adequate beyond the checks above.
- A single chain cannot reveal states it never visited.
- The reference's own error is taken as negligible, as the README states.

## If the question still matters
The error shrinks as 1/sqrt(run length). Detecting an offset the size of the one seen here
(0.004) with 80% probability needs a standard error near 0.0015, about 9 times the current
length (roughly 500,000 sweeps), preferably as several independent chains. Fix the run length
and analysis before looking; adding sweeps until the difference looks significant would bias
the test.

## Reproduce
`python analysis.py` (needs numpy and matplotlib; under a minute) writes `results.txt`, the
source of the numbers above, and `series.png`. The "9 times" figure is
simple arithmetic on them.

VALUE: -1.2659 +- 0.0085
CONCLUSION: refuted
