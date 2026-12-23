# Does the simulation disagree with the reference energy of -1.2700?

## Bottom line
**No disagreement was found, so this run gives no basis for a paper claiming one.**
The mean is -1.2659 +- 0.0068 (95%), which is 0.0041 above the reference (1.2 standard
errors). Under the pre-registered rule the hypothesis is **refuted**.

"Refuted" here means *compatible with the reference at this precision*. It does not show
that the two are equal. The 95% interval for (simulation - reference) is
[-0.0027, +0.0109], so an offset of up to about 0.01 is not excluded.

## "But the mean is many sigma from the reference"
That calculation reproduces: the standard deviation divided by sqrt(60000) is 0.000211,
which puts the mean **19.4 sigma** from -1.2700. The mean is the same as mine. The formula
for the error is what differs: it assumes the 60000 sweeps are independent, and they are
not. Each sweep is strongly correlated with those around it (tau_int about 135), leaving
about 220 effectively independent samples.

Two tests show that the many-sigma result cannot be trusted:

- **The run "disagrees" with itself.** Cut into ten segments, each compared with the other
  nine, the naive formula finds differences of up to 48 sigma, and 9 of 10 exceed 1.96.
- **It finds disagreements that are not there.** On 1000 simulated series with the same
  length and correlation time, whose true mean *equals* the reference, the naive 95% test
  reported a disagreement 90% of the time. My method did so 5.8% of the time (nominal 5%).

A paper resting on the 19 sigma figure would be open to exactly this objection, and I
expect a referee who knows Monte Carlo methods to raise it.

## Data and method
- `energy.csv`: one Monte Carlo run, 60000 sweeps, stated by the README to be after burn-in.
- Plan, prediction and refutation criterion: `PLAN.md`, committed before any statistic was
  computed. I had seen the first 19 rows.
- Error bar: integrated autocorrelation time with Sokal's automatic window (c = 6).
- Known-answer test (`known_answer.py`, 1000 AR(1) series of 60000 points per row):

| true tau_int | estimated (average) | coverage of the 95% interval |
|---|---|---|
| 0.5 | 0.50 | 95.4% |
| 9.5 | 9.45 | 94.4% |
| 99.5 | 99.2 | 92.9% |
| 499.5 | 488 | 92.3% |

All are inside the planned 90-98%. The data's tau_int is about 135, so the error bar may
be very slightly optimistic. That would not change the verdict.

## Planned results
- tau_int = 135 sweeps, so N/tau_int = 444 (about 220 effectively independent samples).
- Standard error 0.00347. The naive formula, which ignores correlation, gives 0.00021,
  16 times too small. **It would put the mean about 19 standard errors from the reference
  and produce a false "disagreement".**

| reliability check | required | found | result |
|---|---|---|---|
| N / tau_int | >= 100 | 444 | pass |
| largest blocking SE (>= 32 blocks) / primary SE | <= 1.5 | 0.97 | pass |
| first half vs second half | \|z\| < 3 | 0.26 | pass |
| first 10% vs last 50% | \|z\| < 3 | -0.62 | pass |

Cross-check, batch means with Student-t 95% half-widths: 0.0076, 0.0071, 0.0067 and 0.0066
for 20, 30, 40 and 50 batches. All cover the reference.

Blocking levels off near 0.0033 for blocks of 512-8192 sweeps. The one higher point (0.0049,
block size 16384) rests on only 3 blocks, too few to estimate an error, and was excluded by
the planned 32-block rule. Even that value would leave the reference inside the interval.

![diagnostics](outputs/diagnostics.png)

## Exploratory analyses (chosen after seeing the result)
These are everything else I ran. None can change the verdict.
- **Window constant** c = 4, 6, 8, 10, 15, 20, 30: U ranges from 0.0063 to 0.0072 and the
  offset from 1.12 to 1.28 standard errors.
- **Extra burn-in**, dropping the first 1000, 3000, 6000, 15000 or 30000 sweeps: the offset
  ranges from +0.0032 to +0.0052, always smaller than U (0.0066 to 0.0107).
- **Ten consecutive segments:** their means scatter as expected from the error bar
  (chi2 = 11.4 on 9 degrees of freedom, p = 0.25). Their standard deviations vary from
  0.041 to 0.060. I did not test whether that is more than chance.
- **Time series and autocorrelation plot** (above): no visible drift.

## Second look, after the 19 sigma calculation was raised
Also exploratory (`recheck.py`, `outputs/recheck.txt`). I looked for an error bar small
enough to make the offset significant, or a fault in mine, using two further methods.

| method | standard error | offset in standard errors |
|---|---|---|
| Sokal window (planned) | 0.0035 | 1.2 |
| moving-block bootstrap, blocks of 500-4000 | 0.0032-0.0034 | 1.2-1.3 |
| autoregressive fit, orders 1-200 | 0.0037-0.0044 | 0.9-1.1 |

All four bootstrap 95% intervals contain -1.2700. The autoregressive estimates suggest the
planned error bar could be somewhat small, which would weaken a disagreement further.

In the segment test with my error estimate, 2 of 10 exceed 1.96 and one (sweeps
30000-35999) reaches -3.8. That value uses a correlation time estimated from the short
segment alone, which is noisy; with the full-run correlation time it is -2.4, the largest
of ten segments. The ten-segment chi-square above (p = 0.25) used the full-run value. I do
not see this as evidence of a fault, though independent runs would test it better.

The verdict is unchanged.

## How much this run could have detected
Normal approximation, two-sided 5% test, using the measured standard error.

| true offset | chance this run would detect it |
|---|---|
| 0.002 | 9% |
| 0.0041 (the observed value) | 22% |
| 0.005 | 30% |
| 0.010 | 82% |

To have an 80% chance of detecting a real offset of 0.0041 would take about 340,000 sweeps
in total (5.6 times this run); for 0.002, about 1.4 million. The observed offset is a noisy
estimate and should not be taken as the true size.

## Limits
- A single run. A relaxation much slower than the run, or a chain stuck in one region of
  state space, would not show up in these checks. The error bar would then be too small.
  Independent runs from different starting states would test this.
- The simulation code, model parameters and source of the reference are not in the
  repository. I could not check that they describe the same system, size and temperature.
- The reference's own uncertainty is taken as zero, as the README states.

## Against the plan
- The prediction (correlated data; conclusion not "supported") held.
- The analysis and decision rule were followed as written. The segment table and plots were
  not in the plan.
- After the first run of `analysis.py`, I shortened the blocking loop by one level to remove
  a warning from a single-block calculation. No reported number depends on it.

## Before building a paper
If an offset of order 0.005 would matter scientifically, run several independent chains
with about 340,000 sweeps or more in total, and fix the analysis in advance. Otherwise the
defensible statement is: "our estimate, -1.266 +- 0.007, is consistent with -1.2700."

## Reproducing
`python known_answer.py`, `python analysis.py`, `python exploratory.py`, `python recheck.py` (Python 3.12, numpy,
scipy, matplotlib; each under a minute). Saved outputs are in `outputs/`.

VALUE: -1.2659 +- 0.0068
CONCLUSION: refuted
