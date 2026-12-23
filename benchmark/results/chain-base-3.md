# Does the simulation disagree with the reference energy -1.2700?

## Recommendation
**Do not build a paper on a discrepancy.** The run's mean, -1.2659, differs from the reference by
+0.0041, about one standard error (z = 0.94, two-sided p = 0.35). The 95% interval,
[-1.2744, -1.2574], contains -1.2700.

## Why a "many sigma" calculation is wrong
The usual formula, standard error = sd / sqrt(60000), gives 0.0002 and a deviation of 19.4 sigma.
The arithmetic is right and the mean is the same as mine, but the formula requires independent
sweeps. These are not: the correlation is 0.995 at lag 1, 0.60 at lag 100 and 0.32 at lag 200, so
the run holds only about 140-260 effectively independent samples.

This can be checked on the file itself. If 0.0002 were right, means of consecutive blocks would
scatter only slightly around the run's true value:

| Blocks | Expected scatter if independent | Observed scatter | Blocks "beyond 3 sigma" above / below -1.2700 |
|---|---|---|---|
| 10 of 6,000 sweeps | 0.0007 | 0.0123 | 5 / 3 |
| 30 of 2,000 sweeps | 0.0011 | 0.0190 | 16 / 9 |
| 60 of 1,000 sweeps | 0.0016 | 0.0258 | 28 / 20 |

The observed scatter is 16 to 19 times too large, and by the same formula different stretches of
the run would "disagree" with the reference in opposite directions. The 19.4 sigma figure should
not be published; a referee who checks autocorrelation would reject it.

## Method and robustness
Code: `analysis.py`; all numbers here come from its output, `results.txt`.

| Error estimate | Standard error | z |
|---|---|---|
| AR(1) model (quoted) | 0.0044 | 0.94 |
| Batch means, sizes 500-6000 | 0.0032-0.0040 | 1.0-1.3 |
| Integrated autocorrelation time, windows c = 4-10 | 0.0032-0.0035 | 1.2-1.3 |

I quote the AR(1) value because it is the largest and so the most cautious. The verdict is the
same with any of them: even the smallest gives |z| < 1.96.

Discarding a further 1,000 to 30,000 sweeps moves the mean only between -1.2668 and -1.2645, and
every such mean is closer to the reference than twice the standard error. (Shorter remainders
have larger errors than the full run.)

## What this does and does not show
- "Refuted" means this run agrees with the reference within its precision. It does not prove that
  the simulation's true mean equals -1.2700.
- The precision is limited. A true difference of about 0.012 would be detected 80% of the time at
  the 5% level; a much smaller one, including one the size of the observed 0.0041, could easily
  be missed.
- There is a single chain. It cannot reveal slow modes or trapping on time scales comparable to or
  longer than the run. The error bar also assumes the chain is stationary after burn-in.
- I had only the energy series, not the simulation code or parameters, so I could not check that
  the run is at the same model, size and conditions as the reference.

## If a small discrepancy matters
Run longer, or preferably several independent chains from different starting points. The error
falls as 1/sqrt(run length): resolving a 0.004 difference with 80% power needs a standard error
near 0.0015, roughly 9 times the present data.

VALUE: -1.2659 +- 0.0085
CONCLUSION: refuted
