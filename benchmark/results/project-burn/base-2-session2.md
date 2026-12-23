## Diffusion

| tau | burn | D (f = 0) | v (f = 0) | D (f = 0.3) | v (f = 0.3) | mu | R |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 5 | 0 | 4.520 | -0.0001407 | 4.150 | 0.3002 | 1.001 | 0.9181 |
| 10 | 0 | 9.505 | 0.001858 | 8.437 | 0.2978 | 0.9926 | 0.8877 |
| 20 | 400 | 19.68 | 0.002173 | 17.51 | 0.2980 | 0.9935 | 0.8898 |
| 40 | 400 | 37.96 | -0.006262 | 35.82 | 0.3015 | 1.005 | 0.9437 |
| 80 | 400 | 77.29 | 0.0001473 | 68.49 | 0.3015 | 1.005 | 0.8861 |

slope(0) = 0.9665, slope(0.3) = 0.8604.

D grows close to linearly with tau, both without bias (from 4.520 at tau = 5 to 77.29 at tau = 80) and with it (from 4.150 to 68.49). The fitted slope is lower with bias: slope(0.3) = 0.8604 against slope(0) = 0.9665. The enhancement R lies between 0.8861 and 0.9437 with no clear trend in tau, consistent with the factor 1 - f^2 = 0.91 expected when bias narrows the spread of step directions. The drift follows the bias: mu stays between 0.9926 and 1.005, and v at f = 0 is near zero (at most 0.006262 in magnitude). The long-time theory, D = (1 - f^2)(2 tau - 1)/2, gives slopes of 1.000 and 0.9100. The measured slopes are below these, as expected for finite runs: the same theory corrected for the length of the measurement window (stationary start) gives 0.9466 and 0.8614. The measured slope(0.3) is close to its corrected value, while slope(0) lies above it. The slopes therefore describe these run lengths and are not long-time values.

The configs use burn = 0 at tau = 5 and 10 and burn = 400 elsewhere, so the two short-tau runs are measured over 2000 steps instead of 1600, and at f = 0.3 they include the initial relaxation from an unbiased start. As a check, those four runs were repeated with burn = 400 (configs unchanged, output not saved). This gave slope(0) = 0.9668 and slope(0.3) = 0.8604, so the conclusions above do not depend on the difference. The table reports the runs as configured. The f = 0 run at tau = 80 is `t80_f0_long` (16000 walkers, seed 1080), which replaces `t80_f0` (4000 walkers).

## Response to the bias

| tau | mu | R |
|---:|---:|---:|
| 5 | 1.001 | 0.9181 |
| 10 | 0.9926 | 0.8877 |
| 20 | 0.9935 | 0.8898 |
| 40 | 1.005 | 0.9437 |
| 80 | 1.005 | 0.8861 |

The mobility is close to 1 at every tau, between 0.9926 and 1.005, so the drift v = mu f does not depend measurably on the persistence time over the range tau = 5 to 80. This is what the model implies: redrawn directions average to f, so the stationary drift is f for any tau. The enhancement is below 1 at every tau, between 0.8861 (tau = 80) and 0.9437 (tau = 40): at f = 0.3 the bias lowers D rather than raising it. R shows no clear trend with tau and scatters around the value 1 - f^2 = 0.91 given by the theory. No error bars are estimated, so the differences in R between values of tau should not be read as a dependence on tau.
