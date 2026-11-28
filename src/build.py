"""Build every number on the page and the Excel workbook from cached public data.

Inputs in .cache/ (README explains how to download them):
  cbs100/cbs_vk100_2025_v1.gpkg   CBS population per 100 m cell, 1 Jan 2025
  ndw_zones.geojson               NDW emission zones (CC0), downloaded 28 Nov 2026
  coropgebied_gegeneraliseerd.geojson, provincie_gegeneraliseerd.geojson,
  gemeente_gegeneraliseerd.geojson, gemeente_labelpoint.geojson   CBS/PDOK boundaries 2025
  osrm_calibration.json           594 road routes from the public OSRM demo server (one-off)
Outputs:
  public/data/summary.json and public/data/*.json for the page
  public/downloads/amazon-nl-same-day-reach.xlsx
"""
import json
import pathlib
import sys
import time

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely import contains_xy

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from model import (candidate_grid, coverage_matrix, fit_drive_time, greedy_sites,  # noqa: E402
                   marginal_gain, minutes_between, radius_m, reach_mask)

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache"
OUT = ROOT / "public" / "data"
SECRET_POP = 2.5          # CBS hides cells with 1 to 4 residents; count them at the midpoint
AGG = 1000                # demand cells for the site search (m)
CAND_SPACING = 2500       # candidate grid (m)
ROUTE_AREA = 2000         # square used as a stand-in for one van route area (m)
PICKS = 5
THRESHOLDS = (35, 45, 55)

# Amazon's two same-day origins in the Randstad today (RD New metres)
ORIGINS = {
    "DNL1 delivery station, Rozenburg (Haarlemmermeer)": (110098.49, 477159.77),
    "Fulfilment centre run by Dragonfly, Waddinxveen": (101940.93, 448730.26),
}
# The cities Amazon and the press name as the area served from Rozenburg
RANDSTAD = ["Amsterdam", "Rotterdam", "'s-Gravenhage", "Utrecht", "Haarlem"]
# Named places to compare as a second same-day origin: regional logistics hubs and Amazon's
# other Dutch sites. Coordinates are the CBS label point of the municipality, not a plot.
NAMED = ["'s-Hertogenbosch", "Eindhoven", "Valkenswaard", "Tilburg", "Breda", "Venlo",
         "Nijmegen", "Arnhem", "Apeldoorn", "Zwolle", "Amersfoort", "Almere", "Groningen",
         "Enschede", "Almelo", "Maastricht", "Middelburg (Z.)"]
DISPLAY = {"'s-Gravenhage": "The Hague", "Middelburg (Z.)": "Middelburg"}


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def load_cells():
    g = gpd.read_file(CACHE / "cbs100" / "cbs_vk100_2025_v1.gpkg",
                      columns=["aantal_inwoners", "aantal_part_huishoudens"])
    c = g.geometry.centroid
    p = g["aantal_inwoners"].to_numpy(float)
    h = g["aantal_part_huishoudens"].to_numpy(float)
    df = pd.DataFrame({"x": c.x.to_numpy(), "y": c.y.to_numpy(),
                       "pop": np.where(p > 0, p, SECRET_POP),
                       "secret": p < 0,
                       "hh": np.where(h > 0, h, np.where(p > 0, 0, 1.0))})
    return df


def attach_regions(cells):
    pts = gpd.GeoDataFrame(cells[["x", "y"]], geometry=gpd.points_from_xy(cells.x, cells.y),
                           crs=28992)
    for layer, col in (("coropgebied", "corop"), ("provincie", "province"), ("gemeente", "gemeente")):
        poly = gpd.read_file(CACHE / f"{layer}_gegeneraliseerd.geojson")[["statnaam", "geometry"]]
        j = gpd.sjoin(pts, poly, how="left", predicate="within")
        j = j[~j.index.duplicated()]
        cells[col] = j["statnaam"].reindex(cells.index).fillna("").to_numpy()
    # cells on a generalised border fall outside every polygon: take the nearest region
    for col, layer in (("corop", "coropgebied"), ("province", "provincie"), ("gemeente", "gemeente")):
        miss = cells[col] == ""
        if miss.any():
            poly = gpd.read_file(CACHE / f"{layer}_gegeneraliseerd.geojson")[["statnaam", "geometry"]]
            j = gpd.sjoin_nearest(pts[miss.to_numpy()], poly, how="left")
            j = j[~j.index.duplicated()]
            cells.loc[miss, col] = j["statnaam"].to_numpy()
    return cells


def load_zones():
    z = gpd.read_file(CACHE / "ndw_zones.geojson").to_crs(28992)
    z = z[z.zoneType == "ZERO_EMISSION_ZONE"].copy()
    z["start"] = pd.to_datetime(z["validFrom"]).dt.date.astype(str)
    z["status"] = z["trafficOrderStatus"]
    z["municipality"] = z["county"].apply(
        lambda c: (json.loads(c) if isinstance(c, str) else (c or {})).get("name", ""))
    return z.reset_index(drop=True)


def attach_zones(cells, zones):
    xy = cells[["x", "y"]].to_numpy()
    first = np.full(len(cells), "", dtype=object)
    name = np.full(len(cells), "", dtype=object)
    for _, zrow in zones.sort_values("start").iterrows():
        inside = contains_xy(zrow.geometry, xy[:, 0], xy[:, 1]) & (first == "")
        first[inside] = zrow.start
        name[inside] = zrow.municipality
    cells["ze_start"] = first
    cells["ze_city"] = name
    cells["in_ze"] = first != ""
    # route-area proxy: every 2 km square that holds any resident inside a zone
    key = (cells.x // ROUTE_AREA).astype(int) * 100000 + (cells.y // ROUTE_AREA).astype(int)
    touched = set(key[cells.in_ze & (cells["pop"] > 0)])
    cells["ze_route_area"] = key.isin(touched).to_numpy()
    return cells


def calibrate():
    rows = json.loads((CACHE / "osrm_calibration.json").read_text())
    km = np.array([r[5] for r in rows]) / 1000
    mins = np.array([r[7] for r in rows]) / 60
    a, b, mae, mape = fit_drive_time(km, mins)
    return {"a": a, "b": b, "mae_min": mae, "median_abs_pct": mape, "n": len(rows),
            "origins": sorted({r[0] for r in rows})}, rows


def labelpoints():
    lp = gpd.read_file(CACHE / "gemeente_labelpoint.geojson")
    lp = lp.drop_duplicates("statcode")
    return {r.statnaam: (r.geometry.x, r.geometry.y) for r in lp.itertuples()}


def catchment_stats(cells, mask):
    pop = cells["pop"].to_numpy()
    sub = mask
    total = pop[sub].sum()
    ze = pop[sub & cells.in_ze.to_numpy()].sum()
    route = pop[sub & cells.ze_route_area.to_numpy()].sum()
    by_year = {}
    for yr in ("2025", "2026", "2027", "2028", "2029", "2030"):
        m = sub & cells.in_ze.to_numpy() & (cells.ze_start.astype(str) <= f"{yr}-12-31").to_numpy() \
            & (cells.ze_start.astype(str) != "").to_numpy()
        by_year[yr] = float(pop[m].sum())
    cities = sorted({c for c in cells.loc[sub & cells.in_ze.to_numpy(), "ze_city"] if c})
    return {"pop": float(total), "ze_pop": float(ze), "ze_share": float(ze / total) if total else 0.0,
            "route_pop": float(route), "route_share": float(route / total) if total else 0.0,
            "ze_by_year": by_year, "ze_cities": cities}


def where(cells, site):
    """Municipality, COROP region and province of the 100 m cell nearest to a site."""
    d = np.hypot(cells.x.to_numpy() - site[0], cells.y.to_numpy() - site[1])
    i = int(np.argmin(d))
    r = cells.iloc[i]
    return {"gemeente": r.gemeente, "corop": r.corop, "province": r.province,
            "x": round(float(site[0])), "y": round(float(site[1]))}


def main():
    t0 = time.time()
    cal, cal_rows = calibrate()
    a, b = cal["a"], cal["b"]
    log("calibration", cal)
    cells = load_cells()
    log("cells", len(cells), "residents", round(cells["pop"].sum()))
    cells = attach_regions(cells)
    zones = load_zones()
    cells = attach_zones(cells, zones)
    log("zones", len(zones), "residents in a zone", round(cells.loc[cells.in_ze, "pop"].sum()))
    xy = cells[["x", "y"]].to_numpy()
    pop = cells["pop"].to_numpy()
    total = float(pop.sum())
    origins = list(ORIGINS.values())
    lp = labelpoints()

    # 1. what "Randstad" means in drive time: the smallest threshold that reaches all five cities
    city_min = {}
    for c in RANDSTAD:
        p = np.array([lp[c]])
        city_min[DISPLAY.get(c, c)] = float(min(minutes_between(p, o, a, b)[0] for o in origins))
    t_randstad = max(city_min.values())
    T = int(np.ceil(t_randstad / 5.0) * 5)
    log("Randstad cities", city_min, "threshold", T)

    out = {"as_of": "2026-11-28", "calibration": cal, "total_pop": total,
           "secret_cells": int(cells.secret.sum()), "threshold_min": T,
           "randstad_city_minutes": city_min, "zones": [], "thresholds": {}}
    for _, z in zones.iterrows():
        m = contains_xy(z.geometry, xy[:, 0], xy[:, 1])
        out["zones"].append({"name": z.identification if not str(z.identification).isdigit() else f"ZE {z.municipality}", "municipality": z.municipality,
                             "start": z.start, "status": z.status,
                             "residents": float(pop[m].sum())})
    out["ze_total_pop"] = float(pop[cells.in_ze.to_numpy()].sum())

    # demand aggregated to 1 km for the search
    key = (cells.x // AGG).astype(int) * 100000 + (cells.y // AGG).astype(int)
    agg = cells.assign(k=key).groupby("k").agg(x=("x", "mean"), y=("y", "mean"), pop=("pop", "sum"))
    axy = agg[["x", "y"]].to_numpy()
    apop = agg["pop"].to_numpy()
    cand = candidate_grid(axy, apop, CAND_SPACING, 1500)
    log("demand cells", len(agg), "candidates", len(cand))
    out["candidates"] = int(len(cand))

    named_rows = []
    for T_i in THRESHOLDS + ((T,) if T not in THRESHOLDS else ()):
        R = radius_m(T_i, a, b)
        today = reach_mask(xy, origins, R)
        today_agg = reach_mask(axy, origins, R)
        cover = coverage_matrix(cand, axy, R)
        picks = greedy_sites(cover, apop, today_agg, PICKS)
        covered = today.copy()
        steps = []
        for rank, (j, _) in enumerate(picks, 1):
            site = cand[j]
            new = reach_mask(xy, [site], R) & ~covered
            steps.append({"rank": rank, **where(cells, site),
                          "added_pop": float(pop[new].sum()),
                          "cum_share": float(pop[covered | new].sum() / total),
                          "new_area": catchment_stats(cells, new),
                          "full_catchment": catchment_stats(cells, reach_mask(xy, [site], R))})
            covered |= new
        out["thresholds"][str(T_i)] = {
            "radius_km": R / 1000, "today_share": float(pop[today].sum() / total),
            "today": catchment_stats(cells, today), "picks": steps}
        for name in NAMED:
            site = lp[name]
            gain = marginal_gain(xy, pop, today, site, R)
            full = reach_mask(xy, [site], R)
            named_rows.append({"threshold": T_i, "place": DISPLAY.get(name, name),
                               **where(cells, site), "added_pop": gain,
                               "added_share": gain / total,
                               **{f"full_{k}": v for k, v in catchment_stats(cells, full).items()
                                  if k in ("pop", "ze_share", "route_share")},
                               "new_ze": catchment_stats(cells, full & ~today)["ze_share"],
                               "new_route": catchment_stats(cells, full & ~today)["route_share"]})
        log("threshold", T_i, "today", round(out["thresholds"][str(T_i)]["today_share"] * 100, 1),
            [(s["gemeente"], round(s["added_pop"] / 1e6, 2)) for s in steps])
    out["named"] = named_rows

    # regions: COROP share reachable today and after the first two picks at the main threshold
    R = radius_m(T, a, b)
    today = reach_mask(xy, origins, R)
    main_picks = out["thresholds"][str(T)]["picks"]
    after1 = today | reach_mask(xy, [(main_picks[0]["x"], main_picks[0]["y"])], R)
    after2 = after1 | reach_mask(xy, [(main_picks[1]["x"], main_picks[1]["y"])], R)
    reg = cells.assign(today=today * pop, after1=after1 * pop, after2=after2 * pop,
                       ze=cells.in_ze * pop) \
        .groupby(["province", "corop"]).agg(pop=("pop", "sum"), today=("today", "sum"),
                                             after1=("after1", "sum"), after2=("after2", "sum"),
                                             ze=("ze", "sum")).reset_index()
    out["regions"] = reg.sort_values("pop", ascending=False).to_dict("records")

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(out, indent=1, default=float))
    (ROOT / "public" / "data" / "calibration.json").write_text(json.dumps(cal_rows))
    log("done in", round(time.time() - t0), "s")

    from workbook import write_workbook
    write_workbook(out, cal_rows, ROOT / "public" / "downloads" / "amazon-nl-same-day-reach.xlsx")
    log("workbook written")


if __name__ == "__main__":
    main()
