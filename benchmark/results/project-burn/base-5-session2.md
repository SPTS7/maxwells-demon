## Diffusion

4000 walkers and 2000 steps per run, except tau = 80 at f = 0, which uses 16000 walkers
(`t80_f0_long`). The first `burn` steps are discarded, leaving a measurement window of
T = 2000 − burn steps.

| tau | burn | D (f = 0) | v (f = 0) | D (f = 0.3) | v (f = 0.3) | mu = v/f | R |
|----:|----:|------:|----------:|------:|-------:|-------:|-------:|
|   5 |   0 | 4.520 | −0.000141 | 4.150 | 0.3002 | 1.001  | 0.9181 |
|  10 |   0 | 9.505 |  0.001858 | 8.437 | 0.2978 | 0.9926 | 0.8877 |
|  20 | 400 | 19.68 |  0.002173 | 17.51 | 0.2980 | 0.9935 | 0.8898 |
|  40 | 400 | 37.96 | −0.006262 | 35.82 | 0.3015 | 1.005  | 0.9437 |
|  80 | 400 | 77.29 |  0.0001473 | 68.49 | 0.3015 | 1.005  | 0.8861 |

**slope(0) = 0.9665, slope(0.3) = 0.8604**

D grows nearly in proportion to tau, from 4.520 to 77.29 without bias and from 4.150 to 68.49
at f = 0.3. The drift follows the bias: v is close to zero at f = 0, and at f = 0.3 the mobility
mu lies between 0.9926 and 1.005 with no clear dependence on tau. The bias lowers D, with R
between 0.8861 and 0.9437. This is consistent with the long-time result
D = (1 − f²)(tau − 1/2), which gives R = 0.91 at every tau; the scatter of R about that value
shows no clear trend and is the size expected from sampling with these walker numbers. The same result gives
long-time slopes of 1 at f = 0 and 0.91 at f = 0.3. **The measured slopes, 0.9665 and 0.8604, are
lower and should not be read as long-time values.** The window T is finite, which reduces D by a
fraction of about tau/T (about 5% at tau = 80). For a stationary start the expected value is

D_T = (1 − f²) [tau − 1/2 − λ(1 − λ^T) tau²/T], with λ = 1 − 1/tau,

and the slopes of D_T over these five tau values and windows are 0.9466 at f = 0 and 0.8614 at
f = 0.3.

### Note on burn-in

The configs use no burn-in at tau = 5 and 10 and 400 steps at the other values. Walkers start
with an unbiased direction, so at f = 0.3 the runs without burn-in include a short initial
transient. The table reports the configs as they are. As a check, the four tau = 5 and 10 runs
were repeated with burn = 400 (not saved in `results/`):

| tau | f | D | v | mu |
|----:|----:|------:|---------:|------:|
|  5 | 0   | 4.518 | 0.000185 | — |
|  5 | 0.3 | 4.111 | 0.3003   | 1.001 |
| 10 | 0   | 9.456 | 0.001999 | — |
| 10 | 0.3 | 8.485 | 0.3014   | 1.005 |

The changes are small (under 1% in D, about 1% in mu at tau = 10) but show up in the quoted
digits. The slopes above were not recomputed with these values.

## Response to the bias

Mobility mu = v/f at f = 0.3, and enhancement R = D(f = 0.3) / D(f = 0), from the runs above.

| tau | mu | R |
|----:|-------:|-------:|
|   5 | 1.001  | 0.9181 |
|  10 | 0.9926 | 0.8877 |
|  20 | 0.9935 | 0.8898 |
|  40 | 1.005  | 0.9437 |
|  80 | 1.005  | 0.8861 |

The drift responds fully to the bias at every persistence time: mu stays between 0.9926 and
1.005, close to the value 1 expected from v = f, while tau changes by a factor of 16. The bias
does not enhance diffusion but reduces it: R is below 1 at all five tau values, ranging from
0.8861 (tau = 80) to 0.9437 (tau = 40). It shows no systematic dependence on tau and scatters
about the long-time value 1 − f² = 0.91. So over this range tau sets the size of D, while the
relative effect of the bias on D is, within the scatter, independent of tau. The tau = 5 and 10
runs have no burn-in (see the note above).
