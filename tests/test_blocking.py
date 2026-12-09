"""The `uncertainty` skill's blocking helper: error bars from one autocorrelated series."""
import importlib.util
import json
import subprocess
import sys

import numpy as np
import pytest

from maxwells_demon.resources import data_dir

PATH = data_dir() / "skills" / "uncertainty" / "scripts" / "blocking.py"
_spec = importlib.util.spec_from_file_location("_demon_blocking", PATH)
blocking = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(blocking)


def ar1(phi: float, n: int, seed: int) -> np.ndarray:
    """x_t = phi x_(t-1) + e_t, unit-variance noise, started in equilibrium."""
    rng = np.random.default_rng(seed)
    e = rng.standard_normal(n)
    x = np.empty(n)
    x[0] = e[0] / np.sqrt(1 - phi**2)
    for t in range(1, n):
        x[t] = phi * x[t - 1] + e[t]
    return x


def tau_exact(phi: float) -> float:
    # rho(t) = phi**t, so tau_int = 1/2 + sum_t>=1 phi**t = (1 + phi) / (2 (1 - phi)).
    return (1 + phi) / (2 * (1 - phi))


def err_exact(phi: float, n: int) -> float:
    var = 1 / (1 - phi**2)
    return float(np.sqrt(2 * tau_exact(phi) * var / n))


@pytest.mark.parametrize("phi", [0.5, 0.9])
def test_tau_int_recovers_ar1(phi):
    x = ar1(phi, 2**17, seed=1)
    tau, dtau, window = blocking.tau_int(x)
    assert abs(tau - tau_exact(phi)) < 0.1 * tau_exact(phi)
    assert 0 < dtau < 0.1 * tau and window >= 1


def test_tau_int_white_noise_is_one_half():
    tau, _, _ = blocking.tau_int(np.random.default_rng(2).standard_normal(2**15))
    assert abs(tau - 0.5) < 0.05


@pytest.mark.parametrize("phi", [0.0, 0.9])
def test_blocking_error_matches_theory(phi):
    n = 2**17
    out = blocking.analyse(ar1(phi, n, seed=3))
    assert out["plateau"] is True
    assert abs(out["err"] - err_exact(phi, n)) < 0.15 * err_exact(phi, n)
    assert abs(out["tau_int_blocking"] - tau_exact(phi)) < 0.3 * tau_exact(phi) + 0.1
    # The naive error (correlated samples treated as independent) is too small by sqrt(2 tau).
    assert out["err_naive"] < out["err"] or phi == 0.0


def test_levels_halve_the_series():
    out = blocking.analyse(ar1(0.5, 2**12, seed=4), min_blocks=16)
    sizes = [lv["block_size"] for lv in out["levels"]]
    assert sizes[:3] == [1, 2, 4]
    assert all(lv["n_blocks"] >= 16 for lv in out["levels"])


def test_too_short_series_reports_no_plateau():
    # tau ~ 100 with only 2000 points: the block errors are still rising at the last level.
    out = blocking.analyse(ar1(0.99, 2000, seed=5))
    assert out["plateau"] is False
    assert "warning" in out


@pytest.mark.parametrize("bad", [[1.0] * 3, [1.0, float("nan")] * 100, [[1.0, 2.0]] * 100])
def test_bad_input_rejected(bad):
    with pytest.raises(ValueError):
        blocking.analyse(bad)


def test_constant_series_rejected():
    with pytest.raises(ValueError, match="constant"):
        blocking.analyse([2.0] * 1000)


def test_script_does_not_import_the_package():
    assert "maxwells_demon" not in PATH.read_text(encoding="utf-8")


def _run(payload):
    out = subprocess.run([sys.executable, str(PATH)], input=json.dumps(payload),
                         capture_output=True, text=True)
    return out.returncode, json.loads(out.stdout)


def test_main_reads_json_stdin():
    code, out = _run({"x": ar1(0.5, 4096, seed=6).tolist()})
    assert code == 0
    for key in ("mean", "err", "tau_int", "tau_int_err", "n", "n_eff", "plateau"):
        assert key in out, key


def test_main_error_keeps_json_contract():
    code, out = _run({"x": [1.0, 2.0]})
    assert code == 1 and "error" in out


def test_realistic_length_err_calibrated():
    # n / tau ~ 300, above the plateau threshold: err itself is right, seed by seed and in
    # the median, and the chain is accepted as long enough for most seeds.
    phi, n = 0.9, 2850
    outs = [blocking.analyse(ar1(phi, n, seed=s)) for s in range(10, 50)]
    ratios = np.array([o["err"] / err_exact(phi, n) for o in outs])
    assert np.all((ratios > 0.6) & (ratios < 1.6))
    assert abs(np.median(ratios) - 1) < 0.1
    assert sum(o["plateau"] for o in outs) >= 0.7 * len(outs)
    assert all("lower bound" not in o.get("warning", "") for o in outs if o["plateau"])


def test_realistic_length_median_error_not_low():
    phi, n = 0.9, 2850
    ratios = [blocking.analyse(ar1(phi, n, seed=s))["err"] / err_exact(phi, n)
              for s in range(100, 160)]
    assert np.median(ratios) > 0.9


def test_short_relative_to_tau_is_not_a_plateau():
    # n / tau ~ 50: far below the threshold for every seed.
    for seed in range(20):
        out = blocking.analyse(ar1(0.9, 475, seed=seed), min_blocks=8)
        assert out["plateau"] is False and "lower bound" in out["warning"]


def test_threshold_uses_tau_error():
    # n = 150 tau exactly: tau's own error must push most seeds below the threshold, so the
    # flag is not a coin flip at the boundary.
    n = int(150 * tau_exact(0.9))
    flags = [blocking.analyse(ar1(0.9, n, seed=s))["plateau"] for s in range(40)]
    assert sum(flags) <= 0.2 * len(flags)


def test_err_never_below_tau_formula():
    x = ar1(0.9, 2**14, seed=8)
    out = blocking.analyse(x)
    tau_err = np.sqrt(2 * out["tau_int"] * np.var(x, ddof=1) / x.size)
    assert out["err"] >= tau_err * (1 - 1e-12)


def test_window_not_found_is_flagged():
    tau, _, window, found = blocking.tau_int_full(ar1(0.5, 2000, seed=9), c=1e6)
    assert found is False
    out = blocking.analyse(ar1(0.5, 2000, seed=9), c=1e6)
    assert out["window_found"] is False and out["plateau"] is False


@pytest.mark.parametrize("c", [0.0, -1.0, float("nan")])
def test_c_must_be_positive(c):
    with pytest.raises(ValueError):
        blocking.tau_int(ar1(0.5, 1000, seed=1), c=c)


def test_anticorrelated_chain_reports_tau_below_one_half():
    # phi < 0: tau = (1 + phi) / (2 (1 - phi)) = 1/6 for phi = -0.5; not clamped to 1/2.
    tau, _, _ = blocking.tau_int(ar1(-0.5, 2**16, seed=11))
    assert abs(tau - tau_exact(-0.5)) < 0.05


def test_lower_bound_from_last_level_with_enough_blocks():
    out = blocking.analyse(ar1(0.99, 2000, seed=5))
    last = out["levels"][-1]
    assert last["n_blocks"] >= 32
    assert out["err"] >= last["err"]
