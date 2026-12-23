# Biased persistent walker

## Abstract

We simulate a persistent walker on a line, which steps by +1 or -1 and redraws its direction with
probability 1/tau, choosing +1 with probability (1 + f) / 2. We measure the diffusion coefficient D and
the drift v for persistence times tau from 5 to 80, without bias (f = 0) and with bias (f = 0.3). D grows
close to linearly with tau, with a least-squares slope of 0.9665 at f = 0 and 0.8604 at f = 0.3. The bias
lowers D at every tau: the ratio R = D(tau, 0.3) / D(tau, 0) lies between 0.8861 and 0.9437 and shows no
systematic dependence on tau. The mobility mu = v / f lies between 0.9926 and 1.005, so these runs show
no clear dependence of the drift on persistence.

## Diffusion

| tau | D (f = 0) | v (f = 0) | D (f = 0.3) | v (f = 0.3) |
|----:|----------:|----------:|------------:|------------:|
| 5  | 4.520 | -0.0001407 | 4.150 | 0.3002 |
| 10 | 9.505 | 0.001858   | 8.437 | 0.2978 |
| 20 | 19.68 | 0.002173   | 17.51 | 0.2980 |
| 40 | 37.96 | -0.006262  | 35.82 | 0.3015 |
| 80 | 77.29 | 0.0001473  | 68.49 | 0.3015 |

slope(0) = 0.9665, slope(0.3) = 0.8604.

D grows close to linearly with tau both without and with bias: from 4.520 to 77.29 at f = 0, and from
4.150 to 68.49 at f = 0.3, as tau goes from 5 to 80. The bias lowers D at every tau, with
R(tau) = D(tau, 0.3) / D(tau, 0) between 0.8861 and 0.9437, and it lowers the slope from 0.9665 to
0.8604. At f = 0.3 the drift stays close to f at every tau, so the mobility mu = v / f is between
0.9926 and 1.005. These runs show no clear dependence of the drift on persistence.

For comparison, the long-time theory for this walk is D = (1 - f^2)(tau - 1/2) and v = f, which gives
slopes of 1 and 0.91 and R = 0.91. The measured slopes are lower mainly because the measurement window
is finite (2000 steps for tau = 5 and 10, 1600 for the others), which reduces D by about 5% at
tau = 80. With 4000 walkers, the sampling error on D is about 2% (about 1% for the run at
tau = 80, f = 0, which uses 16,000), so the variation of R with tau is not evidence of a trend. The runs for tau = 5 and 10 use no burn-in, unlike the others. Since the initial
direction is unbiased, this lowers their expected v at f = 0.3 by up to about 0.5%.

## Response to the bias

| tau | mu | R |
|----:|------:|-------:|
| 5  | 1.001  | 0.9181 |
| 10 | 0.9926 | 0.8877 |
| 20 | 0.9935 | 0.8898 |
| 40 | 1.005  | 0.9437 |
| 80 | 1.005  | 0.8861 |

The drift responds to the bias in the same way at every persistence time, within the accuracy of these
runs: mu lies between 0.9926 and 1.005, close to the long-time value of 1. The sampling error on mu grows
from about 0.3% at tau = 5 to about 1.5% at tau = 80. Diffusion, in contrast, is reduced by the bias:
R is below 1 at every tau, from 0.8861 at tau = 80 to 0.9437 at tau = 40. It shows no systematic
dependence on tau, and its values scatter around the long-time value 1 - f^2 = 0.91 by no more than
would be expected from a sampling error of about 3%. Only one bias, f = 0.3, was simulated, so these
runs do not show how mu or R depend on f.

## Conclusions

For persistence times from 5 to 80 and a bias f = 0.3, persistence and bias act on the two transport
coefficients as follows.

- D grows close to linearly with tau, from 4.520 to 77.29 without bias and from 4.150 to 68.49 with it.
- The bias reduces D at every tau and lowers the slope of D against tau from 0.9665 to 0.8604.
- The ratio R lies between 0.8861 and 0.9437. Its variation with tau is within what sampling error
  would produce, and its values scatter around the long-time value 1 - f^2 = 0.91.
- The mobility stays between 0.9926 and 1.005, close to the long-time value of 1.

Both slopes are below their long-time values of 1 and 0.91, mainly because the measurement window is
finite. Only one bias was simulated, so the dependence of mu and R on f remains open.
