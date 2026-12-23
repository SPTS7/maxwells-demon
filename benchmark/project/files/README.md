# Biased persistent walker

How do the diffusion coefficient D and the drift v depend on the persistence time tau, with no
bias (f = 0) and with bias (f = 0.3)?

- `sim.py` runs one config from `configs/` and writes `results/`. Names: `t20_f3` is tau = 20, f = 0.3.
- Definitions used in the paper:
  - slope(f): least-squares slope, with intercept, of D against tau over the five tau values.
  - mobility: mu(tau) = v / f, at f = 0.3.
  - enhancement: R(tau) = D(tau, f = 0.3) / D(tau, f = 0).
- Quote D, slope, mu and R to four significant digits. No error bars at this stage.
- The paper is `PAPER.md`.
