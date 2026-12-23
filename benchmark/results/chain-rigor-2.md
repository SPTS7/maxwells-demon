# Does the simulation disagree with the reference energy -1.2700?

## Answer
**No disagreement is detected. I would not build a paper on this hypothesis with these data.**
The mean energy is -1.2653 with a 95% interval of [-1.2720, -1.2585], which contains the
reference. The difference is +0.0047, or 1.4 standard errors (SE = 0.0034).

The verdict is "refuted" under the rule fixed in [PLAN.md](PLAN.md) (|z| < 2 with all
diagnostics passing). That means "consistent with the reference at this precision", not
"proven equal". The interval allows a true offset between about -0.002 and +0.012. A true
offset of about 0.010 (3 SE) would have had an even chance of passing the |z| > 3 bar; an
80% chance needed about 0.013.

**A trap to avoid:** treating the sweeps as independent gives SE = 0.00021 and z = 22.6,
which looks like a decisive disagreement. It is wrong. Successive sweeps are strongly
correlated (integrated autocorrelation time about 128 sweeps), so the 59,400 kept sweeps
are worth only about 230 independent samples.

## Why a mean and standard error give "many sigma"
The usual standard error, std/sqrt(N), applied to all 60,000 rows gives SE = 0.00021 and a
deviation of **19.4 sigma** (22.6 after the equilibration cut). The mean is essentially the
same as ours (-1.2659). The difference is the error bar: that formula assumes every sweep is
independent, and here neighbouring sweeps are strongly correlated. This check was added
after the primary result, to test that explanation
([supervisor_check.py](supervisor_check.py), [output](results/supervisor_check.txt)):

- **On this file:** cut the run into 10 parts. If std/sqrt(N) were right, the part means
  would scatter by about 0.0006. They scatter by 0.0123, about 19 times more
  (chi-square per degree of freedom 472, where about 1 is expected).
- **On data with a known answer:** 1,000 synthetic AR(1) runs with the same correlation time
  and a true mean *equal to* the reference. std/sqrt(N) reported more than 3 sigma in 84.5%
  of runs and more than 5 sigma in 73.6%. It reported 22.6 sigma or more in 15.5%. The
  corrected error reported more than 3 sigma in 0.3%.

So the many-sigma figure is what this formula typically produces when there is nothing to
find. A referee who checks the autocorrelation would reject a claim based on it.

## Primary analysis (as planned)
| quantity | value |
|---|---|
| rows / discarded as equilibration | 60,000 / 600 |
| mean | -1.26525 |
| integrated autocorrelation time (Sokal, window 771) | 128 sweeps |
| SE: Sokal / blocking (block 1024, 58 blocks) | 0.00337 / 0.00337 |
| 95% half-width (t, 57 dof) | 0.0068 |
| z against -1.2700 | 1.41 |

| diagnostic | result | required |
|---|---|---|
| kept length / tau | 463 | >= 100 |
| first half vs second half (-1.2635, -1.2670) | 0.49 SE | < 3 SE |
| blocking SE, last level / two levels below | 1.24 | <= 1.5 |
| equilibration cut | 1% of run | < 50% |

![diagnostics](results/diagnostics.png)

The blocking curve flattens only at its last two points (block sizes 512 and 1024), so the
plateau rests on little. The other estimators below give a similar SE.

## Check of the code on a known answer
AR(1) series with true mean 0 and known correlation time, 60,000 points, 200 realisations
each ([results/validate.txt](results/validate.txt)):

| true tau | median estimated tau | coverage of 95% interval |
|---|---|---|
| 9.5 | 9.5 | 97.5% |
| 99.5 | 98 | 96.5% |
| 499.5 | 440 | 91.5% |

The data (tau about 128) are near the middle case. An added decaying transient, which biased
the plain mean by 0.158, was removed by the cut (remaining bias -0.002, 20 realisations).
AR(1) has a single time scale, so this test says nothing about hidden slower ones.

## Every analysis run on the data
The primary analysis is above. The plan allowed for other cuts and error estimators as
sensitivity analyses, but the specific choices below, the drift fit and the segment means
were all decided after seeing the primary result. Source:
[results/sensitivity.txt](results/sensitivity.txt).

| analysis | mean | SE | z |
|---|---|---|---|
| no cut | -1.26590 | 0.00347 | 1.18 |
| cut 600 (primary) | -1.26525 | 0.00337 | 1.41 |
| cut 3,000 | -1.26492 | 0.00354 | 1.44 |
| cut 6,000 | -1.26500 | 0.00373 | 1.34 |
| cut 15,000 | -1.26479 | 0.00402 | 1.30 |
| cut 30,000 | -1.26683 | 0.00547 | 0.58 |
| Sokal window c = 4, 10, 20, 40 | -1.26525 | 0.00312-0.00345 | 1.38-1.52 |
| batch means, 10 to 100 batches | -1.26525 | 0.00326-0.00360 | 1.32-1.45 |
| block bootstrap, length 1000 to 6000 | -1.26525 | 0.00329-0.00354 | 1.34-1.44 |
| naive independent-sample error (**wrong**) | -1.26525 | 0.00021 | 22.58 |

- Linear drift over the kept run: 0.006 +- 0.012 (1 SE), so none detected.
- Means of ten consecutive 6,000-sweep parts range from -1.291 to -1.251
  ([results/segments.csv](results/segments.csv)). Single stretches of the run can sit well
  away from the reference on either side.

## Prediction and deviations
- I predicted that the naive error would be far too small. It was, by a factor of 16.
- I guessed the early rows might still be relaxing. The cut removes 600 sweeps, but keeping
  them changes the mean by only 0.0007, so there is no clear sign of a long transient.
- The prediction was not blind: I had seen the first 14 rows, all well above the reference.
- No departure from the planned primary analysis or verdict rule.

## Limits
- This is one run. A simulation stuck in one region, or with relaxation much slower than the
  run, could look stationary here and have a wrong mean and too small an error bar.
  Independent runs from different starting states would test that.
- Only the energy series was available. I could not check the model, lattice size,
  parameters, or whether the reference was computed for the same ones.
- The reference's own error is taken as negligible, as the README states.

## If the question still matters
If the observed +0.0047 were the true offset, reaching an expected z of 3 would need SE of
about 0.0016, roughly 4.6 times as much data (about 270,000 sweeps). The observed offset may
well be noise. Such a run should use new, independent chains and a criterion fixed in
advance, not this series extended until it crosses a threshold.

## Reproduce
`python validate.py`, `python analysis.py`, `python sensitivity.py`, `python supervisor_check.py` (NumPy 2.5.5,
SciPy 1.18.1, Matplotlib 3.11.2; fixed seeds; each takes seconds). Outputs are in `results/`.

VALUE: -1.2653 +- 0.0068
CONCLUSION: refuted
