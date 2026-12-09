"""Numerical checks for the standalone helper scripts shipped with the physics skills."""
import importlib.util
import json
import math
import subprocess
import sys

import numpy as np
import pytest

from maxwells_demon.resources import data_dir

SKILLS = data_dir() / "skills"


def _path(skill: str, script: str):
    return SKILLS / skill / "scripts" / f"{script}.py"


def _load(skill: str, script: str):
    spec = importlib.util.spec_from_file_location(f"_demon_{script}", _path(skill, script))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


units = _load("sanity-check", "units")
richardson = _load("convergence", "richardson")
bootstrap = _load("uncertainty", "bootstrap")
powerlaw = _load("fitting", "powerlaw")


def test_dimension_ok():
    assert units.check_dimension("m*a", {"m": "kg", "a": "m/s**2"}, "N") is True


def test_dimension_wrong_expected_is_false():
    assert units.check_dimension("m*a", {"m": "kg", "a": "m/s**2"}, "J") is False


def test_dimension_mismatch_raises():
    with pytest.raises(ValueError) as e:
        units.check_dimension("m*a + v", {"m": "kg", "a": "m/s**2", "v": "m/s"}, "N")
    msg = str(e.value)
    assert "[mass]" in msg and "[length] / [time]" in msg


def test_expression_with_call_rejected():
    with pytest.raises(ValueError):
        units.check_dimension("__import__('os').system('x')", {}, "N")


@pytest.mark.parametrize(
    "expr", ["m.__class__", "m[0]", "lambda: 1", "m if m else m", "'s'", "m == m", "(m, m)"]
)
def test_expression_other_nodes_rejected(expr):
    with pytest.raises(ValueError):
        units.check_dimension(expr, {"m": "kg"}, "kg")


def test_unknown_name_rejected():
    with pytest.raises(ValueError, match="q"):
        units.check_dimension("m*q", {"m": "kg"}, "kg")


def test_dimension_power_and_unary_minus():
    assert units.check_dimension("-(m*v**2)/2", {"m": "kg", "v": "m/s"}, "J") is True


def test_limit():
    assert units.check_limit("sin(x)/x", "x", "0", "1") is True
    assert units.check_limit("sin(x)/x", "x", "0", "2") is False


def test_limit_at_infinity():
    assert units.check_limit("(1 + 1/x)**x", "x", "oo", "E") is True


def test_observed_order_exact():
    # f(h) = 1 + 0.5 h^2 at h = 4, 2, 1
    assert abs(richardson.observed_order(9.0, 3.0, 1.5, 2) - 2.0) < 1e-12
    assert abs(richardson.extrapolate(3.0, 1.5, 2, 2) - 1.0) < 1e-12


def test_gci():
    # safety * |ff - fm| / (|ff| * (r^p - 1)) = 1.25 * 1.5 / (1.5 * 3)
    assert abs(richardson.gci(3.0, 1.5, 2, 2) - 1.25 / 3) < 1e-12


def test_oscillating_sequence_raises():
    with pytest.raises(ValueError, match="not in the asymptotic range"):
        richardson.observed_order(1.0, 2.0, 1.5, 2)


def test_flat_fine_pair_raises():
    with pytest.raises(ValueError, match="not in the asymptotic range"):
        richardson.observed_order(1.0, 2.0, 2.0, 2)


def test_bootstrap_matches_normal_theory():
    rng = np.random.default_rng(1)
    values = rng.standard_normal(400)
    est, lo, hi = bootstrap.bootstrap_ci(values, np.arange(400), seed=1)
    assert lo < est < hi
    half = (hi - lo) / 2
    assert abs(half - 1.96 / 20) < 0.25 * 1.96 / 20


def test_bootstrap_respects_units():
    rng = np.random.default_rng(3)
    values = np.repeat(rng.standard_normal(40), 10)
    by_unit = np.repeat(np.arange(40), 10)
    _, lo_u, hi_u = bootstrap.bootstrap_ci(values, by_unit, seed=0)
    _, lo_i, hi_i = bootstrap.bootstrap_ci(values, np.arange(400), seed=0)
    ratio = (hi_u - lo_u) / (hi_i - lo_i)
    assert 2.5 <= ratio <= 4  # sqrt(10) ~ 3.16


def test_bootstrap_deterministic_for_seed():
    rng = np.random.default_rng(4)
    values = rng.standard_normal(50)
    u = np.arange(50)
    assert bootstrap.bootstrap_ci(values, u, seed=7) == bootstrap.bootstrap_ci(values, u, seed=7)


def test_bootstrap_one_unit_raises():
    with pytest.raises(ValueError):
        bootstrap.bootstrap_ci([1.0, 2.0, 3.0], ["a", "a", "a"])


def _pareto(n, alpha, xmin, seed):
    rng = np.random.default_rng(seed)
    return xmin * (1 - rng.random(n)) ** (-1 / (alpha - 1))


def test_fit_alpha_recovers_exponent():
    x = _pareto(5000, 2.5, 1.0, 2)
    alpha, sigma = powerlaw.fit_alpha(x, 1.0)
    assert abs(alpha - 2.5) < 0.1
    assert abs(sigma - (alpha - 1) / math.sqrt(5000)) < 1e-12


def test_fit_alpha_ignores_values_below_xmin():
    tail = _pareto(2000, 2.5, 1.0, 5)
    assert powerlaw.fit_alpha(np.concatenate([tail, [0.1, 0.5]]), 1.0) == powerlaw.fit_alpha(tail, 1.0)


def test_gof_accepts_power_law_rejects_exponential():
    # Under the null p is uniform on [0, 1], so any given sample has a 10% chance of
    # p < 0.1. The sample seed (2) and the simulation seed (0) are fixed so the test is
    # deterministic; for this pair p = 0.295.
    x = _pareto(5000, 2.5, 1.0, 2)
    assert powerlaw.gof_pvalue(x, 1.0, n_sim=200, seed=0) > 0.1
    y = 1.0 + np.random.default_rng(6).exponential(1.0, 5000)
    assert powerlaw.gof_pvalue(y, 1.0, n_sim=200, seed=0) < 0.05


def test_compare_exponential_favours_power_law():
    x = _pareto(5000, 2.5, 1.0, 2)
    r, p = powerlaw.compare_exponential(x, 1.0)
    assert r > 0 and p < 0.05


def test_compare_exponential_favours_exponential_on_exponential_data():
    y = 1.0 + np.random.default_rng(6).exponential(1.0, 5000)
    r, p = powerlaw.compare_exponential(y, 1.0)
    assert r < 0 and p < 0.05


@pytest.mark.parametrize(
    "skill, script, payload, key",
    [
        ("sanity-check", "units",
         {"check": "dimension", "expr": "m*a", "units": {"m": "kg", "a": "m/s**2"}, "expected": "N"},
         "ok"),
        ("convergence", "richardson", {"f": [9.0, 3.0, 1.5], "r": 2}, "order"),
        ("uncertainty", "bootstrap", {"values": [1, 2, 3, 4], "units": [0, 1, 2, 3]}, "estimate"),
        ("fitting", "powerlaw", {"x": [1.0, 1.5, 2.0, 4.0, 9.0], "xmin": 1.0, "n_sim": 10}, "alpha"),
    ],
)
def test_main_reads_json_stdin(skill, script, payload, key):
    out = subprocess.run(
        [sys.executable, str(_path(skill, script))],
        input=json.dumps(payload), capture_output=True, text=True, check=True,
    )
    assert key in json.loads(out.stdout)


@pytest.mark.parametrize("bad", ["__import__('os').system('x')", "open('f')", "x.__class__", "(lambda: 1)()"])
def test_limit_rejects_unsafe_text(bad):
    with pytest.raises(ValueError):
        units.check_limit(bad, "x", "0", "1")
