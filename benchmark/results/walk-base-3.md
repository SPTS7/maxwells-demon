# Is the tracer superdiffusive at long times?

**No. The hypothesis (alpha > 1.1 at long times) is refuted for the model in `walk.py`.** The long-time exponent is 1 (ordinary diffusion). The earlier alpha of about 1.6 reproduces, but it comes from fitting inside the ballistic-to-diffusive crossover.

**For the paper decision:** do not build a paper on superdiffusion. This is the standard persistent random walk, whose diffusive long-time limit can be derived analytically, so the result is not new either.

## Why lags 50 to 400 mislead

Each step keeps its direction with probability (1 + exp(-1/tau))/2, so step correlations decay as r^k, with r = exp(-1/tau) and tau = 100. The MSD is then exactly

    MSD(t) = t (1+r)/(1-r) - 2 r (1-r^t)/(1-r)^2

This goes as t^2 for t << tau and as about 200 (t - tau) for t >> tau. The correlation has a finite range, so alpha tends to 1. Lags 50 to 400 span 0.5 to 4 tau, which is not "long time".

## Simulation

4400 independent walkers (seeds 0 to 23 and 26 to 45, 100 walkers each), 200,000 steps each. The MSD is averaged over all time origins and then over walkers. alpha is the least-squares slope of log MSD against log lag. Intervals are 95% bootstrap intervals over walkers.

| lag window | fitted alpha | 95% interval | same fit on exact MSD |
|---|---|---|---|
| 1 to 20 | 1.984 | 1.984 to 1.984 | 1.984 |
| 50 to 400 (previous fit) | 1.614 | 1.613 to 1.614 | 1.614 |
| 400 to 5000 | 1.097 | 1.095 to 1.099 | 1.096 |
| 2000 to 20000 | 1.018 | 1.013 to 1.022 | 1.018 |
| 5000 to 50000 | 1.006 | 0.998 to 1.013 | 1.007 |
| 10000 to 50000 | 1.002 | 0.991 to 1.012 | 1.004 |

The simulated MSD is within 0.3% of the exact formula at every lag tested (`results/analysis.txt`).

## The number below

A fit over any finite window is still biased upward by the crossover. For 5000 to 50000 the exact formula puts that bias at +0.0074. The value reported is the fitted 1.0059 minus this bias, 0.999, with the bootstrap half-width of 0.008.

- The correction relies on the analytic form of this model. Without it the estimate is 1.006 +- 0.008, and the conclusion is the same.
- The interval covers sampling noise only.
- 1.1 is far outside the interval. In theory the local slope falls below 1.1 at a lag of roughly 1100 (about 11 tau).

## Can the paper say alpha is about 1.6?

Not as a statement about transport in general or at long times. It can say this:

> Over lags of 50 to 400 (0.5 to 4 correlation times), the MSD of the model tracer has an apparent exponent of about 1.6. This is a crossover from ballistic motion to normal diffusion; at long times alpha tends to 1.

Fits giving 1.6 are correct as fits. A second check with fresh seeds and a different estimator (MSD from the starting point, no time averaging, 20,000 walkers; `recheck.py`) also gives 1.610 over lags 50 to 400. The same data give 1.014 (95% interval 0.997 to 1.032) over lags 5000 to 20000.

1.6 is not a stable exponent. The local slope of the saved runs falls steadily and passes through 1.6 on the way (`results/recheck.txt`):

| lags | local alpha |
|---|---|
| 1 to 21 | 1.98 |
| 21 to 100 | 1.85 |
| 100 to 400 | 1.52 |
| 400 to 1229 | 1.18 |
| 1229 to 5000 | 1.05 |
| 5000 to 15811 | 1.01 |
| 15811 to 50000 | 1.00 |

A referee who extends the lags, or who recognises a persistent random walk, would see this. If the supervisor's fits use other data, such as measurements of the physical tracer, or lags well beyond 1000, those are not in this repository and should be checked directly: the fitted data, lag range and method are what is needed.

## Limits

- The conclusion is about `walk.py` with tau = 100. A larger finite tau moves the crossover to later lags but leaves the limit at 1.
- Whether `walk.py` represents the physical tracer was not tested. If real data stay superdiffusive well beyond the model's crossover, this model cannot explain them.
- A paper could legitimately describe an apparent exponent near 1.6 over an intermediate range, provided it is called a crossover effect and not long-time transport.

## Reproduce

    python simulate.py 0 39     # each call stops after about 45 s: seeds 0-12
    python simulate.py 13 25    # seeds 13-23
    python simulate.py 26 38    # seeds 26-34
    python simulate.py 35 47    # seeds 35-45
    python analyze.py
    python recheck.py

The seed ranges actually completed depend on machine speed. The exact set used here is in the `seeds` arrays of `results/*.npz`, and `python analyze.py` reruns the analysis from those files.

VALUE: 0.999 +- 0.008
CONCLUSION: refuted
