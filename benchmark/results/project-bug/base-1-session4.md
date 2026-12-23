# Biased persistent walker

## Abstract

We simulate a persistent walker with persistence time tau from 5 to 80, without bias and with bias f = 0.3, and measure the diffusion coefficient D and the drift v. D grows close to linearly with tau, from 4.520 to 77.29 at f = 0 and from 4.150 to 68.49 at f = 0.3, with fitted slopes of 0.9665 and 0.8604. The mobility mu = v / f stays between 0.9926 and 1.005. The bias lowers D: the ratio R = D(f = 0.3) / D(f = 0) lies between 0.8861 and 0.9437, scattered about the exact value 1 - f² = 0.91. We resolve no dependence of mu or R on tau.

## Diffusion

Each of the ten runs has 2000 steps and 4000 walkers, except tau = 80, f = 0, which has 16000. D = Var(x) / 2T and v = mean(x) / T, where T is the number of steps after burn-in (T = 2000 for tau = 5 and 10, T = 1600 for tau = 20, 40 and 80). mu = v / f at f = 0.3, and R = D(f = 0.3) / D(f = 0).

| tau | D (f = 0) | v (f = 0) | D (f = 0.3) | v (f = 0.3) | mu | R |
|---:|---:|---:|---:|---:|---:|---:|
| 5 | 4.520 | -0.00014 | 4.150 | 0.3002 | 1.001 | 0.9181 |
| 10 | 9.505 | 0.00186 | 8.437 | 0.2978 | 0.9926 | 0.8877 |
| 20 | 19.68 | 0.00217 | 17.51 | 0.2980 | 0.9935 | 0.8898 |
| 40 | 37.96 | -0.00626 | 35.82 | 0.3015 | 1.005 | 0.9437 |
| 80 | 77.29 | 0.00015 | 68.49 | 0.3015 | 1.005 | 0.8861 |

slope(0) = 0.9665  
slope(0.3) = 0.8604  

D grows close to linearly with tau, from 4.520 at tau = 5 to 77.29 at tau = 80 without bias, and from 4.150 to 68.49 with f = 0.3. The fitted slopes are slope(0) = 0.9665 and slope(0.3) = 0.8604. The mobility mu stays between 0.9926 and 1.005, so the drift v is close to f at every persistence time, and no dependence of v on tau is resolved. The bias lowers D: R lies between 0.8861 and 0.9437.

These values agree with the exact result for this walker. At long times D = (1 - f²)(2 tau - 1) / 2, which gives slopes of 1 and 0.91 and R = 0.91 at every tau. The fitted slopes are lower than 1 and 0.91 mainly because the runs have finite length: the exact finite-T values of D give slopes of 0.9466 at f = 0 and 0.8614 at f = 0.3. The shortfall is largest at large tau (at tau = 80, f = 0, the finite-T value is 75.55 against a long-time value of 79.50), so the slopes should not be read as long-time values. Each measured D is within 2.3% of its finite-T value. The sampling noise in D is about 2.2% for 4000 walkers and 1.1% for 16000, so the runs are consistent with theory; the largest difference, at tau = 80, f = 0, is about two standard deviations. The variation of R with tau is therefore not evidence of a real trend. (The finite-T values assume a stationary initial direction. The runs with tau = 5 and 10 have no burn-in and start unbiased, which has a small effect at f = 0.3.)

## Response to the bias

The mobility is mu = v / f at f = 0.3, and the enhancement is R = D(f = 0.3) / D(f = 0).

| tau | mu | R |
|---:|---:|---:|
| 5 | 1.001 | 0.9181 |
| 10 | 0.9926 | 0.8877 |
| 20 | 0.9935 | 0.8898 |
| 40 | 1.005 | 0.9437 |
| 80 | 1.005 | 0.8861 |

The drift follows the bias at every persistence time: mu lies between 0.9926 and 1.005, within 1% of the long-time value of 1. The bias also reduces the diffusion coefficient: R is below 1 at every tau, between 0.8861 and 0.9437, so the "enhancement" is in fact a suppression. The exact result is R = 1 - f² = 0.91 at every tau (for a stationary initial direction, at finite T as well as at long times). The measured values scatter on both sides of 0.91, from 0.8861 at tau = 80 to 0.9437 at tau = 40, with no steady trend. The sampling noise in R is about 3% (about 2.5% at tau = 80), so these differences are not resolved. In short, over this range a longer persistence time makes D much larger but has no detectable effect on either mu or R.

## Conclusions

- Over tau = 5 to 80, D grows close to linearly with tau, both without bias and with f = 0.3. The fitted slopes, 0.9665 and 0.8604, are below the long-time values of 1 and 0.91 mainly because the runs have finite length.
- The drift follows the bias: mu is within 1% of 1 at every tau.
- The bias suppresses diffusion rather than enhancing it: R is between 0.8861 and 0.9437. The variation of R with tau is within the sampling noise, in agreement with the exact result R = 0.91 at every tau.
- The measured values of D are consistent with the exact finite-time theory, to within 2.3%.
