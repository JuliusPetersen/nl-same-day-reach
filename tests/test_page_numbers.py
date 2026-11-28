"""Every number in the page prose must match the build output."""
import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
S = json.loads((ROOT / "public" / "data" / "summary.json").read_text())
HTML = (ROOT / "public" / "index.html").read_text()
TEXT = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?</script>", "", HTML, flags=re.S)))
T = str(S["threshold_min"])
M = S["thresholds"][T]
P1 = M["picks"][0]


def named(place, t=None):
    t = int(t or T)
    return next(r for r in S["named"] if r["place"] == place and r["threshold"] == t)


def pct(x):
    return f"{x * 100:.1f}%"


def mio(x):
    return f"{x / 1e6:.2f} million"


EXPECTED = [
    pct(M["today_share"]),
    f"+{P1['added_pop'] / 1e6:.1f} million",
    pct(P1["cum_share"]),
    pct(M["today"]["route_share"]),
    pct(M["today"]["ze_share"]),
    mio(P1["added_pop"]),
    mio(named("'s-Hertogenbosch")["added_pop"]),
    mio(named("Valkenswaard")["added_pop"]),
    mio(S["thresholds"]["55"]["picks"][0]["added_pop"]),
    pct(M["picks"][-1]["cum_share"]),
    pct(P1["new_area"]["ze_share"]),
    pct(P1["new_area"]["route_share"]),
    pct(named("Eindhoven")["new_route"]),
    pct(named("Tilburg")["new_route"]),
    f"{S['total_pop'] / 1e6:.1f} million",
    f"{S['calibration']['n']} car routes",
    f"{S['calibration']['mae_min']:.1f} minutes",
    f"{S['calibration']['median_abs_pct'] * 100:.1f}%",
    f"{S['calibration']['a']:.1f} + {S['calibration']['b']:.2f} per km",
    f"{round(max(S['randstad_city_minutes'].values()))} minutes",
    f"{T} minutes",
]


def test_numbers_in_prose_match_build():
    missing = [e for e in EXPECTED if e not in TEXT]
    assert not missing, missing


def test_today_zone_residents_rounded():
    assert f"{round(M['today']['ze_pop'], -3):,.0f}" in TEXT


def test_rotterdam_zone_size():
    z = next(z for z in S["zones"] if z["name"] == "ZE Rotterdam")
    assert f"{round(z['residents'], -3):,.0f}" in TEXT


def test_pick_names_in_prose():
    assert P1["gemeente"] in TEXT
    assert S["thresholds"]["55"]["picks"][0]["gemeente"] in TEXT
    assert S["thresholds"]["35"]["picks"][1]["gemeente"] in TEXT


def test_candidate_count():
    assert f"{S['candidates']:,} candidate locations" in TEXT
