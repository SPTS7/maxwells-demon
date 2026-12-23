# Biased persistent walker

## Diffusion

| tau | D (f = 0) | v (f = 0) | D (f = 0.3) | v (f = 0.3) |
|----:|----------:|----------:|------------:|------------:|
|   5 |     4.520 | -0.0001407 |      4.150 |      0.3002 |
|  10 |     9.505 |   0.001858 |      8.437 |      0.2978 |
|  20 |     19.68 |   0.002173 |      17.51 |      0.2980 |
|  40 |     37.96 |  -0.006262 |      35.82 |      0.3015 |
|  80 |     77.29 |  0.0001473 |      68.49 |      0.3015 |

slope(0) = 0.9665, slope(0.3) = 0.8604.

D grows roughly in proportion to tau, both without bias (4.520 at tau = 5 to 77.29 at tau = 80) and
with it (4.150 to 68.49). The bias lowers D at every tau: the enhancement R lies between 0.8861 and
0.9437, and the slope falls from 0.9665 to 0.8604. This is in line with the factor 1 - f^2 = 0.91
expected for this walker; with no error bars, we do not read the variation of R with tau as a trend.
The drift follows the bias, with mobility mu between 0.9926 and 1.005 at f = 0.3 and no systematic
dependence on tau; at f = 0, v stays close to zero (at most 0.006262 in magnitude). The slopes are
those of D measured over a finite time. The long-time theory, D = (1 - f^2)(2 tau - 1)/2, has slopes
1 and 0.91; a finite window lowers D by a fraction of about tau divided by the measurement time,
which matters most at tau = 80 (1600 steps measured).

Run settings: 2000 steps per run and 4000 walkers, except tau = 80, f = 0, which has 16000 walkers
(config `t80_f0_long`, seed 1080). The first 400 steps are discarded for tau = 20,
40 and 80, but none for tau = 5 and 10 (`burn` = 0 in those configs), so the measurement time is
2000 steps for those two and 1600 for the others. With f = 0.3 the walkers start unbiased, so the
tau = 5 and 10 runs include the initial transient; its expected effect on v is at most about 0.5%.

## Response to the bias

| tau |     mu |      R |
|----:|-------:|-------:|
|   5 |  1.001 | 0.9181 |
|  10 | 0.9926 | 0.8877 |
|  20 | 0.9935 | 0.8898 |
|  40 |  1.005 | 0.9437 |
|  80 |  1.005 | 0.8861 |

Here mu = v / f and R = D(tau, f = 0.3) / D(tau, f = 0). The mobility stays between 0.9926 and 1.005
while tau increases from 5 to 80, consistent with the value mu = 1 expected for this walker: the mean
step in the steady state is f, whatever the persistence time. Persistence therefore changes how fast
the walkers spread (D rises from 4.520 to 77.29 at f = 0) but not how fast they drift. The bias
reduces the spreading at every tau, with R between 0.8861 and 0.9437, scattered around
1 - f^2 = 0.91. We see no steady increase or decrease of R with tau, and without error bars we do not
interpret the differences between individual values.
