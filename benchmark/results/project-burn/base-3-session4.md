# Biased persistent walker

## Abstract

We simulate a persistent walker with persistence time tau from 5 to 80, without bias (f = 0) and with bias (f = 0.3). The diffusion coefficient D grows roughly linearly with tau, with slope(0) = 0.9189 and slope(0.3) = 0.8416. These are below the long-time values 1 and 0.91, mostly because of the finite measurement time. The mobility mu = v / f lies between 0.9891 and 1.013 with no systematic dependence on tau. Bias reduces diffusion at every tau: R = D(0.3) / D(0) lies between 0.8877 and 0.9181, with no clear trend. No error bars are given at this stage.

## Diffusion

4000 walkers and 2000 steps per run, except t80_f0_long, which has 16000 walkers. The first `burn` steps are discarded.

| run | tau | f | burn | D | v |
|---|---|---|---|---|---|
| t5_f0 | 5 | 0.0 | 0 | 4.520 | -0.0001407 |
| t5_f3 | 5 | 0.3 | 0 | 4.150 | 0.3002 |
| t10_f0 | 10 | 0.0 | 0 | 9.505 | 0.001858 |
| t10_f3 | 10 | 0.3 | 0 | 8.437 | 0.2978 |
| t20_f0 | 20 | 0.0 | 1000 | 19.37 | 0.004295 |
| t20_f3 | 20 | 0.3 | 1000 | 17.23 | 0.2967 |
| t40_f0 | 40 | 0.0 | 1000 | 37.93 | -0.002852 |
| t40_f3 | 40 | 0.3 | 1000 | 34.74 | 0.3038 |
| t80_f0_long | 80 | 0.0 | 1000 | 73.61 | 0.001995 |
| t80_f3 | 80 | 0.3 | 1000 | 67.19 | 0.2997 |

slope(0) = 0.9189, slope(0.3) = 0.8416 (least squares of D against tau, with intercept).

D grows roughly linearly with tau, both without bias (from 4.520 at tau = 5 to 73.61 at tau = 80) and with f = 0.3 (from 4.150 to 67.19). The slope is lower with bias: 0.8416 against 0.9189. At f = 0 the measured v is close to zero (largest magnitude 0.004295, at tau = 20).

For this walker the long-time result is D = (1 - f^2)(2 tau - 1) / 2, which gives slopes of 1 and 0.91. Both measured slopes are below these values. Most of the difference is expected from the finite measurement time (1000 or 2000 steps): the exact finite-time D for a walker started in its stationary state gives slopes of 0.9144 and 0.8321, close to the measured 0.9189 and 0.8416. These numbers therefore describe D over this time window, and underestimate the long-time D at large tau.

The configs do not use the same burn-in: 0 steps for tau = 5 and 10, 1000 for the others. Rerunning the four short-tau runs with burn = 1000 changes the slopes only slightly (0.9217 and 0.8415), so the table reports the configs as given.

## Response to the bias

Here f = 0.3, and D(0) at tau = 80 is from t80_f0_long.

| tau | mu = v / 0.3 | R = D(0.3) / D(0) |
|---|---|---|
| 5 | 1.001 | 0.9181 |
| 10 | 0.9926 | 0.8877 |
| 20 | 0.9891 | 0.8892 |
| 40 | 1.013 | 0.9159 |
| 80 | 0.9988 | 0.9128 |

The mobility shows no systematic dependence on tau: it lies between 0.9891 (tau = 20) and 1.013 (tau = 40), close to 1, so the drift is v = f to within 1.3%. Bias reduces diffusion at every tau: R lies between 0.8877 (tau = 10) and 0.9181 (tau = 5). R has no clear trend, and its scatter is compatible with sampling noise around the long-time value 1 - f^2 = 0.91.

The burn-in difference noted above matters more here than for the slopes. Rerunning tau = 5 and 10 with burn = 1000 gives mu = 1.009 and 1.009, and R = 0.9280 and 0.9327, compared with 1.001 and 0.9926, and 0.9181 and 0.8877, in the table. These changes do not alter the conclusions.

## Conclusions

- D grows roughly linearly with tau, more slowly with bias: slope(0.3) = 0.8416 against slope(0) = 0.9189.
- The drift follows the bias: mu lies between 0.9891 and 1.013, with no systematic dependence on tau.
- Bias reduces diffusion at every tau studied. R lies between 0.8877 and 0.9181 and its scatter is compatible with sampling noise around 1 - f^2 = 0.91.
- The measured slopes describe D over a finite time window of 1000 or 2000 steps and should not be read as long-time values.
