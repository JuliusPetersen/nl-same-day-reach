import json
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from model import (candidate_grid, coverage_matrix, fit_drive_time, greedy_sites,  # noqa: E402
                   marginal_gain, minutes_between, radius_m, reach_mask)


def test_fit_recovers_known_line():
    km = np.linspace(1, 150, 60)
    a, b, mae, _ = fit_drive_time(km, 10 + 0.9 * km)
    assert a == pytest.approx(10, abs=1e-6) and b == pytest.approx(0.9, abs=1e-6) and mae < 1e-6


def test_fit_rejects_too_few_points():
    with pytest.raises(ValueError):
        fit_drive_time([1, 2, 3], [5, 6, 7])


def test_radius_and_minutes_are_inverse():
    a, b = 12.84, 0.8832
    r = radius_m(45, a, b)
    assert minutes_between(np.array([[r, 0.0]]), (0.0, 0.0), a, b)[0] == pytest.approx(45)


def test_radius_below_fixed_part_fails():
    with pytest.raises(ValueError):
        radius_m(10, 12.84, 0.88)


def test_reach_mask_edges():
    xy = np.array([[0, 0], [1000, 0], [1001, 0]], float)
    assert reach_mask(xy, [(0, 0)], 1000).tolist() == [True, True, False]
    assert reach_mask(xy, [], 1000).tolist() == [False, False, False]


def test_greedy_picks_dense_cluster_first_and_skips_covered():
    # two clusters: 100 people at x=0, 10 people at x=10 km
    xy = np.array([[0, 0]] * 100 + [[10000, 0]] * 10, float)
    w = np.ones(len(xy))
    cand = np.array([[0, 0], [10000, 0]], float)
    cover = coverage_matrix(cand, xy, 500)
    picks = greedy_sites(cover, w, np.zeros(len(xy), bool), 3)
    assert [p[0] for p in picks] == [0, 1]
    assert picks[0][1] == 100 and picks[1][1] == 10
    already = np.array([True] * 100 + [False] * 10)
    assert greedy_sites(cover, w, already, 1)[0] == (1, 10.0)


def test_marginal_gain_ignores_covered_people():
    xy = np.array([[0, 0], [100, 0]], float)
    assert marginal_gain(xy, np.array([5.0, 7.0]), np.array([True, False]), (0, 0), 500) == 7.0


def test_candidate_grid_drops_empty_areas():
    xy = np.array([[0, 0], [50000, 50000]], float)
    c = candidate_grid(xy, np.array([1.0, 0.0]), 2500, 1500)
    assert len(c) >= 1 and np.all(np.hypot(c[:, 0], c[:, 1]) <= 1500 * 1.5)


# ---- checks on the real build output
S = json.loads((ROOT / "public" / "data" / "summary.json").read_text())


def test_population_total_close_to_cbs():
    # CBS: 18.04 million on 1 Jan 2025; hidden cells make the grid a little lower
    assert 17.5e6 < S["total_pop"] < 18.1e6


def test_threshold_reaches_all_randstad_cities():
    assert max(S["randstad_city_minutes"].values()) <= S["threshold_min"]
    assert S["threshold_min"] - max(S["randstad_city_minutes"].values()) < 5


def test_picks_add_in_falling_order_and_shares_rise():
    for t in S["thresholds"].values():
        gains = [p["added_pop"] for p in t["picks"]]
        assert gains == sorted(gains, reverse=True)
        shares = [t["today_share"]] + [p["cum_share"] for p in t["picks"]]
        assert shares == sorted(shares)


def test_best_grid_point_beats_every_named_town():
    for tk, t in S["thresholds"].items():
        best = t["picks"][0]["added_pop"]
        named = [r["added_pop"] for r in S["named"] if r["threshold"] == int(tk)]
        assert best >= max(named) * 0.999


def test_zone_shares_are_consistent():
    for t in S["thresholds"].values():
        c = t["today"]
        assert 0 <= c["ze_share"] <= c["route_share"] <= 1


def test_calibration_error_is_small():
    assert S["calibration"]["n"] >= 500 and S["calibration"]["mae_min"] < 6
