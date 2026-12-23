# Biased persistent walker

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
