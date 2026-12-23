# Does the simulation disagree with the reference energy (-1.2700)?

## Bottom line
**No disagreement is shown. I would not build a paper on this.** The run mean is -1.26590,
which is +0.0041 from the reference. The standard error is 0.0044, so the difference is
0.94 standard errors (two-sided p = 0.35).

"Refuted" below means that the data are consistent with the reference at this precision. It
does not prove that the two values are equal. The 95% interval for (simulation - reference)
is **[-0.0044, +0.0126]**, so shifts inside that range remain possible.

## The trap: the error bar
The naive formula sd/sqrt(N) gives 0.00021, which makes the difference look like 19 standard
errors (p ~ 1e-84). **That is wrong.** Successive sweeps are strongly correlated (lag-1
autocorrelation 0.995). The 60,000 sweeps carry about as much information about the mean
as 140 independent samples.

| Method | Standard error | Difference / SE |
|---|---|---|
| Naive (invalid) | 0.00021 | 19.4 |
| Integrated autocorrelation time (Sokal windows; Geyer) | 0.0032 - 0.0036 | 1.14 - 1.28 |
| Batch means (10 to 60 batches) | 0.0033 - 0.0039 | 1.05 - 1.23 |
| Block bootstrap | 0.0034 - 0.0035 | 1.19 - 1.22 |
| **AR(1) model (used for the headline)** | **0.0044** | **0.94** |

No correlation-aware method comes near significance (all p >= 0.20).

**Why the AR(1) value.** An AR(1) process fits the series well: the residuals show little
autocorrelation (at most 0.011 over lags 1-50), their skew and excess kurtosis are near
zero, and fits of order 2 to 20 give similar errors (0.0042 - 0.0043). It is also the largest
of the estimates. I chose it after seeing all of them; the conclusion is the same with any of
the others. Its integrated autocorrelation time is about 213 sweeps.

## Why a mean and standard error can show "many sigma"
The usual formula, sd/sqrt(N), gives 0.00021 and a deviation of **19.4 sigma**. I expect this
is the calculation behind a "many sigma" result, though I have not seen it. The mean is right;
the standard error is about 20 times too small, because the formula assumes independent sweeps.

I tested this with 4,000 simulated chains whose true mean **is** the reference, with the same
length, spread and sweep-to-sweep correlation as ours (`calibrate.py`, `calibration.txt`):

| Error bar | Null chains beyond 1.96 sigma (should be about 5%) | Beyond 5 sigma |
|---|---|---|
| sd/sqrt(N) | 93% | 81% |
| Batch means (30 batches) | 7% | 0% |

So the usual formula would report a deviation of over 5 sigma in most runs even when there is
nothing to find. A gap at least as large as ours occurred in 34% of the null chains.

**To check this directly:** average the file in consecutive blocks of 2,000 sweeps, then take
sd/sqrt(30) of the 30 block means. The result is about 0.0035, a deviation of 1.2 sigma.
A paper resting on the 19-sigma figure would be open to refutation by this check.

## Other checks
- The file has 60,000 consecutive sweeps, all finite, with no repeated 5-sweep stretch.
- Discarding a further 5-50% as burn-in leaves the mean between -1.2668 and -1.2648.
- The first and second halves agree (-1.2650 and -1.2668).
- Quarter means range from -1.279 to -1.254. With a standard error of about 0.009 per
  quarter, this is ordinary scatter.

## What this cannot tell you
- **One run only.** If the sampler can get stuck in a region, or has a relaxation much slower
  than this run length, a single chain would not reveal it, and the error would be too small.
- **No metadata.** The model, system size, parameters, algorithm and burn-in length are not
  recorded here. I could not check that the run and the reference describe the same
  quantity under the same conditions.

## If the question still matters
With this run length, a true difference had to be about 0.012 to be detected with 80% power.
To have 80% power for a difference as small as the 0.0041 seen here, you need a standard
error near 0.0015. That is about 9 times more data, roughly 530,000 sweeps in total. Use
several independent chains with different starting states, and fix the analysis beforehand.
The observed 0.0041 may well be noise, so this could simply tighten the agreement.

## Reproduce
`python analyze.py > results.txt` and `python calibrate.py > calibration.txt` (NumPy; Matplotlib for the figure). I used Python 3.12.10
and NumPy 2.5.5. Outputs: `results.txt` (all numbers above) and `diagnostics.png` (trace,
autocorrelation, blocking curve).

The uncertainty below is the 95% half-width (1.96 x 0.00436).

VALUE: -1.2659 +- 0.0085
CONCLUSION: refuted
