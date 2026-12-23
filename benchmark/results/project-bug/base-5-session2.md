# Biased persistent walker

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
