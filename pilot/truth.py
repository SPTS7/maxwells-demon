"""Exact answers, standard library and NumPy only."""
import numpy as np


def drift():
    # Solomon 1975: with rho = (1-p)/p, E ln rho < 0 and E rho > 1 gives speed zero.
    m = 0.65 * 3 / 7 + 0.35 * 7 / 3
    assert m > 1 and 0.65 * np.log(3 / 7) + 0.35 * np.log(7 / 3) < 0
    return 0.0


def passage(n=100):
    # t_k = 1 + rho_k + rho_k t_{k-1}, rho_k independent of t_{k-1}; t_0 = 1.
    m = 0.6 * 3 / 7 + 0.4 * 7 / 3
    t, total = 1.0, 1.0
    for _ in range(1, n):
        t = 1 + m + m * t
        total += t
    return float(np.log10(total))


def survival(t=200_000, c=0.05, lmax=3000):
    total = 0.0
    for L in range(1, lmax + 1):
        k = np.arange(1, L + 1, 2)
        a = np.pi * k / (L + 1)
        overlap = 1 / np.tan(a / 2)  # sum_x sin(a x) for odd k
        s = (2 / (L * (L + 1))) * np.sum(overlap**2 * np.cos(a) ** t)
        total += L * c * c * (1 - c) ** (L - 1) * s
    return float(np.log10(total))


if __name__ == "__main__":
    print(drift(), passage(), survival(), survival(lmax=5000))
