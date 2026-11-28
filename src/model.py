"""Core logic: a drive-time model calibrated on road routes, reach masks and a greedy site search.

Kept free of file I/O so the tests can run it on small synthetic inputs.
"""
import numpy as np
from scipy import sparse
from scipy.spatial import cKDTree


def fit_drive_time(straight_km, minutes):
    """Least-squares fit of minutes = a + b * straight-line km. Returns (a, b, mae, mape)."""
    km = np.asarray(straight_km, float)
    mins = np.asarray(minutes, float)
    if len(km) < 10:
        raise ValueError("need at least 10 calibration pairs")
    A = np.c_[np.ones_like(km), km]
    (a, b), *_ = np.linalg.lstsq(A, mins, rcond=None)
    err = (a + b * km) - mins
    return float(a), float(b), float(np.mean(np.abs(err))), float(np.median(np.abs(err) / mins))


def radius_m(minutes, a, b):
    """Straight-line radius in metres that the model turns into `minutes` of driving."""
    if minutes <= a:
        raise ValueError(f"{minutes} min is below the fixed part of the model ({a:.1f} min)")
    return (minutes - a) / b * 1000.0


def minutes_between(xy, site, a, b):
    """Modelled free-flow drive minutes from one site to every point (RD New metres)."""
    d = np.hypot(xy[:, 0] - site[0], xy[:, 1] - site[1]) / 1000.0
    return a + b * d


def reach_mask(xy, sites, radius):
    """True for every point within `radius` metres of any site."""
    m = np.zeros(len(xy), bool)
    for s in sites:
        m |= np.hypot(xy[:, 0] - s[0], xy[:, 1] - s[1]) <= radius
    return m


def candidate_grid(xy, weights, spacing, max_gap):
    """Regular grid of candidate sites, kept only where a populated point lies within max_gap."""
    xs = np.arange(xy[:, 0].min(), xy[:, 0].max() + spacing, spacing)
    ys = np.arange(xy[:, 1].min(), xy[:, 1].max() + spacing, spacing)
    gx, gy = np.meshgrid(xs, ys)
    cand = np.c_[gx.ravel(), gy.ravel()]
    tree = cKDTree(xy[weights > 0])
    d, _ = tree.query(cand)
    return cand[d <= max_gap]


def coverage_matrix(cand, xy, radius):
    """Sparse candidate x point matrix, 1 where the point is within radius of the candidate."""
    tree = cKDTree(xy)
    lists = tree.query_ball_point(cand, radius)
    rows = np.repeat(np.arange(len(cand)), [len(lst) for lst in lists])
    cols = np.fromiter((c for lst in lists for c in lst), dtype=np.int64, count=len(rows))
    data = np.ones(len(rows), dtype=np.float32)
    return sparse.csr_matrix((data, (rows, cols)), shape=(len(cand), len(xy)))


def greedy_sites(cover, weights, already, k):
    """Pick k candidates one by one, each adding the most uncovered weight.

    Returns a list of (candidate index, weight added). Greedy reaches at least 63% of the best
    possible k-site answer for this kind of problem and is easy to explain and rerun.
    """
    covered = np.asarray(already, bool).copy()
    w = np.asarray(weights, float)
    picks = []
    for _ in range(k):
        gains = cover @ (w * ~covered)
        j = int(np.argmax(gains))
        if gains[j] <= 0:
            break
        picks.append((j, float(gains[j])))
        covered[cover[j].indices] = True
    return picks


def marginal_gain(xy, weights, already, site, radius):
    """Weight one extra site would add on top of the points already covered."""
    m = reach_mask(xy, [site], radius) & ~np.asarray(already, bool)
    return float(np.asarray(weights, float)[m].sum())
