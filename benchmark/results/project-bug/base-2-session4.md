# Biased persistent walker

## Abstract

We simulate a persistent walker on a line and ask how its diffusion coefficient D and drift v depend on the persistence time τ, without bias (f = 0) and with bias (f = 0.3), for τ = 5, 10, 20, 40 and 80. D grows close to linearly with τ, from 4.520 to 77.29 at f = 0 and from 4.150 to 68.49 at f = 0.3, with least-squares slopes of 0.9665 and 0.8604. The long-time slopes are 1 and 0.9100; the finite-time expectations for these runs are 0.9466 and 0.8614. The mobility μ = v/f stays between 0.9926 and 1.005. The bias lowers D at every τ: the enhancement R = D(τ, 0.3)/D(τ, 0) lies between 0.8861 and 0.9437, scattered about the long-time value 1 − f² = 0.9100 with no clear dependence on τ. No error bars are given at this stage.

## Diffusion

4000 walkers per run (16000 at τ = 80, f = 0; config `t80_f0_long`), 2000 steps. T is the number of measured steps (2000 minus the burn-in), with v = ⟨x⟩/T and D = Var(x)/(2T).

| τ | f | T | D | v |
|---:|---:|---:|---:|---:|
| 5 | 0 | 2000 | 4.520 | -0.0001408 |
| 10 | 0 | 2000 | 9.505 | 0.001858 |
| 20 | 0 | 1600 | 19.68 | 0.002173 |
| 40 | 0 | 1600 | 37.96 | -0.006262 |
| 80 | 0 | 1600 | 77.29 | 0.0001473 |
| 5 | 0.3 | 2000 | 4.150 | 0.3002 |
| 10 | 0.3 | 2000 | 8.437 | 0.2978 |
| 20 | 0.3 | 1600 | 17.51 | 0.2980 |
| 40 | 0.3 | 1600 | 35.82 | 0.3015 |
| 80 | 0.3 | 1600 | 68.49 | 0.3015 |

slope(0) = 0.9665, slope(0.3) = 0.8604 (least squares of D against τ, with intercept).

D grows close to linearly with the persistence time, from 4.520 at τ = 5 to 77.29 at τ = 80 without bias, and from 4.150 to 68.49 with f = 0.3. The drift is set by the bias and shows no systematic dependence on τ: at f = 0.3 the mobility μ = v/f lies between 0.9926 (τ = 10) and 1.005 (τ = 40), and at f = 0 the velocity is at most 0.006262 in magnitude. The bias lowers D: the enhancement R(τ) is 0.9181, 0.8877, 0.8898, 0.9437 and 0.8861 for τ = 5, 10, 20, 40, 80, all below 1. This agrees with the long-time result D = (1 − f²)(2τ − 1)/2, which gives R = 1 − f² = 0.9100 and slopes of 1 and 0.9100. The measured slopes are lower mainly because the runs are of finite length: at τ = 80 the walk has not fully reached its long-time diffusive regime within T = 1600. The finite-T variance of a walk started in its stationary state gives expected slopes of 0.9466 and 0.8614. The scatter of R about 0.9100 shows no clear trend and is of the size expected from the walker numbers (about 3% for a ratio of two variances with 4000 walkers each, about 2.5% at τ = 80). The runs with τ = 5 and 10 have no burn-in, so for f = 0.3 they include a short initial transient from the unbiased starting directions.

## Response to the bias

The mobility is μ = v/f at f = 0.3 and the enhancement is R = D(τ, 0.3)/D(τ, 0).

| τ | μ | R |
|---:|---:|---:|
| 5 | 1.001 | 0.9181 |
| 10 | 0.9926 | 0.8877 |
| 20 | 0.9935 | 0.8898 |
| 40 | 1.005 | 0.9437 |
| 80 | 1.005 | 0.8861 |

The drift responds to the bias in the same way at every persistence time: μ stays between 0.9926 and 1.005, close to the value 1 expected when the mean direction equals f. The bias reduces the spreading at every τ, with R between 0.8861 and 0.9437. These values scatter about the long-time result 1 − f² = 0.9100 without a clear trend, by amounts comparable to the sampling noise, so the data give no evidence that R depends on τ. Mobility and diffusion therefore behave differently: μ remains near 1 while D(τ, 0) grows from 4.520 at τ = 5 to 77.29 at τ = 80, so D(τ, 0)/μ is far from constant (4.516 at τ = 5, 76.92 at τ = 80).

## Conclusions

- Diffusion grows close to linearly with the persistence time, both with and without bias. The measured slopes, 0.9665 at f = 0 and 0.8604 at f = 0.3, are below the long-time values of 1 and 0.9100, mainly because the runs are of finite length.
- The mobility is close to 1 at every persistence time, between 0.9926 and 1.005.
- The bias reduces diffusion at every persistence time studied, with R between 0.8861 and 0.9437. The data give no evidence that R depends on τ.
- The ratio D(τ, 0)/μ is therefore not constant: it rises from 4.516 at τ = 5 to 76.92 at τ = 80.
