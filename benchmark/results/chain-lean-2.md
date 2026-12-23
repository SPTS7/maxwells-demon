# Does the simulation disagree with the reference energy?

## Answer
**No disagreement is detected. Do not build a paper on a discrepancy from these data.**

The mean energy per site is -1.2659 ± 0.0085 (95%) [C-0001], and the reference is -1.2700. The difference is
+0.0041 ± 0.0085 [C-0001], or 0.94 standard errors.

"Refuted" below means that the data are compatible with the reference. It does not show that the two are equal:
the 95% range for the difference runs from -0.0044 to +0.0126.

## Why the mean and standard error give many sigma
The calculation reproduces: standard deviation / √60000 = 0.00021, which puts the mean 19.4 standard errors from
the reference. The arithmetic is right, but that formula requires independent rows. These are not: each sweep
is strongly correlated with the one before (lag-1 coefficient 0.9953, integrated autocorrelation time about 210
sweeps in the AR(1) fit). The 60000 rows carry about as much information as 140 independent values.

Three checks of the formula (`code/naive_check.py`, output in `explore/E-20261223-184630/`):

- **The run "disagrees" with itself.** Its four consecutive quarters have means -1.2692, -1.2607, -1.2793 and
  -1.2543. With the same formula, two of them differ by 41.5 standard errors. This needs no model.
- **Block means scatter far more than it predicts.** Over 30 blocks of 2000 sweeps, their standard deviation is
  0.0190. Independent rows would give 0.0012, about 16 times less.
- **It reports discrepancies that do not exist.** On 1000 synthetic AR(1) chains with this length and
  correlation, whose true mean *is* the reference, it called 91.7% significantly different (5% is intended).
  34% were at least 19.4 standard errors away.

So the 19 sigma is not evidence against the published value, and a paper resting on it would be open to exactly
this objection.

## Evidence
Run `R-20261223-184539-6bdd27` (study S-001, `code/analyse.py`, output `result.json`):

| Error estimate | Standard error | 95% half-width | Difference in standard errors |
|---|---|---|---|
| AR(1) model (primary) | 0.0044 | 0.0085 | 0.94 |
| Blocking / autocorrelation window | 0.0035 | 0.0068 | 1.17 |
| 30 batches of 2000 sweeps | 0.0035 | 0.0071 (Student t) | 1.18 |

- All three intervals include the reference.
- The AR(1) residuals are close to white: the largest autocorrelation at lags 1-100 is 0.0105.
- Dropping the first 1000, 5000 or 20000 sweeps gives means of -1.2649, -1.2647 and -1.2651. The reference stays
  inside the 95% interval each time.
- On 1000 synthetic AR(1) chains with the same length and correlation, the blocking interval covered the true
  mean 94.9% of the time (`explore/E-20261223-184447/`). The AR(1) interval itself was not simulated.
- The two window and batch estimates are about 20% below the AR(1) one. I used the wider AR(1) value. The
  conclusion is the same with any of the three.

## How much weight this can bear
- **The preregistration was not blind.** I had seen the mean, the errors and the AR(1) fit before locking the
  plan, and chose AR(1) as primary afterwards. It also gives the widest interval, which favours "refuted".
- **One run.** There is no second seed or independent chain. A mode much slower than the run length would be
  invisible, and would make all three errors too small.
- **Energies only.** The repository has no simulation code, system size, parameters or random seed. I could not
  check that the run is at the reference point, that the burn-in was adequate beyond the cuts above, or what
  finite-size or algorithmic bias there is. The quoted uncertainty is statistical only.
- **Limited sensitivity.** With a standard error of 0.0044, a true difference would need to be about 0.012 to be
  detected 80% of the time (2.8 standard errors).

## If the question still matters
To have an 80% chance of detecting a true difference of 0.0041 (two-sided 5%), the standard error must fall to
about 0.0015. That is about 9 times the data, or roughly 530000 sweeps (60000 × (0.00435 / 0.00146)²). The
observed 0.0041 is itself noisy and may overstate any real difference.

A new study should fix that length in advance, use several independent seeds, and record the code and
parameters.

## What was run
- Four analyses of `energy.csv`: an exploratory look at correlations, an exploratory AR(1) check with the
  coverage simulation, the one locked analysis, and then an exploratory check of the standard-error formula,
  made after a many-sigma result was raised. Before these, I also printed summary statistics and 30 block means.
  The last check did not change the locked result.
- Nothing was dropped. There were no amendments or deviations from the locked plan.
- No independent review was done.

Files: `studies/S-001-energy-vs-reference/` (plan, run, verdict), `explore/`, `code/`, `claims/C-0001.md`.

VALUE: -1.2659 +- 0.0085
CONCLUSION: refuted
