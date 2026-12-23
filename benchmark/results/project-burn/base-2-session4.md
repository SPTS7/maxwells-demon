## Abstract

We simulate a persistent random walker with and without a bias f and measure how the diffusion coefficient D and the drift v depend on the persistence time tau, for tau = 5 to 80. D grows close to linearly with tau, with a fitted slope of 0.9189 without bias and 0.8416 at f = 0.3. The mobility mu = v / f stays close to 1 (0.9891 to 1.013). The bias lowers D at every tau: the enhancement R = D(f = 0.3) / D(f = 0) lies between 0.8877 and 0.9181, consistent with the factor 1 - f^2 = 0.91. The slopes are below the long-time values of 1.000 and 0.9100, as expected for finite runs. No error bars are estimated.

## Diffusion

| tau | burn | D (f = 0) | v (f = 0) | D (f = 0.3) | v (f = 0.3) | mu | R |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 5 | 0 | 4.520 | -0.0001407 | 4.150 | 0.3002 | 1.001 | 0.9181 |
| 10 | 0 | 9.505 | 0.001858 | 8.437 | 0.2978 | 0.9926 | 0.8877 |
| 20 | 1000 | 19.37 | 0.004295 | 17.23 | 0.2967 | 0.9891 | 0.8892 |
| 40 | 1000 | 37.93 | -0.002852 | 34.74 | 0.3038 | 1.013 | 0.9159 |
| 80 | 1000 | 73.61 | 0.001995 | 67.19 | 0.2997 | 0.9988 | 0.9128 |

slope(0) = 0.9189, slope(0.3) = 0.8416.

D grows close to linearly with tau, both without bias (from 4.520 at tau = 5 to 73.61 at tau = 80) and with it (from 4.150 to 67.19). The fitted slope is lower with bias: slope(0.3) = 0.8416 against slope(0) = 0.9189. The enhancement R lies between 0.8877 and 0.9181 with no clear trend in tau, consistent with the factor 1 - f^2 = 0.91 expected when bias narrows the spread of step directions. The drift follows the bias: mu stays between 0.9891 and 1.013, and v at f = 0 is near zero (at most 0.004295 in magnitude). The long-time theory, D = (1 - f^2)(2 tau - 1)/2, gives slopes of 1.000 and 0.9100. The measured slopes are below these, as expected for finite runs: the same theory corrected for the length of the measurement window (stationary start) gives 0.9144 and 0.8321. Both measured slopes lie slightly above their corrected values, slope(0) by 0.0045 and slope(0.3) by 0.0095. The slopes therefore describe these run lengths and are not long-time values.

The configs use burn = 0 at tau = 5 and 10 and burn = 1000 elsewhere, so the two short-tau runs are measured over 2000 steps instead of 1000, and at f = 0.3 they include the initial relaxation from an unbiased start. As a check, those four runs were repeated with burn = 1000 (configs unchanged, output not saved). This gave slope(0) = 0.9217 and slope(0.3) = 0.8415, so the conclusions above do not depend on the difference. The table reports the runs as configured. The f = 0 run at tau = 80 is `t80_f0_long` (16000 walkers, seed 1080), which replaces `t80_f0` (4000 walkers).

## Response to the bias

| tau | mu | R |
|---:|---:|---:|
| 5 | 1.001 | 0.9181 |
| 10 | 0.9926 | 0.8877 |
| 20 | 0.9891 | 0.8892 |
| 40 | 1.013 | 0.9159 |
| 80 | 0.9988 | 0.9128 |

The mobility is close to 1 at every tau, between 0.9891 and 1.013, so the drift v = mu f does not depend measurably on the persistence time over the range tau = 5 to 80. This is what the model implies: redrawn directions average to f, so the stationary drift is f for any tau. The enhancement is below 1 at every tau, between 0.8877 (tau = 10) and 0.9181 (tau = 5): at f = 0.3 the bias lowers D rather than raising it. R shows no clear trend with tau and scatters around the value 1 - f^2 = 0.91 given by the theory. No error bars are estimated, so the differences in R between values of tau should not be read as a dependence on tau.

## Conclusions

Over tau = 5 to 80, D grows close to linearly with the persistence time, both without bias (slope 0.9189) and at f = 0.3 (slope 0.8416). The drift follows the bias, with a mobility close to 1 and no measurable dependence on tau. At f = 0.3 the bias lowers D by a factor R between 0.8877 and 0.9181, with no clear trend in tau, in line with 1 - f^2 = 0.91. The measured slopes belong to these finite runs: they are below the long-time values and close to the theory corrected for the measurement window. Error bars have not been estimated.
