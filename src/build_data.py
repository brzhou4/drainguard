"""Build every data file the app reads, from public SF data. The app itself never downloads these at startup.

    python -m src.build_data              # download fresh 311 reports and drains, then rebuild
    python -m src.build_data --offline    # rebuild from the last download saved in data/raw/

Everything is computed before anything is written, so a failed download leaves the old files alone.
"""
import argparse
import json
import os
import threading
import time
from datetime import datetime

import pandas as pd
from scipy.spatial import cKDTree

from src import backtest, live, zone
from src.data import PROCESSED, ROOT, TZ
from src.results import METHODS, headline

RAW = ROOT / "data" / "raw"
OUTPUTS = ["drain_scores.csv", "all_drains.csv", "flood_risk_cells.csv", "nov18_incidents.csv",
           "flood_zone.geojson", "backtest.csv", "results_table.csv", "results.json"]  # results.json last: it carries the "last updated" stamp
REFRESH_EVERY_MIN = 60  # the Refresh button is public, so limit how often it can hit DataSF

_lock = threading.Lock()
_last_refresh = [None]


class RefreshBusy(Exception):
    """A refresh is running, or one just finished."""


def download():
    """(reports, inlets, flood zone, download date) from DataSF."""
    return live.fetch_reports(), live.fetch_inlets(), zone.fetch(), datetime.now(TZ).strftime("%Y-%m-%d")


def save_raw(reports, inlets, flood_zone, downloaded):
    RAW.mkdir(parents=True, exist_ok=True)
    reports.to_csv(RAW / "reports.csv", index=False)
    inlets.to_csv(RAW / "inlets.csv", index=False)
    (RAW / "flood_zone.geojson").write_text(json.dumps(flood_zone))
    (RAW / "snapshot.json").write_text(json.dumps({"downloaded": downloaded}))


def load_raw():
    """The last download, exactly as it was used (so results can be reproduced)."""
    reports = pd.read_csv(RAW / "reports.csv", dtype={"service_request_id": str}, parse_dates=["date"])
    inlets = pd.read_csv(RAW / "inlets.csv", dtype={"asset_id": str})
    flood_zone = json.loads((RAW / "flood_zone.geojson").read_text())
    return reports, inlets, flood_zone, json.loads((RAW / "snapshot.json").read_text())["downloaded"]


def results_table(rows):
    """Backtest rows for one storm, as readable percentages."""
    out = pd.DataFrame({"Top drains checked": rows["k"]})
    for key, name in METHODS.items():
        for metric in ("hit_rate", "coverage"):
            out[f"{name} {metric.replace('_', ' ')}"] = (rows[f"{key}_{metric}"] * 100).round(1).astype(str) + "%"
    return out


def write_outputs(reports, inlets, flood_zone, downloaded, out_dir=PROCESSED):
    """Run the pipeline, then swap all files in. Returns the results.json dict."""
    ranked = live.rank_drains(reports, inlets)
    if ranked.empty:
        raise ValueError("The pipeline ranked no drains; keeping the old files.")
    in_zone = zone.inside(flood_zone, inlets["lat"], inlets["lon"])
    tests = backtest.run_all(reports, inlets, in_zone)
    nov18 = tests[tests["storm_date"] == f"{live.TEST_START:%Y-%m-%d}"]
    top = nov18[nov18["k"] == 25].iloc[0]
    inc, storm_days = live.to_incidents(reports)
    train = inc[inc["date"] < live.TEST_START]
    info = {"hit_rate": float(top["drainguard_hit_rate"]), "coverage": float(top["drainguard_coverage"]),
            "random_hit_rate": float(top["random_hit_rate"]), "random_coverage": float(top["random_coverage"]),
            "data_last_updated": downloaded, "latest_report_date": f"{reports['date'].max():%Y-%m-%d}",
            "storm_days_used": sum(d < live.TEST_START for d in storm_days), "train_incidents": len(train),
            "train_last_date": f"{train['date'].max():%Y-%m-%d}", "test_incidents": int(top["test_incidents"]),
            "ranking_storm_days": len(storm_days), "ranking_incidents": len(inc),
            "ranking_last_date": f"{inc['date'].max():%Y-%m-%d}", "reports_downloaded": len(reports), "drains": len(inlets), "drains_in_flood_zone": int(in_zone.sum())}
    info = {"headline": headline(info), **info}

    shown = inc[inc["date"].between(live.TEST_START, live.TEST_END, inclusive="left")]  # map layer
    _, nearest = cKDTree(live.to_xy(inlets["lat"], inlets["lon"])).query(live.to_xy(shown["lat"], shown["lon"]))
    shown = shown[["lat", "lon"]].assign(neighborhood=inlets["neighborhood"].to_numpy()[nearest])  # nearest drain's

    frames = {"drain_scores.csv": ranked, "all_drains.csv": inlets[["asset_id", "lat", "lon"]].round(6),
              "flood_risk_cells.csv": live.flood_risk_cells(reports, inlets, ranked),
              "nov18_incidents.csv": shown,
              "backtest.csv": tests, "results_table.csv": results_table(nov18)}
    out_dir.mkdir(parents=True, exist_ok=True)
    texts = {name: df.to_csv(index=False) for name, df in frames.items()}
    texts["flood_zone.geojson"] = json.dumps(flood_zone)
    texts["results.json"] = json.dumps(info, indent=2) + "\n"
    for name in OUTPUTS:
        (out_dir / f".{name}.tmp").write_text(texts[name])
    for name in OUTPUTS:
        os.replace(out_dir / f".{name}.tmp", out_dir / name)
    return info


def build(offline=False, out_dir=PROCESSED):
    if offline:
        raw = load_raw()
    else:
        raw = download()
        save_raw(*raw)
    return write_outputs(*raw, out_dir=out_dir)


def refresh():
    """The app's "Refresh data" button: one at a time, at most once an hour."""
    if not _lock.acquire(blocking=False):
        raise RefreshBusy("A refresh is already running. Try again in a minute.")
    try:
        if _last_refresh[0] and time.time() - _last_refresh[0] < REFRESH_EVERY_MIN * 60:
            raise RefreshBusy("The data was refreshed less than an hour ago.")
        info = build()
        _last_refresh[0] = time.time()
        return info
    finally:
        _lock.release()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--offline", action="store_true", help="reuse the last download in data/raw/")
    print(json.dumps(build(offline=ap.parse_args().offline), indent=2))
