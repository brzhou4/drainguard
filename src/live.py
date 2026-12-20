"""Rank SF storm drains from real public data. Run offline by src/build_data.py, never at page load.

Method (past incidents + greedy coverage):
1. Download every 311 flood / clogged-drain report and every mapped storm drain.
2. Storm day = a day with >= 25 flood reports citywide. Keep reports on storm days.
3. Merge reports on the same day within ~30 m into one incident (duplicate removal).
4. Use only incidents BEFORE 2026-11-18 to pick drains (no leakage).
5. Greedy maximum coverage: pick drains one at a time, each covering the most
   not-yet-covered past incidents within 100 m. Rank 1-25 Urgent, 26-100 High, 101-250 Watch.
6. Test: src/backtest.py scores the same picking code on Nov 18 and on earlier storms.
"""
import heapq

import numpy as np
import pandas as pd
import requests
from scipy.spatial import cKDTree

BASE = "https://data.sf.gov/resource"
TEST_START = pd.Timestamp("2026-11-18")
TEST_END = pd.Timestamp("2026-11-20")          # the map layer shows Nov 18-19
RADIUS_M = 100
STORM_DAY_MIN_REPORTS = 25
N_RANKED = 250
LAT0 = 37.76
BBOX = (37.70, 37.83, -122.52, -122.35)          # lat min, lat max, lon min, lon max

FLOOD_WHERE = ("((service_name='Sewer Issues' AND service_subtype='Flooding') OR "
               "(service_name='Sewer' AND service_subtype in('flooding','catch_basin'))) "
               "AND lat IS NOT NULL")


def to_xy(lat, lon):
    """Lat/lon to approximate meters (fine for distances inside one city)."""
    lat, lon = np.asarray(lat, float), np.asarray(lon, float)
    return np.c_[lon * 111320 * np.cos(np.radians(LAT0)), lat * 110540]


def in_sf(df, lat="lat", lon="lon"):
    return df[df[lat].between(BBOX[0], BBOX[1]) & df[lon].between(BBOX[2], BBOX[3])]


def _get_all(dataset, params, page=50000):
    rows, offset = [], 0
    while True:
        p = dict(params, **{"$limit": page, "$offset": offset})
        r = requests.get(f"{BASE}/{dataset}.json", params=p, timeout=120)
        r.raise_for_status()
        batch = r.json()
        rows += batch
        if len(batch) < page:
            return rows
        offset += page


def fetch_reports():
    rows = _get_all("vw6y-z8j6", {
        "$select": "service_request_id,requested_datetime,service_subtype,lat,long",
        "$where": FLOOD_WHERE, "$order": "service_request_id"})
    df = pd.DataFrame(rows)
    df["lat"] = pd.to_numeric(df["lat"], errors="coerce")
    df["lon"] = pd.to_numeric(df["long"], errors="coerce")
    df["time"] = pd.to_datetime(df["requested_datetime"], errors="coerce")
    df = in_sf(df.dropna(subset=["lat", "lon", "time"]))
    df["date"] = df["time"].dt.normalize()
    return df[["service_request_id", "date", "service_subtype", "lat", "lon"]]


def fetch_inlets():
    rows = _get_all("jtgq-b7c5", {
        "$select": "puc_maximo_asset_id,drain_type,analysis_neighborhood,location",
        "$order": "puc_maximo_asset_id"})
    out = []
    for r in rows:
        loc = r.get("location") or {}
        coords = loc.get("coordinates") if isinstance(loc, dict) else None
        if coords and len(coords) == 2:
            out.append({"asset_id": r.get("puc_maximo_asset_id"), "drain_type": r.get("drain_type", ""),
                        "neighborhood": r.get("analysis_neighborhood") or "Unknown",
                        "lon": float(coords[0]), "lat": float(coords[1])})
    return in_sf(pd.DataFrame(out)).drop_duplicates("asset_id").reset_index(drop=True)


def to_incidents(reports):
    """Storm days only, then merge same-day reports within ~30 m."""
    per_day = reports.groupby("date").size()
    storm_days = set(per_day[per_day >= STORM_DAY_MIN_REPORTS].index)
    r = reports[reports["date"].isin(storm_days)].copy()
    xy = to_xy(r["lat"], r["lon"])
    r["gx"], r["gy"] = np.round(xy[:, 0] / 30).astype(int), np.round(xy[:, 1] / 30).astype(int)
    inc = r.drop_duplicates(["date", "gx", "gy"]).reset_index(drop=True)
    return inc, storm_days


def greedy_cover(cov_lists, n_items, k):
    """Lazy greedy maximum coverage. Returns (picked indices, gains)."""
    covered = np.zeros(n_items, bool)
    heap = [(-len(c), i) for i, c in enumerate(cov_lists) if len(c)]
    heapq.heapify(heap)
    picks, gains = [], []
    while heap and len(picks) < k:
        neg, i = heapq.heappop(heap)
        gain = int((~covered[cov_lists[i]]).sum())
        if gain == 0:
            continue
        if heap and gain < -heap[0][0]:
            heapq.heappush(heap, (-gain, i))
            continue
        picks.append(i)
        gains.append(gain)
        covered[cov_lists[i]] = True
    return picks, gains


def pick_drains(train, inlets, k):
    """The deployed picking method, also used by every backtest.
    Returns (picked rows, new incidents each pick adds, past incidents within RADIUS_M of every drain)."""
    tree = cKDTree(to_xy(train["lat"], train["lon"]))
    cov = [np.asarray(c, int) for c in tree.query_ball_point(to_xy(inlets["lat"], inlets["lon"]), r=RADIUS_M)]
    picks, gains = greedy_cover(cov, len(train), k)
    return picks, gains, np.array([len(c) for c in cov])


def rank_drains(reports, inlets):
    """The top N_RANKED drains, using only incidents before TEST_START."""
    inc, _ = to_incidents(reports)
    train = inc[inc["date"] < TEST_START].reset_index(drop=True)
    picks, gains, past = pick_drains(train, inlets, N_RANKED)
    ranked = inlets.iloc[picks].copy().reset_index(drop=True)
    near = cKDTree(to_xy(train["lat"], train["lon"])).query_ball_point(to_xy(ranked["lat"], ranked["lon"]), r=RADIUS_M)
    ranked["rank"] = np.arange(1, len(ranked) + 1)
    ranked["tier"] = np.where(ranked["rank"] <= 25, "Urgent", np.where(ranked["rank"] <= 100, "High", "Watch"))
    ranked["past_incidents"] = past[picks]
    ranked["storm_days"] = [train["date"].iloc[c].nunique() for c in near]
    ranked["new_coverage"] = gains
    ranked["risk"] = (ranked["new_coverage"] / max(gains[0], 1)).round(3) if gains else 0
    ranked["reason"] = [f"Flooding reported within {RADIUS_M} m on {d} past storm days ({t} incidents)."
                        for d, t in zip(ranked["storm_days"], ranked["past_incidents"])]
    ranked["is_fake"] = False
    return ranked


CELL_M = 250


def flood_risk_cells(reports, inlets, ranked):
    """~250 m squares (only where mapped drains exist). Flood risk % = share of past storm days
    (before Nov 18) with at least one flood incident in the square."""
    inc, storm_days = to_incidents(reports)
    train = inc[inc["date"] < TEST_START]
    n_days = max(1, sum(1 for d in storm_days if d < TEST_START))
    cos = np.cos(np.radians(LAT0))

    def cell_ids(lat, lon):
        xy = to_xy(lat, lon)
        return np.floor(xy[:, 0] / CELL_M).astype(int), np.floor(xy[:, 1] / CELL_M).astype(int)

    dx, dy = cell_ids(inlets["lat"], inlets["lon"])
    cells = pd.DataFrame({"cx": dx, "cy": dy, "neighborhood": inlets["neighborhood"].to_numpy()})
    cells = (cells.groupby(["cx", "cy"])
             .agg(drains=("neighborhood", "size"),
                  neighborhood=("neighborhood", lambda s: s.mode().iloc[0] if len(s.mode()) else "Unknown"))
             .reset_index())
    tx, ty = cell_ids(train["lat"], train["lon"])
    t = pd.DataFrame({"cx": tx, "cy": ty, "date": train["date"].to_numpy()})
    days = t.groupby(["cx", "cy"])["date"].nunique().rename("flood_days").reset_index()
    incs = t.groupby(["cx", "cy"]).size().rename("incidents").reset_index()
    cells = cells.merge(days, how="left").merge(incs, how="left").fillna({"flood_days": 0, "incidents": 0})
    if len(ranked):
        rx, ry = cell_ids(ranked["lat"], ranked["lon"])
        rk = pd.DataFrame({"cx": rx, "cy": ry}).groupby(["cx", "cy"]).size().rename("ranked").reset_index()
        cells = cells.merge(rk, how="left")
    cells["ranked"] = cells.get("ranked", 0)
    cells = cells.fillna({"ranked": 0})
    cells["pct"] = (100 * cells["flood_days"] / n_days).round(1)
    cells["city_avg"] = round(float(cells["pct"].mean()), 1)
    # corners back to lat/lon
    cells["lon0"] = cells["cx"] * CELL_M / (111320 * cos)
    cells["lon1"] = (cells["cx"] + 1) * CELL_M / (111320 * cos)
    cells["lat0"] = cells["cy"] * CELL_M / 110540
    cells["lat1"] = (cells["cy"] + 1) * CELL_M / 110540
    cells["n_days"] = n_days
    return cells
