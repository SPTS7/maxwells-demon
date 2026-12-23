# Does the simulation disagree with the reference energy (-1.2700)?

**Inconclusive. This run does not give grounds for a paper claiming a disagreement, nor for
one claiming agreement.** The mean is -1.2649 +- 0.0069 (95%). It differs from the
reference by +0.0051, or 1.5 standard errors (two-sided p about 0.14), and the interval
contains the reference. The interval is too wide to count as confirmation of the reference:
differences from about -0.002 to +0.012 are compatible with the data.

## Why a plain mean and standard error shows "many sigma"
Added after the first version, in response to such a calculation. I have not seen that
calculation itself; this is my reproduction of the usual formula, SE = sd/sqrt(N)
(`naive_check.py`, `outputs/naive_check.json`).

| data | mean | sd/sqrt(N) | apparent deviation |
|---|---|---|---|
| all sweeps | -1.2659 | 0.00021 | 19 sigma |
| from sweep 1000 | -1.2649 | 0.00021 | 24 sigma |

The arithmetic is right, but the formula assumes that the sweeps are independent. They are
not: the correlation between one sweep and the next is 0.995, and it is still about 0.6 after
100 sweeps. The 59000 retained sweeps carry about as much information as 230 independent
ones, so the standard error is about 16 times larger (0.0034), and the deviation is 1.5
sigma, not 24.

**Test on a known answer.** In 1000 synthetic series whose true mean *is* the reference,
with correlation like the data's (tau = 128), the plain formula reported:

- more than 5 sigma in 73% of series;
- more than 10 sigma in 53% (median 10.8 sigma);
- more than 19 sigma, as large as in the all-sweeps row above, in 22%.

A "many sigma" result from this formula is therefore what one should expect even when the
simulation and the reference agree. It should not be published as evidence of disagreement.
A referee can check it with a blocking analysis (`outputs/diagnostics.png`, bottom panel),
where the standard error grows from 0.0002 to about 0.0033 as the blocks get longer.

## Plan and prediction
`PLAN.md` was committed before any statistic of the data was computed. I had seen only the
README, the row count and the first 19 rows.

- **Criterion.** With d = mean - (-1.2700) and U the 95% uncertainty: *supported* if |d| > U;
  *refuted* if |d| <= U <= 0.002; otherwise *inconclusive*. The first two also require the
  validity checks to pass. The 0.002 margin was my own choice; the README gives none.
- **Prediction.** The first rows (about -1.20) were an unfinished transient, and after
  removing it the mean would be close to -1.27.
- **What happened.** The hypothesis is not supported, but the prediction was only partly
  right. I found no evidence of a long transient: the first 2000 sweeps average -1.297, on
  the other side of the reference from the first rows. The mean is also not close enough, or
  precise enough, to count as agreement.

## Primary result (as planned; `outputs/primary.json`)
| quantity | value |
|---|---|
| burn-in removed (rule chosen in advance) | 1000 sweeps |
| sweeps used | 59000 |
| integrated autocorrelation time tau | 128 sweeps (about 230 effectively independent samples) |
| standard error: autocorrelation window / 30 batch means | 0.00337 / 0.00297 (larger used) |
| mean, U | -1.26489, 0.00689 |
| stationarity, first 20% vs last 50% | z = 0.16 (pass, limit 2.58) |
| length, n/tau | 460 (pass, minimum 100) |
| stability under later burn-in (1500, 2000, 30000) | means -1.2648, -1.2648, -1.2668 (pass) |

No gaps in the sweep index, no non-finite values and no repeated 10-row stretches.

## Check on a known answer (`validate.py`, `outputs/validation.json`)
Synthetic AR(1) series, 60000 sweeps, true mean -1.27, sd 0.01, 40 replicas per row. The
"transient" adds an initial offset of 0.07 decaying over 3000 sweeps.

| true tau | transient | median estimated tau | fraction of 95% intervals containing the truth |
|---|---|---|---|
| 10 | no | 10 | 0.95 |
| 100 | no | 95 | 0.98 |
| 500 | no | 381 | 0.85 |
| 2000 | no | 895 | 0.75 |
| 100 | yes | 92 | 0.88 |
| 500 | yes | 391 | 0.85 |

The method works for tau near the value found here, and gives intervals that are too narrow
when correlations are much longer. With a transient, coverage was somewhat low even at
tau = 100 (0.88, from only 40 replicas). The sd used here differs from the data's (0.051);
this does not affect coverage without a transient, but changes the relative size of the
transient and the meaning of the 0.002 margin in that file's conclusion counts.
At tau = 2000 one of the later burn-in points can fall at the end of the series; this
raises a NumPy empty-slice warning and fails the stability check. It did not occur in the
real data.

## Analyses added after seeing the result
None of these changes the conclusion. They are all the other analyses I ran on the data or
on the method.

**Burn-in choice** (`outputs/explore.json`):

| sweeps removed | 0 | 500 | 1000 | 2000 | 3000 | 5000 | 10000 | 20000 | 30000 | 40000 |
|---|---|---|---|---|---|---|---|---|---|---|
| mean | -1.2659 | -1.2655 | -1.2649 | -1.2648 | -1.2649 | -1.2647 | -1.2645 | -1.2651 | -1.2668 | -1.2596 |
| U | 0.0071 | 0.0070 | 0.0069 | 0.0070 | 0.0071 | 0.0074 | 0.0074 | 0.0091 | 0.0112 | 0.0135 |

The reference is inside every interval.

**Error estimate.**
- Blocking analysis: SE rises to about 0.0029-0.0034 for blocks of 512 sweeps and longer,
  consistent with the primary 0.0034.
- Changing the window constant (c = 4 to 20) moves tau between 110 and 134.
- An AR(1) fit to the lag-1 correlation gives a longer tau, 209, and **U = 0.0084**
  (`outputs/posthoc.json`). So the quoted 0.0069 may be somewhat optimistic. A wider
  interval would not change the conclusion.
- Ignoring autocorrelation would give SE = 0.0002 and a false "24 sigma disagreement".
  Any claim of disagreement based on a naive error bar would be wrong.

**Calibration at the data's correlation length** (`posthoc.py`, sd 0.051):

| synthetic case | replicas | coverage | median U | declared "supported" |
|---|---|---|---|---|
| tau 128, no offset | 122 | 0.98 | 0.0066 | 2% |
| tau 209, no offset | 79 | 0.96 | 0.0087 | 4% |
| tau 128, true offset 0.005 | 76 | 1.00 | 0.0068 | 29% |

So a real difference of the size observed would be detected by this run only about 3 times
in 10. Its non-significance is weak evidence against such a difference.

**Distribution and time series** (`outputs/diagnostics.png`, `outputs/explore.json`): the
retained energies have skew 0.10 and excess kurtosis -0.09, and I saw no jumps or separate
states in the plot.

## Limits
- This is one run. A mode much slower than the run (for example, trapping in one region of
  configuration space) cannot be detected from it, and would make U too small.
- The data file says nothing about the model, lattice size, algorithm or random seed. I
  could not check that the simulation and the reference describe the same quantity under
  the same conditions.

## What would settle it
Estimates from the present error bar, assuming it scales as 1/sqrt(sweeps):

- U <= 0.002 (needed to call it agreement): about 0.7 million sweeps (1.05 million with the
  AR(1) error).
- 80% chance of detecting a true difference of 0.005: about 210,000 sweeps (340,000).

I would make new, independent runs (several seeds and starting states) with the length and
criterion fixed in advance, rather than extend this run until it crosses a threshold.

## Reproducing
Python 3.12.10, NumPy 2.5.5, SciPy 1.18.1, plus Matplotlib for the plot. Run from the
repository root: `python analysis.py`, `python validate.py`, `python explore.py`,
`python posthoc.py`, `python naive_check.py`. `validate.py` has a time guard, so a much slower machine would run
fewer replicas than the 40 reported.

VALUE: -1.2649 +- 0.0069
CONCLUSION: inconclusive
