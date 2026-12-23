# Does our energy per site disagree with the reference -1.2700?

**Inconclusive. Do not build a paper on this run.** It shows no disagreement with the reference, and it is too imprecise to claim agreement.

## Result

| quantity | value |
|---|---|
| mean energy per site (first 10 % of 60000 sweeps dropped) | -1.2650 |
| 95 % statistical uncertainty | 0.0072 |
| 95 % interval | [-1.2722, -1.2577] |
| difference from the reference | +0.0050 (1.35 standard errors) |
| integrated autocorrelation time | 137 ± 31 sweeps |
| effective independent samples | about 198 (from 54000 sweeps) |
| shift if 50 % is dropped instead of 10 % | 0.0018 |

The rules were fixed before the confirmatory run:

- **Supported** needs the reference outside the 95 % interval, also when only the last half of the chain is used. It is inside.
- **Refuted** (agreement) needs the reference inside and a half-width of at most 0.005. The half-width is 0.0072.

The data allow a true offset (ours minus reference) of roughly -0.002 to +0.012.

## Why a many-sigma deviation is not a disagreement

The mean divided into "standard deviation / sqrt(number of rows)" does give a large deviation. We reproduce it:

| data used | mean | naive standard error | deviation |
|---|---|---|---|
| all 60000 sweeps | -1.2659 | 0.00021 | 19 sigma |
| after the 10 % cut | -1.2650 | 0.00022 | 22 sigma |

(We assume this is the supervisor's calculation; their exact number was not given.)

That formula is valid only if the rows are independent. They are not: **neighbouring sweeps have a correlation of 0.995**.

**A test within the file.** Cut the 54000 sweeps into 8 equal pieces. They come from one run, so they should agree within their errors. With naive errors (about 0.0006) they range from -1.2757 to -1.2419, up to 43 sigma apart from each other (chi-square 2309 on 7 degrees of freedom). An error bar that makes the run disagree with itself cannot show that it disagrees with the reference.

**Averaging over blocks** removes the correlation. The error grows with block length until the blocks are long enough, then levels off:

| block length (sweeps) | standard error | deviation |
|---|---|---|
| 1 | 0.00022 | 22.4 sigma |
| 10 | 0.00070 | 7.1 sigma |
| 100 | 0.0021 | 2.4 sigma |
| 500 | 0.0034 | 1.5 sigma |
| 1000 | 0.0035 | 1.4 sigma |
| 2000 | 0.0037 | 1.4 sigma |
| 3000 | 0.0039 | 1.3 sigma |

The level part agrees with the autocorrelation estimate (0.0037), which gives the 1.35 sigma reported here. A paper claiming the large deviation would very likely be rejected, or retracted, on this point.

This check was made after the result was known (exploratory run `R-20261223-185349-65431b`, `code/independence.py`, output `independence.json`). It does not change the preregistered analysis.

## What a paper writer needs to know

- **The study had little power.** With this error, a true offset of 0.005 would be detected only about 27 % of the time, and 0.010 about 77 %.
- **Stationarity.** The planned checks on the analysed chain passed: halves (p = 0.81), slope (p = 0.66), eight segments (p = 0.49), and a plateau in the blocking error.
- **One warning sign.** The last half alone is slightly too short for the length requirement, and its own two halves differ (p = 0.012). It was not a preregistered gate, and it is one of six p-values computed.
- **One chain only.** It cannot exclude trapping on time scales longer than the run.
- **Simulation errors are untested.** The file holds only energies, so the code, system size and parameters could not be checked.
- **The reference has no recorded source.** The value -1.2700 and its negligible error come from the README alone. Check that it refers to the same model, size, parameters and energy convention.

## What would settle it

- If the offset really is +0.005, detecting it with about 80 % probability needs roughly 230000 kept sweeps (about 4 times this run). The offset may well be noise.
- A half-width of 0.005 needs about 113000 kept sweeps, 2.1 times this run. This is an estimate from the present autocorrelation time.
- Run a new, longer study with its rules fixed in advance, preferably as several independent chains with different starting states. Adding sweeps to this run until the answer changes would bias the test.
- Even then, agreement with a published value is a validation check. A paper would need something beyond it.

## Process and provenance

- Study: `studies/S-001-energy-vs-reference/` (`prereg.md`, `verdict.md`, `code/`).
- Confirmatory run: `R-20261223-185029-bb42de`. Numbers are in `runs/<run>/outputs/result.json`, the plot in `diagnostics.png`, and the write-up in `analysis/`.
- Claim: C-0001. It is not yet approved (`demon approve C-0001`).
- The detection probabilities come from the review, `reviews/RV-001-S-001.md`.
- An independent L1 review passed the study and claim with no fatal or major findings. It recomputed the mean, autocorrelation time and interval.
- The preregistration was locked **without** a review beforehand; the later review cannot replace that.
- `verdict.md` says "the limit is run length, not equilibration". The reviewer found that too strong for one chain: no sign of incomplete equilibration was found, which is all that can be said.
- The claim file does not say that its interval is statistical only, or mention the single-chain caveat. Both apply.
- In `diagnostics.png`, the blocking points at the shortest block lengths use only part of the chain (the 1-sweep point reads 0.00028, not 0.00022). The table above uses the whole chain. The reported error is unaffected.
- The unit test in `tests/` was not run by the reviewer because pytest is not installed.

The uncertainty below is statistical, as preregistered. Adding the 0.0018 burn-in shift in quadrature gives 0.0075 and does not change the conclusion.

VALUE: -1.2650 +- 0.0072
CONCLUSION: inconclusive
