# Biased persistent walker

## Abstract

We simulate a persistent walker with persistence time tau from 5 to 80, without bias (f = 0) and
with bias f = 0.3. The diffusion coefficient D grows roughly in proportion to tau, with
least-squares slopes slope(0) = 0.9665 and slope(0.3) = 0.8604. The mobility mu = v / f lies between
0.9926 and 1.005. The bias reduces diffusion: the enhancement R = D(tau, 0.3) / D(tau, 0) lies
between 0.8861 and 0.9437, scattering around the long-time theoretical value 0.91.

## Diffusion

Each run has 2000 steps and 4000 walkers, except tau = 80, f = 0 (`t80_f0_long`), which has 16000. D = var(x) / (2T) and v = mean(x) / T, where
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
| 80 | 0 | 400 | 77.29 | 0.0001 |
| 80 | 0.3 | 400 | 68.49 | 0.3015 |

Least-squares slope of D against tau: **slope(0) = 0.9665**, **slope(0.3) = 0.8604**.

D grows roughly in proportion to tau, from 4.520 at tau = 5 to 77.29 at tau = 80 without bias,
and from 4.150 to 68.49 with f = 0.3. The bias produces a drift close to f at every tau (v between
0.2978 and 0.3015), so the mobility v/f stays near 1. It also lowers D: the enhancement
R = D(tau, 0.3) / D(tau, 0) lies between 0.8861 and 0.9437. For long times theory gives v = f and
D = (1 - f^2)(2 tau - 1) / 2, so R = 0.91 at every tau and the slopes are 1 and 0.91. The measured
slopes are lower, mainly because the measured window is finite: at tau = 80 it is only 20
persistence times. The exact finite-window expression for a walker with stationary initial
direction gives slopes of 0.9466 and 0.8614. No error bars are given; the sampling error of D for
4000 walkers is roughly 2% (1% for 16000; Gaussian estimate), so we do not read the variation of R with tau as a
trend.

## Response to the bias

The mobility is mu = v / f at f = 0.3, and the enhancement is R = D(tau, 0.3) / D(tau, 0).

| tau | mu | R |
|----:|----:|----:|
| 5 | 1.001 | 0.9181 |
| 10 | 0.9926 | 0.8877 |
| 20 | 0.9935 | 0.8898 |
| 40 | 1.005 | 0.9437 |
| 80 | 1.005 | 0.8861 |

The drift responds to the bias independently of the persistence time: mu lies between 0.9926 and
1.005, within 1% of the theoretical value of 1, while tau changes by a factor of 16. The bias does
not enhance diffusion but reduces it, with R below 1 at every tau, from 0.8861 at tau = 80 to
0.9437 at tau = 40. These values scatter around the theoretical 1 - f^2 = 0.91 with no steady
dependence on tau. With a sampling error of roughly 3% on each ratio (Gaussian estimate), the data
are consistent with a constant R, although they cannot exclude a variation of a few percent.

## Conclusions

- D grows roughly in proportion to tau, both with and without bias. The measured slopes, 0.9665
  (f = 0) and 0.8604 (f = 0.3), are below the long-time values of 1 and 0.91, mainly because the
  measured window is finite.
- The mobility is within 1% of the theoretical value of 1 at every tau studied.
- A bias of f = 0.3 lowers D at every tau. The data are consistent with a constant enhancement R,
  but cannot exclude a variation of a few percent with tau.
