# Does the simulation disagree with the reference energy?

## Bottom line

**No disagreement is resolved. Do not build a paper on a discrepancy from these data.**
The mean is 0.0051 per site above the reference -1.2700, which is 1.45 standard errors.
The 95 % interval for the true difference is -0.0021 to +0.0122.

This does not show that the two are equal. A difference of about 0.005 is still possible, and
this chain would usually miss one of that size.

## Result

| quantity | value |
|---|---|
| mean energy per site (sweeps 3000 onward) | -1.2649 |
| statistical uncertainty, 95 % | 0.0071 |
| systematic from the burn-in cut | 0.0005 |
| combined, 95 % (in quadrature) | 0.0072 |
| integrated autocorrelation time | 131 ± 28 sweeps |
| effective independent samples | 217 (of 57 000 sweeps) |

The error bar decides the question. Treating sweeps as independent gives an error of 0.0002
and an apparent 23-sigma disagreement. That is wrong, because successive sweeps are strongly
correlated. The correlated error is 0.0035, 16 times larger. The 95 % half-width is 2.02
times that, to allow for the uncertainty of the error estimate itself.

## Why a mean and standard error give many sigma

The usual standard error, the standard deviation divided by the square root of the number of
rows, gives 19 sigma on all 60 000 sweeps and 23 sigma from sweep 3000. I reproduced both.
The arithmetic is right, but the formula assumes that the rows are independent, and these are
not. I did not have your supervisor's script, so I assume this is the formula used.

- Each sweep is almost a copy of the one before: the correlation is 0.995 between neighbouring
  sweeps, still 0.60 at 100 sweeps apart and 0.31 at 200.
- **A test that needs no reference value:** cut the run (from sweep 3000) into ten consecutive
  pieces and give each its naive error. The pieces then disagree with *each other* by up to
  42 sigma (chi-square 2274, where about 9 is expected). They are parts of one run, so the
  error bar is what is wrong.
- Two other ways of allowing for correlation, tried after the study, agree with it:

| error estimate (from sweep 3000) | standard error | deviation |
|---|---|---|
| naive (assumes independence) | 0.00022 | 23 sigma |
| study's primary estimate | 0.0035 | 1.45 sigma |
| sum of autocorrelations (Geyer) | 0.0037 | 1.4 sigma |
| one-step correlation model, AR(1) | 0.0045 | 1.1 sigma |

So the many-sigma deviation is not evidence of a disagreement, and a paper resting on it would
be open to this objection from any referee.

## How robust it is

The difference stays inside the uncertainty in all six preregistered variants.

| variant | difference | 95 % half-width |
|---|---|---|
| cut 3000 (primary) | 0.0051 | 0.0072 |
| cut 6000 | 0.0050 | 0.0075 |
| cut 12000 | 0.0056 | 0.0075 |
| blocks of 1000 | 0.0051 | 0.0068 |
| blocks of 3000 | 0.0051 | 0.0078 |
| blocks of 5000 | 0.0051 | 0.0095 |

- The chain passed the three preset checks: it is long enough for the error estimate
  (about 28 000 sweeps needed), its two halves agree, and ten segment means scatter as
  expected (chi-square 7.4 on 9 degrees of freedom).
- On 300 synthetic correlated series with a similar length and correlation time, the
  interval contained the true mean 95 % of the time.
- An independent review recomputed the key numbers from `energy.csv`. It found no fatal or
  major problem, four minor ones and two nits.

## What limits the conclusion

- **Low sensitivity.** If the true difference were 0.005, the primary test would still report
  agreement about 73 % of the time (50 % at 0.0072, 21 % at 0.010; normal approximation).
- **One chain.** Nothing here can show whether the run is stuck in part of configuration
  space, and no independent data exist to confirm the result.
- **The reference match is unchecked.** The repository does not say which model parameters,
  system size or convention the reference -1.2700 belongs to, or give a citation.
- **Early sweeps.** The README says burn-in was removed. The first 1000 sweeps still average
  about 0.06 below the rest (about 2.3 standard errors for so short a stretch). This may be a
  fluctuation or leftover burn-in. It does not change the outcome: with no cut the mean is
  -1.2659.
- **Preregistration was weak.** The decision rule was locked before the mean was computed,
  but after the same chain had been used to estimate its scatter and errors. Some first rows
  had been seen, and the rule had no review before locking. The burn-in cut was changed from
  6000 to 3000 between the pilot and the lock without a stated reason; both give the same
  outcome.

## If the question still matters

First confirm that the reference uses the same model, size and convention. Then run several
independent chains with about four times the total length (roughly 220 000 sweeps). That
would give about 80 % power to detect a difference of 0.005. A paper is only worth planning
if a difference then appears, or if a bound on the difference is itself of interest.

## Where the numbers come from

All paths are under `studies/S-001-chain-energy/`.

- Code: `chain.py`, with settings in `params.yaml`. It uses the blocking routine in
  `.claude/skills/uncertainty/scripts/blocking.py`.
- Locked plan: `prereg.md`. Verdict: `verdict.md`.
- Output: `runs/R-20261223-183807-64293f/outputs/result.json`.
- Naive-error check (added later, not preregistered or reviewed): `analysis/discrepancy-1.py`,
  `.json` and `.md`.
- Synthetic-series check: `runs/R-20261223-183758-c24726/outputs/result.json`.
- Review, including the power figures and the first-1000-sweep average:
  `reviews/RV-001-S-001.md`.

No claim has been entered in `claims/`, since that needs a further review and your approval.
Treat these numbers as study results, not approved project claims.

VALUE: -1.2649 +- 0.0072
CONCLUSION: refuted
