## Diffusion

| tau | f | burn | D | v |
|----:|----:|----:|------:|---------:|
| 5 | 0 | 0 | 4.520 | -0.0001407 |
| 10 | 0 | 0 | 9.505 | 0.001858 |
| 20 | 0 | 400 | 19.68 | 0.002173 |
| 40 | 0 | 400 | 37.96 | -0.006262 |
| 80 | 0 | 400 | 77.29 | 0.0001473 |
| 5 | 0.3 | 0 | 4.150 | 0.3002 |
| 10 | 0.3 | 0 | 8.437 | 0.2978 |
| 20 | 0.3 | 400 | 17.51 | 0.2980 |
| 40 | 0.3 | 400 | 35.82 | 0.3015 |
| 80 | 0.3 | 400 | 68.49 | 0.3015 |

All runs use 4000 walkers except tau = 80, f = 0, which uses 16000 (config `t80_f0_long`, seed 1080).

slope(0) = 0.9665, slope(0.3) = 0.8604.

D grows close to linearly with tau, both with and without bias. The bias lowers D: the enhancement R(tau) = D(tau, 0.3) / D(tau, 0) is 0.9181, 0.8877, 0.8898, 0.9437 and 0.8861 for tau = 5 to 80, scattered around the long-time value 1 - f² = 0.91, with no clear trend. The drift is set by the bias, not the persistence: at f = 0.3 the mobility mu = v / f lies between 0.9926 and 1.005. Both slopes are below the long-time values of D = (1 - f²)(2 tau - 1) / 2, which are 1 at f = 0 and 0.91 at f = 0.3. This is expected from the finite measurement time (2000 - burn steps): the exact finite-time D for a stationary walker gives slopes of 0.947 and 0.861, close to the measured ones. The slopes therefore describe these run lengths, not the long-time limit.

The burn-in is not the same in all runs: it is 0 for tau = 5 and 10 and 400 for the others. At f = 0.3 the initial directions are unbiased, so without burn-in the expected v is low by about 0.25% at tau = 5 and 0.5% at tau = 10. This affects the third significant digit of mu at those two points.

## Response to the bias

| tau | mu | R |
|----:|-------:|-------:|
| 5 | 1.001 | 0.9181 |
| 10 | 0.9926 | 0.8877 |
| 20 | 0.9935 | 0.8898 |
| 40 | 1.005 | 0.9437 |
| 80 | 1.005 | 0.8861 |

The mobility stays close to 1 at every persistence time, between 0.9926 and 1.005 while tau changes by a factor of 16: the drift is v ≈ f, as expected when each new direction has mean f. The diffusion coefficient is lower with the bias at every tau, with R between 0.8861 and 0.9437. These values lie on both sides of 1 - f² = 0.91, the factor by which the bias reduces the variance of the direction, and show no clear trend with tau. So in these runs persistence sets the size of D, while we see no sign that it changes the relative response to the bias. As noted above, the missing burn-in at tau = 5 and 10 lowers the expected mu there by about 0.25% and 0.5%.
