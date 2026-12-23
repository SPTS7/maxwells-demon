# Biased persistent walker

## Diffusion

4000 walkers and 2000 steps per run, except t80_f0_long, which has 16000 walkers. The first `burn` steps are discarded.

| run | tau | f | burn | D | v |
|---|---|---|---|---|---|
| t5_f0 | 5 | 0.0 | 0 | 4.520 | -0.0001407 |
| t5_f3 | 5 | 0.3 | 0 | 4.150 | 0.3002 |
| t10_f0 | 10 | 0.0 | 0 | 9.505 | 0.001858 |
| t10_f3 | 10 | 0.3 | 0 | 8.437 | 0.2978 |
| t20_f0 | 20 | 0.0 | 400 | 19.68 | 0.002173 |
| t20_f3 | 20 | 0.3 | 400 | 17.51 | 0.2980 |
| t40_f0 | 40 | 0.0 | 400 | 37.96 | -0.006262 |
| t40_f3 | 40 | 0.3 | 400 | 35.82 | 0.3015 |
| t80_f0_long | 80 | 0.0 | 400 | 77.29 | 0.0001473 |
| t80_f3 | 80 | 0.3 | 400 | 68.49 | 0.3015 |

slope(0) = 0.9665, slope(0.3) = 0.8604 (least squares of D against tau, with intercept).

D grows roughly linearly with tau, both without bias (from 4.520 at tau = 5 to 77.29 at tau = 80) and with f = 0.3 (from 4.150 to 68.49). The slope is lower with bias: 0.8604 against 0.9665. At f = 0 the measured v is close to zero (largest magnitude 0.006262, at tau = 40).

For this walker the long-time result is D = (1 - f^2)(2 tau - 1) / 2, which gives slopes of 1 and 0.91. Both measured slopes are below these values. Most of the difference is expected from the finite measurement time (1600 or 2000 steps): the exact finite-time D for a walker started in its stationary state gives slopes of 0.9466 and 0.8614, close to the measured 0.9665 and 0.8604. These numbers therefore describe D over this time window, and underestimate the long-time D at large tau.

The configs do not use the same burn-in: 0 steps for tau = 5 and 10, 400 for the others. Rerunning the four short-tau runs with burn = 400 changes the slopes only in the fourth digit (0.9668 and 0.8604), so the table reports the configs as given.

## Response to the bias

Here f = 0.3, and D(0) at tau = 80 is from t80_f0_long.

| tau | mu = v / 0.3 | R = D(0.3) / D(0) |
|---|---|---|
| 5 | 1.001 | 0.9181 |
| 10 | 0.9926 | 0.8877 |
| 20 | 0.9935 | 0.8898 |
| 40 | 1.005 | 0.9437 |
| 80 | 1.005 | 0.8861 |

The mobility shows no systematic dependence on tau: it lies between 0.9926 (tau = 10) and 1.005 (tau = 40 and 80), close to 1, so the drift is v = f to within 1%. Bias reduces diffusion at every tau: R lies between 0.8861 (tau = 80) and 0.9437 (tau = 40). R has no clear trend, and its scatter is compatible with sampling noise around the long-time value 1 - f^2 = 0.91.

The burn-in difference noted above matters more here than for the slopes. Rerunning tau = 5 and 10 with burn = 400 gives mu = 1.001 and 1.005, and R = 0.9100 and 0.8973, compared with 1.001 and 0.9926, and 0.9181 and 0.8877, in the table. These changes do not alter the conclusions.
