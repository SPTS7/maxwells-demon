# Does our simulation disagree with the reference energy of -1.2700?

## Answer

**This run cannot tell. Do not build a paper on a disagreement from these data.** A many-sigma deviation comes from an error bar that treats correlated sweeps as independent (see below).

- The mean energy per site is -1.2644 ± 0.0072 [C-0001] (95%, statistical only), so the interval is about -1.2716 to -1.2572.
- It differs from the reference by +0.0056, which is 1.5 standard errors. That is not significant.
- It is not evidence of agreement either. The interval still allows a discrepancy of about 0.013.

## Data and method

`energy.csv` holds one chain of 60000 sweeps. The analysis rule was locked (`studies/S-001-energy-vs-reference/prereg.md`) before any mean or plot of the file was computed. I had seen only its first 19 rows.

- The first 12000 sweeps (20%) were discarded and the other 48000 averaged.
- Sweeps are strongly correlated: the integrated autocorrelation time is 125 ± 29 sweeps, leaving about 190 effectively independent samples. Treating sweeps as independent would give an error about 16 times too small and a false "significant" result.
- The error is the larger of a blocking estimate (0.0030) and an autocorrelation-time estimate (0.0037). With the smaller one the difference is 1.85 standard errors, still under 1.96.

The rule called for "supported" if the difference exceeded 1.96 standard errors, and "refuted" (agreement) only if it did not and the 95% half-width was at most 0.002. The half-width is 0.0072, so the result is inconclusive. The 0.002 threshold was my own choice, not something the README specifies.

## Why a many-sigma deviation appears, and why it does not hold

The standard error of the mean, std/√N, assumes that the N sweeps are independent. Computed that way (post hoc), the file does give a many-sigma deviation:

| Sweeps used | Mean | std/√N | Difference / error |
|---|---|---|---|
| all 60000 | -1.2659 | 0.00021 | 19 |
| last 48000 | -1.2644 | 0.00023 | 24 |

I have not seen the supervisor's numbers or code, so I am assuming this is their calculation. The means agree with mine. The disagreement is about the error bar, and the sweeps are far from independent:

- **In the data:** neighbouring sweeps have a correlation of 0.995, and it is still 0.58 at 100 sweeps apart. If sweeps were independent, means of 1000-sweep blocks would scatter by 0.0016. They scatter by 0.025, about 15 times more.
- **On chains with no disagreement:** I simulated 1000 correlated chains whose true mean is exactly -1.2700, with the length, spread and correlation time of our data. std/√N declared a significant difference (over 1.96) in 90% of them, and 13% showed 24 or more. The method used in this report did so in 5.5%, close to the intended 5%.

So 24 "sigma" from std/√N is unremarkable when there is nothing to find, and should not go into a paper. The simulation uses a simple one-timescale (AR(1)) correlation, which only approximates the data.

## Checks

| Burn-in discarded | Mean | Standard error | Difference / error |
|---|---|---|---|
| 10% | -1.2650 | 0.0037 | 1.35 |
| 20% (primary) | -1.2644 | 0.0037 | 1.52 |
| 30% | -1.2657 | 0.0041 | 1.05 |
| 50% | -1.2668 | 0.0050 | 0.64 (chain too short for a reliable error) |

- **Halves:** the two halves of the retained chain give -1.2680 and -1.2608 (0.98 standard errors apart). Each half alone is too short for a reliable error bar.
- **Longer blocks (post hoc):** block means with blocks of 1000 to 6000 sweeps give standard errors of 0.0036 to 0.0048. The longest blocks leave only 8 of them, so that end is rough. The primary error bar is not too large and may be slightly small.
- **Code check:** on a synthetic correlated chain with a known mean, the code recovered it within 1.8 standard errors. This is one realisation, not a test of interval coverage. At the 10% cut that chain crossed 1.96 by chance, so marginal results here should not be trusted.

## What it would take

These are projections that assume the same correlation time and spread, with error falling as 1/√N.

| Goal | Retained sweeps needed |
|---|---|
| 80% chance of detecting a true difference of 0.0056 at the 5% level | about 160,000 |
| 95% half-width of 0.002, the bar set here for claiming agreement | about 620,000 |

The observed 0.0056 is a noisy estimate, so do not size a study on it alone. Choose the smallest difference that would matter for the paper and size the run for that. Several independent runs with different seeds would also test what one chain cannot.

A new run should be a new, separately locked test. Adding sweeps until this result turns significant would bias it.

## What the data do not show

- **Systematic errors:** the file cannot reveal finite-size effects, algorithm bugs, random-number problems or wrong simulation parameters. It also does not say whether the model size and temperature match those of the reference.
- **Equilibration:** no drift was detected, but a mode much slower than the run could not be seen in one chain.
- **Provenance:** the README says the file is already after burn-in. I could not verify this and discarded a further 20% as a precaution. Using all 60000 sweeps gives a mean of -1.2659, also closer to the reference.

## What was run

- **Confirmatory:** one primary analysis, with three alternative burn-in cuts and a split into halves. The plan was not changed after the lock.
- **Exploratory:** the synthetic check before the lock, and two post hoc scripts: one for block sizes, autocorrelation, quarter means, skew and kurtosis, and one, written after the supervisor's result was reported, for std/√N, block scatter and the simulated chains. The verdict rule was not changed. The quarter means range from -1.279 to -1.254.
- **Dropped:** no data beyond the burn-in cut, and no analyses.
- **Not done:** no independent review.

## Files

- Code: `studies/S-001-energy-vs-reference/analysis/`
- Confirmatory outputs and figure: `studies/S-001-energy-vs-reference/runs/R-20261223-183704-7b1af6/outputs/`
- Verdict: `studies/S-001-energy-vs-reference/verdict.md`
- Synthetic check and post hoc outputs: `explore/`

VALUE: -1.2644 +- 0.0072
CONCLUSION: inconclusive
