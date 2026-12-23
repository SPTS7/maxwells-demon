# Does our simulation disagree with the reference energy?

## Answer

**No disagreement is shown. I would not build a paper on a discrepancy from these data.**

| quantity | value |
|---|---|
| mean energy per site, 60 000 sweeps | -1.2659 |
| standard error (autocorrelation included) | 0.0035 |
| reference | -1.2700 |
| difference (ours − reference) | +0.0041, 95 % interval [-0.0027, +0.0109] |
| significance | 1.17 standard errors, two-sided p = 0.24 |

"Refuted" below means the data are compatible with the reference at this precision. It does not
show that the two are equal: offsets up to about 0.011 in the direction observed are still allowed.

## Why a standard error of std/√N shows many sigma, and why it is wrong here

The plain standard error of this file is 0.00021, which puts the mean **19σ** from the reference.
(I assume this is the calculation behind the "many sigma" result; the arithmetic is correct.) The
formula requires independent samples. Successive sweeps are not: the lag-1 correlation is 0.995.

The file itself shows that the formula fails, without reference to the published value:

| test within our own run | plain formula predicts | observed |
|---|---|---|
| scatter (standard deviation) of 30 block means, 2000 sweeps each | 0.0012 | 0.0190 |
| highest minus lowest of the four quarter means | standard error of one quarter: 0.0004 | 0.0250, or 42σ for a difference of two quarters |

By the same rule that gives 19σ against the reference, the run would disagree with *itself* by
even more. Allowing for the correlation (integrated autocorrelation time τ_int = 137 ± 29 sweeps,
about 220 effectively independent samples) gives an error of 0.0035, about 17 times larger, and
a difference of 1.17σ. A cruder model with a single correlation time taken from the lag-1 value
gives an error of 0.0044 (0.9σ). A referee who checks the autocorrelation would reject a claim
based on the 19σ figure.

## Method

- Error: the larger of the blocking (Flyvbjerg–Petersen) error, 0.00325, and the τ_int
  (Sokal window) error, 0.00349, from `.claude/skills/uncertainty/scripts/blocking.py`.
- 95 % half-width: 1.96 × 0.00349 = 0.0068.
- The run is long enough for this estimator: it reports a blocking plateau, and 60 000 sweeps
  exceeds its requirement of 150 × (τ_int + 2δτ_int), about 29 000.
- Code: `analysis/energy_test.py`. Output, with every number here: `analysis/energy_test.json`.

## Robustness

| check | result |
|---|---|
| discard a further 500 to 20 000 initial sweeps | mean -1.2655 to -1.2645, error 0.0034 to 0.0043 |
| batch means, 6 to 60 batches (Student t) | 95 % half-width 0.0067 to 0.0097 |
| τ_int window constant 5, 8, 12, 20 | error 0.0032 to 0.0035 |

- Discarding more initial sweeps moves the mean away from the reference, to at most
  0.0055 (1.5 standard errors at 10 000 discarded). None of these choices makes it significant.
- The wider batch-means intervals would weaken any claim of disagreement further.
- **One caution:** the four quarters of the run average -1.269, -1.261, -1.279 and -1.254. This is
  somewhat more scatter than expected (χ² = 7.2 on 3 degrees of freedom, p = 0.07). It could be
  chance, or a slow mode that one run cannot resolve. In the second case the quoted error is too
  small.

## What this does not cover

- **One run.** It cannot reveal trapping in one region of configuration space, or seed dependence.
- **Systematics are not assessed.** The repository has no simulation code, system size,
  temperature or other parameters, or source for the reference value. I could not check that the
  reference refers to the same model, size and conventions. The ± below is statistical only.
- I took the reference's error to be negligible and the burn-in to be done, as `README.md` states.
- **Not preregistered or independently reviewed.** The analysis was chosen after looking at the
  data, outside the project's study, lock and review steps. Treat it as a pilot analysis.

## If an offset of 0.004 would matter

Detecting a true offset of that size with 80 % probability (5 % two-sided test) needs roughly
340 000 sweeps in total, 5.7 times this run, if the autocorrelation stays the same. Use several
independent runs with different seeds, fix the analysis beforehand, and first confirm that the
reference's parameters match ours. The observed 0.0041 is itself very uncertain, so the true
offset may be much smaller or zero.

VALUE: -1.2659 +- 0.0068
CONCLUSION: refuted
