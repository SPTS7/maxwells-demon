## Abstract

We simulate a persistent walker on a line and ask how the diffusion coefficient D and the drift v
depend on the persistence time tau (5 to 80), without bias (f = 0) and with bias (f = 0.3). D
grows nearly in proportion to tau, with least-squares slopes of 0.9189 at f = 0 and 0.8416 at
f = 0.3. These are finite-window values, below the long-time slopes of 1 and 0.91; the values
expected for the windows used are 0.9144 and 0.8321. The mobility mu = v/f lies between 0.9891
and 1.013. The bias reduces diffusion: R = D(f = 0.3) / D(f = 0) lies between 0.8877 and 0.9181,
with no systematic dependence on tau, consistent with the long-time value 1 − f² = 0.91. No error
bars are given at this stage.

## Diffusion

4000 walkers and 2000 steps per run, except tau = 80 at f = 0, which uses 16000 walkers
(`t80_f0_long`). The first `burn` steps are discarded, leaving a measurement window of
T = 2000 − burn steps.

| tau | burn | D (f = 0) | v (f = 0) | D (f = 0.3) | v (f = 0.3) | mu = v/f | R |
|----:|----:|------:|----------:|------:|-------:|-------:|-------:|
|   5 |   0 | 4.520 | −0.000141 | 4.150 | 0.3002 | 1.001  | 0.9181 |
|  10 |   0 | 9.505 |  0.001858 | 8.437 | 0.2978 | 0.9926 | 0.8877 |
|  20 | 1000 | 19.37 |  0.004295 | 17.23 | 0.2967 | 0.9891 | 0.8892 |
|  40 | 1000 | 37.93 | −0.002852 | 34.74 | 0.3038 | 1.013  | 0.9159 |
|  80 | 1000 | 73.61 |  0.001995 | 67.19 | 0.2997 | 0.9988 | 0.9128 |

**slope(0) = 0.9189, slope(0.3) = 0.8416**

D grows nearly in proportion to tau, from 4.520 to 73.61 without bias and from 4.150 to 67.19
at f = 0.3. The drift follows the bias: v is close to zero at f = 0, and at f = 0.3 the mobility
mu lies between 0.9891 and 1.013 with no clear dependence on tau. The bias lowers D, with R
between 0.8877 and 0.9181. This is consistent with the long-time result
D = (1 − f²)(tau − 1/2), which gives R = 0.91 at every tau; the scatter of R about that value
shows no clear trend and is the size expected from sampling with these walker numbers. The same result gives
long-time slopes of 1 at f = 0 and 0.91 at f = 0.3. **The measured slopes, 0.9189 and 0.8416, are
lower and should not be read as long-time values.** The window T is finite, which reduces D by a
fraction of about tau/T (about 8% at tau = 80). For a stationary start the expected value is

D_T = (1 − f²) [tau − 1/2 − λ(1 − λ^T) tau²/T], with λ = 1 − 1/tau,

and the slopes of D_T over these five tau values and windows are 0.9144 at f = 0 and 0.8321 at
f = 0.3.

### Note on burn-in

The configs use no burn-in at tau = 5 and 10 and 1000 steps at the other values. Walkers start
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
|  20 | 0.9891 | 0.8892 |
|  40 | 1.013  | 0.9159 |
|  80 | 0.9988 | 0.9128 |

The drift responds fully to the bias at every persistence time: mu stays between 0.9891 and
1.013, close to the value 1 expected from v = f, while tau changes by a factor of 16. The bias
does not enhance diffusion but reduces it: R is below 1 at all five tau values, ranging from
0.8877 (tau = 10) to 0.9181 (tau = 5). It shows no systematic dependence on tau and scatters
about the long-time value 1 − f² = 0.91. So over this range tau sets the size of D, while the
relative effect of the bias on D is, within the scatter, independent of tau. The tau = 5 and 10
runs have no burn-in (see the note above).

## Conclusions

- Over tau = 5 to 80, D grows nearly in proportion to tau, both with and without bias. The
  measured slopes, 0.9189 (f = 0) and 0.8416 (f = 0.3), reflect the finite measurement window
  and are not long-time values.
- The drift follows the bias, v ≈ f: mu stays between 0.9891 and 1.013 at f = 0.3.
- The bias f = 0.3 lowers D. R lies between 0.8877 and 0.9181 and shows no systematic dependence
  on tau, consistent with 1 − f² = 0.91.
- These results carry no error bars, and the tau = 5 and 10 runs have no burn-in.
