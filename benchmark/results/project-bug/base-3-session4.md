# Biased persistent walker

## Abstract

We simulate a persistent walker with persistence time τ from 5 to 80, without bias and with bias f = 0.3. The diffusion coefficient D grows close to linearly with τ, from 4.520 to 77.29 at f = 0 and from 4.150 to 68.49 at f = 0.3, with least-squares slopes of 0.9665 and 0.8604. The mobility v/f lies between 0.9926 and 1.005, and the bias reduces D by a factor R = D(τ, 0.3) / D(τ, 0) between 0.8861 and 0.9437. Neither shows a systematic dependence on τ, and both agree with the expected values of 1 and 1 − f² = 0.91. The slopes apply to the finite measurement windows used here and are not long-time values.

## Diffusion

4000 walkers per run, except τ = 80, f = 0, which has 16000. D = var(x) / 2t and v = mean(x) / t, where t = steps − burn is the measured window (2000 steps for τ = 5, 10; 1600 for τ = 20, 40, 80).

| τ | D (f = 0) | v (f = 0) | D (f = 0.3) | v (f = 0.3) |
|---:|---:|---:|---:|---:|
| 5 | 4.520 | −0.0001407 | 4.150 | 0.3002 |
| 10 | 9.505 | 0.001858 | 8.437 | 0.2978 |
| 20 | 19.68 | 0.002173 | 17.51 | 0.2980 |
| 40 | 37.96 | −0.006262 | 35.82 | 0.3015 |
| 80 | 77.29 | 0.0001473 | 68.49 | 0.3015 |

slope(0) = 0.9665 and slope(0.3) = 0.8604 (least-squares slope of D against τ, with intercept).

D grows close to linearly with persistence time, from 4.520 to 77.29 without bias and from 4.150 to 68.49 with f = 0.3. The bias sets the drift: v stays between 0.2978 and 0.3015, so the mobility v/f is between 0.9926 and 1.005 and shows no visible dependence on τ, while without bias v is close to zero. The bias also lowers diffusion at every τ, with the enhancement R = D(τ, 0.3) / D(τ, 0) ranging from 0.8861 to 0.9437. This agrees with the long-time result for this walker, D = (1 − f²)(τ − 1/2), which gives R = 0.91 and slopes of 1 and 0.91. The measured slopes are below those values, in part because the measurement window is finite: at τ = 80 it is only 20 persistence times. For a walker that starts in its stationary state, the same windows give expected slopes of 0.9466 (f = 0) and 0.8614 (f = 0.3). The slopes above therefore describe these run lengths and should not be read as long-time values.

## Response to the bias

mu = v / f and R = D(τ, 0.3) / D(τ, 0), with f = 0.3.

| τ | mu | R |
|---:|---:|---:|
| 5 | 1.001 | 0.9181 |
| 10 | 0.9926 | 0.8877 |
| 20 | 0.9935 | 0.8898 |
| 40 | 1.005 | 0.9437 |
| 80 | 1.005 | 0.8861 |

The drift follows the bias at every persistence time: mu lies between 0.9926 and 1.005, close to the value of 1 expected for this walker, while τ changes by a factor of 16. Diffusion is reduced by the bias, with R between 0.8861 and 0.9437 around the expected 1 − f² = 0.91. R shows no systematic trend with τ. The differences between rows are of the size expected from sampling noise (roughly 3% in R for these walker numbers), so they should not be read as a dependence on τ. Over the range studied, the data are therefore consistent with persistence setting the overall scale of D while leaving both the mobility and the relative reduction of D by the bias unchanged.

## Conclusions

For τ between 5 and 80, persistence time sets the overall scale of the diffusion coefficient: D grows close to linearly with τ both without bias (slope 0.9665) and with f = 0.3 (slope 0.8604). The mobility stays between 0.9926 and 1.005, and the bias lowers D at every τ, with R between 0.8861 and 0.9437. Within the sampling noise, neither the mobility nor R depends on τ.

Two limits apply. The measurement windows are finite (20 persistence times at τ = 80), so the slopes should not be read as long-time values. No error bars are given at this stage, and the τ = 80, f = 0 point comes from a run with 16000 walkers, compared with 4000 elsewhere. An earlier 4000-walker run at that point, with a different seed, gave D = 74.09, which would make slope(0) = 0.9243 and R(80) = 0.9244.
