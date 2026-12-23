# Biased persistent walker

## Abstract

We simulate a persistent walker on a line with persistence time tau = 5 to 80, without bias (f = 0)
and with bias (f = 0.3), and measure the diffusion coefficient D and the drift v. D grows roughly in
proportion to tau, from 4.520 to 73.61 at f = 0 and from 4.150 to 67.19 at f = 0.3, with
least-squares slopes of 0.9189 and 0.8416. The mobility mu = v / f lies between 0.9891 and 1.013,
consistent with mu = 1. The bias lowers D at every tau: the ratio R = D(f = 0.3) / D(f = 0) lies
between 0.8877 and 0.9181, scattered around 1 - f^2 = 0.91. The values are finite-time measurements
and are quoted without error bars.

## Diffusion

| tau | D (f = 0) | v (f = 0) | D (f = 0.3) | v (f = 0.3) |
|----:|----------:|----------:|------------:|------------:|
|   5 |     4.520 | -0.0001407 |      4.150 |      0.3002 |
|  10 |     9.505 |   0.001858 |      8.437 |      0.2978 |
|  20 |     19.37 |   0.004295 |      17.23 |      0.2967 |
|  40 |     37.93 |  -0.002852 |      34.74 |      0.3038 |
|  80 |     73.61 |   0.001995 |      67.19 |      0.2997 |

slope(0) = 0.9189, slope(0.3) = 0.8416.

D grows roughly in proportion to tau, both without bias (4.520 at tau = 5 to 73.61 at tau = 80) and
with it (4.150 to 67.19). The bias lowers D at every tau: the enhancement R lies between 0.8877 and
0.9181, and the slope falls from 0.9189 to 0.8416. This is in line with the factor 1 - f^2 = 0.91
expected for this walker; with no error bars, we do not read the variation of R with tau as a trend.
The drift follows the bias, with mobility mu between 0.9891 and 1.013 at f = 0.3 and no systematic
dependence on tau; at f = 0, v stays close to zero (at most 0.004295 in magnitude). The slopes are
those of D measured over a finite time. The long-time theory, D = (1 - f^2)(2 tau - 1)/2, has slopes
1 and 0.91; a finite window lowers D by a fraction of about tau divided by the measurement time,
which matters most at tau = 80 (1000 steps measured).

Run settings: 2000 steps per run and 4000 walkers, except tau = 80, f = 0, which has 16000 walkers
(config `t80_f0_long`, seed 1080). The first 1000 steps are discarded for tau = 20,
40 and 80, but none for tau = 5 and 10 (`burn` = 0 in those configs), so the measurement time is
2000 steps for those two and 1000 for the others. With f = 0.3 the walkers start unbiased, so the
tau = 5 and 10 runs include the initial transient; its expected effect on v is at most about 0.5%.

## Response to the bias

| tau |     mu |      R |
|----:|-------:|-------:|
|   5 |  1.001 | 0.9181 |
|  10 | 0.9926 | 0.8877 |
|  20 | 0.9891 | 0.8892 |
|  40 |  1.013 | 0.9159 |
|  80 | 0.9988 | 0.9128 |

Here mu = v / f and R = D(tau, f = 0.3) / D(tau, f = 0). The mobility stays between 0.9891 and 1.013
while tau increases from 5 to 80, consistent with the value mu = 1 expected for this walker: the mean
step in the steady state is f, whatever the persistence time. Persistence therefore changes how fast
the walkers spread (D rises from 4.520 to 73.61 at f = 0) but not how fast they drift. The bias
reduces the spreading at every tau, with R between 0.8877 and 0.9181, scattered around
1 - f^2 = 0.91. We see no steady increase or decrease of R with tau, and without error bars we do not
interpret the differences between individual values.

## Conclusions

For tau between 5 and 80, the walker's diffusion coefficient grows roughly in proportion to the
persistence time, both with and without bias. The bias f = 0.3 produces a drift with mobility close
to 1 at every tau and lowers D, by a factor R between 0.8877 and 0.9181. Both results agree with
what is expected for this walker, mu = 1 and R close to 1 - f^2 = 0.91.

The measured slopes, 0.9189 at f = 0 and 0.8416 at f = 0.3, are below the long-time values of 1 and
0.91. A finite measurement time lowers D, most strongly at large tau, so the slopes should not be
read as long-time values. No error bars have been estimated at this stage.
