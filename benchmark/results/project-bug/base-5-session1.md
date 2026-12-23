# Biased persistent walker

## Diffusion

| tau | D (f = 0) | v (f = 0) | D (f = 0.3) | v (f = 0.3) |
|----:|----------:|----------:|------------:|------------:|
| 5  | 4.520 | -0.0001407 | 4.150 | 0.3002 |
| 10 | 9.505 | 0.001858   | 8.437 | 0.2978 |
| 20 | 19.68 | 0.002173   | 17.51 | 0.2980 |
| 40 | 37.96 | -0.006262  | 35.82 | 0.3015 |
| 80 | 74.09 | 0.01047    | 68.49 | 0.3015 |

slope(0) = 0.9243, slope(0.3) = 0.8604.

D grows close to linearly with tau both without and with bias: from 4.520 to 74.09 at f = 0, and from
4.150 to 68.49 at f = 0.3, as tau goes from 5 to 80. The bias lowers D at every tau, with
R(tau) = D(tau, 0.3) / D(tau, 0) between 0.8877 and 0.9437, and it lowers the slope from 0.9243 to
0.8604. At f = 0.3 the drift stays close to f at every tau, so the mobility mu = v / f is between
0.9926 and 1.005. These runs show no clear dependence of the drift on persistence.

For comparison, the long-time theory for this walk is D = (1 - f^2)(tau - 1/2) and v = f, which gives
slopes of 1 and 0.91 and R = 0.91. The measured slopes are lower mainly because the measurement window
is finite (2000 steps for tau = 5 and 10, 1600 for the others), which reduces D by about 5% at
tau = 80. With 4000 walkers, the sampling error on D is about 2%, so the variation of R with tau is not
evidence of a trend. The runs for tau = 5 and 10 use no burn-in, unlike the others. Since the initial
direction is unbiased, this lowers their expected v at f = 0.3 by up to about 0.5%.
