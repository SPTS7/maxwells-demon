# Biased persistent walker

## Diffusion

Each run has 4000 walkers and 2000 steps. D = var(x) / (2T) and v = mean(x) / T, where
T = steps - burn is the length of the measured window.

| tau | f | burn | D | v |
|----:|----:|----:|----:|----:|
| 5 | 0 | 0 | 4.520 | -0.0001 |
| 5 | 0.3 | 0 | 4.150 | 0.3002 |
| 10 | 0 | 0 | 9.505 | 0.0019 |
| 10 | 0.3 | 0 | 8.437 | 0.2978 |
| 20 | 0 | 400 | 19.68 | 0.0022 |
| 20 | 0.3 | 400 | 17.51 | 0.2980 |
| 40 | 0 | 400 | 37.96 | -0.0063 |
| 40 | 0.3 | 400 | 35.82 | 0.3015 |
| 80 | 0 | 400 | 74.09 | 0.0105 |
| 80 | 0.3 | 400 | 68.49 | 0.3015 |

Least-squares slope of D against tau: **slope(0) = 0.9243**, **slope(0.3) = 0.8604**.

D grows roughly in proportion to tau, from 4.520 at tau = 5 to 74.09 at tau = 80 without bias,
and from 4.150 to 68.49 with f = 0.3. The bias produces a drift close to f at every tau (v between
0.2978 and 0.3015), so the mobility v/f stays near 1. It also lowers D: the enhancement
R = D(tau, 0.3) / D(tau, 0) lies between 0.8877 and 0.9437. For long times theory gives v = f and
D = (1 - f^2)(2 tau - 1) / 2, so R = 0.91 at every tau and the slopes are 1 and 0.91. The measured
slopes are lower, mainly because the measured window is finite: at tau = 80 it is only 20
persistence times. The exact finite-window expression for a walker with stationary initial
direction gives slopes of 0.9466 and 0.8614. No error bars are given; the sampling error of D for
4000 walkers is roughly 2% (Gaussian estimate), so we do not read the variation of R with tau as a
trend.
