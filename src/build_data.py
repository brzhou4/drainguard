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

from src import live
from src.data import PROCESSED, ROOT, TZ

RAW = ROOT / "data" / "raw"
OUTPUTS = ["drain_scores.csv", "all_drains.csv", "flood_risk_cells.csv", "nov18_incidents.csv",
           "results_table.csv", "results.json"]  # results.json last: it carries the "last updated" stamp
REFRESH_EVERY_MIN = 60  # the Refresh button is public, so limit how often it can hit DataSF

_lock = threading.Lock()
_last_refresh = [None]


class RefreshBusy(Exception):
    """A refresh is running, or one just finished."""


def download():
    """(reports, inlets, download date) from DataSF."""
    return live.fetch_reports(), live.fetch_inlets(), datetime.now(TZ).strftime("%Y-%m-%d")


def save_raw(reports, inlets, downloaded):
    RAW.mkdir(parents=True, exist_ok=True)
    reports.to_csv(RAW / "reports.csv", index=False)
    inlets.to_csv(RAW / "inlets.csv", index=False)
    (RAW / "snapshot.json").write_text(json.dumps({"downloaded": downloaded}))


def load_raw():
    """The last download, exactly as it was used (so results can be reproduced)."""
    reports = pd.read_csv(RAW / "reports.csv", dtype={"service_request_id": str}, parse_dates=["date"])
    inlets = pd.read_csv(RAW / "inlets.csv", dtype={"asset_id": str})
    return reports, inlets, json.loads((RAW / "snapshot.json").read_text())["downloaded"]


def write_outputs(reports, inlets, downloaded, out_dir=PROCESSED):
    """Run the pipeline, then swap all files in. Returns the results.json dict."""
    ranked, all_inlets, results, summary, test, cells = live.analyze(reports, inlets)
    if ranked.empty:
        raise ValueError("The pipeline ranked no drains; keeping the old files.")
    pct = results.copy()
    for c in pct.columns[1:]:
        pct[c] = (pct[c] * 100).round(1).astype(str) + "%"
    k25 = results[results["K drains"] == 25] if len(results) else results
    hit = "Hit rate: DrainGuard drains at a Nov 18 flood spot"
    info = {"headline": f"{k25.iloc[0][hit]:.0%} hit" if len(k25) else "no Nov 18 data",
            "data_last_updated": downloaded, "latest_report_date": str(reports["date"].max().date()), **summary}

    frames = {"drain_scores.csv": ranked, "all_drains.csv": all_inlets.round(6), "flood_risk_cells.csv": cells,
              "nov18_incidents.csv": test, "results_table.csv": pct}
    out_dir.mkdir(parents=True, exist_ok=True)
    texts = {name: df.to_csv(index=False) for name, df in frames.items()}
    texts["results.json"] = json.dumps(info, indent=2) + "\n"
    for name in OUTPUTS:
        (out_dir / f".{name}.tmp").write_text(texts[name])
    for name in OUTPUTS:
        os.replace(out_dir / f".{name}.tmp", out_dir / name)
    return info


def build(offline=False, out_dir=PROCESSED):
    if offline:
        reports, inlets, downloaded = load_raw()
    else:
        reports, inlets, downloaded = download()
        save_raw(reports, inlets, downloaded)
    return write_outputs(reports, inlets, downloaded, out_dir)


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
