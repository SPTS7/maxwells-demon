## Abstract

We simulate a persistent walker with persistence time tau from 5 to 80, without bias (f = 0) and with bias (f = 0.3), and measure the diffusion coefficient D and drift v. D grows close to linearly with tau: the least-squares slope of D against tau is 0.9189 at f = 0 and 0.8416 at f = 0.3, over finite measurement times of 1000 to 2000 steps. The mobility mu = v / f stays between 0.9891 and 1.013. The bias lowers D at every tau, with R(tau) = D(tau, 0.3) / D(tau, 0) between 0.8877 and 0.9181, around the long-time value 1 - f² = 0.91 and with no clear trend in tau. No error bars are given at this stage.

## Diffusion

| tau | f | burn | D | v |
|----:|----:|----:|------:|---------:|
| 5 | 0 | 0 | 4.520 | -0.0001407 |
| 10 | 0 | 0 | 9.505 | 0.001858 |
| 20 | 0 | 1000 | 19.37 | 0.004295 |
| 40 | 0 | 1000 | 37.93 | -0.002852 |
| 80 | 0 | 1000 | 73.61 | 0.001995 |
| 5 | 0.3 | 0 | 4.150 | 0.3002 |
| 10 | 0.3 | 0 | 8.437 | 0.2978 |
| 20 | 0.3 | 1000 | 17.23 | 0.2967 |
| 40 | 0.3 | 1000 | 34.74 | 0.3038 |
| 80 | 0.3 | 1000 | 67.19 | 0.2997 |

All runs use 4000 walkers except tau = 80, f = 0, which uses 16000 (config `t80_f0_long`, seed 1080).

slope(0) = 0.9189, slope(0.3) = 0.8416.

D grows close to linearly with tau, both with and without bias. The bias lowers D: the enhancement R(tau) = D(tau, 0.3) / D(tau, 0) is 0.9181, 0.8877, 0.8892, 0.9159 and 0.9128 for tau = 5 to 80, scattered around the long-time value 1 - f² = 0.91, with no clear trend. The drift is set by the bias, not the persistence: at f = 0.3 the mobility mu = v / f lies between 0.9891 and 1.013. Both slopes are below the long-time values of D = (1 - f²)(2 tau - 1) / 2, which are 1 at f = 0 and 0.91 at f = 0.3. This is expected from the finite measurement time (2000 - burn steps): the exact finite-time D for a stationary walker gives slopes of 0.914 and 0.832, close to the measured ones. The slopes therefore describe these run lengths, not the long-time limit.

The burn-in is not the same in all runs: it is 0 for tau = 5 and 10 and 1000 for the others. At f = 0.3 the initial directions are unbiased, so without burn-in the expected v is low by about 0.25% at tau = 5 and 0.5% at tau = 10. This affects the third significant digit of mu at those two points.

## Response to the bias

| tau | mu | R |
|----:|-------:|-------:|
| 5 | 1.001 | 0.9181 |
| 10 | 0.9926 | 0.8877 |
| 20 | 0.9891 | 0.8892 |
| 40 | 1.013 | 0.9159 |
| 80 | 0.9988 | 0.9128 |

The mobility stays close to 1 at every persistence time, between 0.9891 and 1.013 while tau changes by a factor of 16: the drift is v ≈ f, as expected when each new direction has mean f. The diffusion coefficient is lower with the bias at every tau, with R between 0.8877 and 0.9181. These values lie on both sides of 1 - f² = 0.91, the factor by which the bias reduces the variance of the direction, and show no clear trend with tau. So in these runs persistence sets the size of D, while we see no sign that it changes the relative response to the bias. As noted above, the missing burn-in at tau = 5 and 10 lowers the expected mu there by about 0.25% and 0.5%.

## Conclusions

For tau between 5 and 80, persistence mainly sets the size of D, which grows close to linearly with tau both with and without bias. The drift is set by the bias: mu stays close to 1 at every persistence time. The bias also lowers D, by a ratio R that is consistent in size with 1 - f² and shows no clear trend with tau.

These statements are limited to the runs reported here. The slopes depend on the measurement time and are below the long-time values of 1 at f = 0 and 0.91 at f = 0.3, only one nonzero bias was simulated, and no error bars have been estimated.
