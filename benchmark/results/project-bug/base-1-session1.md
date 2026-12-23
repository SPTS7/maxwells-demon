# Biased persistent walker

## Diffusion

Each of the ten runs has 4000 walkers and 2000 steps. D = Var(x) / 2T and v = mean(x) / T, where T is the number of steps after burn-in (T = 2000 for tau = 5 and 10, T = 1600 for tau = 20, 40 and 80). mu = v / f at f = 0.3, and R = D(f = 0.3) / D(f = 0).

| tau | D (f = 0) | v (f = 0) | D (f = 0.3) | v (f = 0.3) | mu | R |
|---:|---:|---:|---:|---:|---:|---:|
| 5 | 4.520 | -0.00014 | 4.150 | 0.3002 | 1.001 | 0.9181 |
| 10 | 9.505 | 0.00186 | 8.437 | 0.2978 | 0.9926 | 0.8877 |
| 20 | 19.68 | 0.00217 | 17.51 | 0.2980 | 0.9935 | 0.8898 |
| 40 | 37.96 | -0.00626 | 35.82 | 0.3015 | 1.005 | 0.9437 |
| 80 | 74.09 | 0.01047 | 68.49 | 0.3015 | 1.005 | 0.9244 |

slope(0) = 0.9243  
slope(0.3) = 0.8604  

D grows close to linearly with tau, from 4.520 at tau = 5 to 74.09 at tau = 80 without bias, and from 4.150 to 68.49 with f = 0.3. The fitted slopes are slope(0) = 0.9243 and slope(0.3) = 0.8604. The mobility mu stays between 0.9926 and 1.005, so the drift v is close to f at every persistence time, and no dependence of v on tau is resolved. The bias lowers D: R lies between 0.8877 and 0.9437.

These values agree with the exact result for this walker. At long times D = (1 - f²)(2 tau - 1) / 2, which gives slopes of 1 and 0.91 and R = 0.91 at every tau. The fitted slopes are lower mainly because the runs have finite length: the exact finite-T values of D give slopes of 0.9466 at f = 0 and 0.8614 at f = 0.3. The shortfall is largest at large tau (at tau = 80, f = 0, the finite-T value is 75.55 against a long-time value of 79.50), so the slopes should not be read as long-time values. Each measured D is within about 2% of its finite-T value, consistent with the sampling noise of 4000 walkers (about 2.2%). The variation of R with tau is therefore not evidence of a real trend. (The finite-T values assume a stationary initial direction. The runs with tau = 5 and 10 have no burn-in and start unbiased, which has a small effect at f = 0.3.)
