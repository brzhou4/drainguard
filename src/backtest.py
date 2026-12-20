"""Test DrainGuard on past storms: pick drains with data from before the storm, then score them on that day.

    python -m src.backtest                     # every test storm (uses data/raw/, downloads if it is empty)
    python -m src.backtest --date 2019-12-07   # any storm day

Two numbers for every way of picking K drains:
- hit rate: the share of the K drains with at least one report within 100 m that day
- coverage: the share of that day's incidents within 100 m of at least one of the K drains

Baselines: random drains; the drains with the most past incidents; and drains inside SFPUC's 100-year flood zone.
The flood-zone baseline ranks the zone's drains by past incidents, because that gives it the same history DrainGuard
gets. The map has no ranking of its own, so random drains inside the zone (the map alone) are scored too.
`python -m src.build_data` saves the table to data/processed/backtest.csv.
"""
import argparse

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from scipy.spatial import cKDTree

from src import live

KS = (25, 50, 100, 250)
N_STORMS = 6      # the biggest past storms, tested along with Nov 18, 2026
N_DRAWS = 1000    # random baseline: average of this many random picks


def check_no_leakage(train, test_date):
    """Stop if any training incident is from the test date or later."""
    late = train["date"] >= pd.Timestamp(test_date)
    if late.any():
        raise ValueError(f"leakage: {int(late.sum())} training incidents are on or after {pd.Timestamp(test_date):%Y-%m-%d}")


def split(reports, test_date):
    """(training incidents strictly before test_date, incidents on test_date)."""
    test_date = pd.Timestamp(test_date)
    inc, _ = live.to_incidents(reports)
    train = inc[inc["date"] < test_date].reset_index(drop=True)
    check_no_leakage(train, test_date)
    return train, inc[inc["date"] == test_date].reset_index(drop=True)


def drainguard_picks(reports, inlets, test_date, k):
    """Row numbers of the k drains DrainGuard would have picked the day before test_date."""
    train, _ = split(reports, test_date)
    return live.pick_drains(train, inlets, k)[0]


def biggest_storms(reports, n=N_STORMS, skip=()):
    """The n storm days with the most reports citywide, biggest first. Ties: more flooding-only reports first."""
    days = pd.DataFrame({"all": reports.groupby("date").size(),
                         "flood": (reports["service_subtype"] != "catch_basin").groupby(reports["date"]).sum()})
    days = days[days["all"] >= live.STORM_DAY_MIN_REPORTS].drop(index=[pd.Timestamp(d) for d in skip], errors="ignore")
    return list(days.sort_values(["all", "flood"], ascending=False).index[:n])


def run_storm(reports, inlets, test_date, ks=KS, draws=N_DRAWS, seed=0, in_zone=None):
    """One row per K: DrainGuard and each baseline, scored on test_date.
    in_zone: True/False per drain (src/zone.py); leaves out the flood-zone baselines if not given."""
    test_date = pd.Timestamp(test_date)
    train, test = split(reports, test_date)
    if train.empty or test.empty:
        raise ValueError(f"{test_date:%Y-%m-%d} can't be tested: it needs {live.STORM_DAY_MIN_REPORTS}+ reports that "
                         "day and at least one earlier storm")
    inlet_xy = live.to_xy(inlets["lat"], inlets["lon"])
    near = cKDTree(live.to_xy(test["lat"], test["lon"])).query_ball_point(inlet_xy, r=live.RADIUS_M)
    rows = np.repeat(np.arange(len(near)), [len(c) for c in near])
    cols = np.concatenate([np.asarray(c, int) for c in near])
    near = csr_matrix((np.ones(len(rows), np.int32), (rows, cols)), shape=(len(inlets), len(test)))
    has_report = near.getnnz(axis=1) > 0

    def score(idx):
        idx = np.asarray(idx, int)
        return has_report[idx].mean(), len(np.unique(near[idx].indices)) / len(test)

    picks, _, past = live.pick_drains(train, inlets, max(ks))
    by_past = np.argsort(-past, kind="stable")
    rng = np.random.default_rng(seed)

    def random_mean(pool):
        """Average score of random picks from `pool`, for each K."""
        draw = [rng.choice(pool, min(max(ks), len(pool)), replace=False) for _ in range(draws)]
        return {k: np.mean([score(d[:k]) for d in draw], axis=0) for k in ks}

    rand = random_mean(np.arange(len(inlets)))
    if in_zone is not None:
        if in_zone.sum() < max(ks):
            raise ValueError(f"only {in_zone.sum()} drains are in the flood zone; {max(ks)} are needed")
        zone_by_past, zone_rand = by_past[in_zone[by_past]], random_mean(np.flatnonzero(in_zone))
    out = []
    for k in ks:
        row = {"storm_date": f"{test_date:%Y-%m-%d}", "k": k}
        scores = {"drainguard": score(picks[:k]), "random": rand[k], "past_reports": score(by_past[:k])}
        if in_zone is not None:
            scores |= {"flood_zone": score(zone_by_past[:k]), "flood_zone_random": zone_rand[k]}
        for name, (hit, cover) in scores.items():
            row[f"{name}_hit_rate"], row[f"{name}_coverage"] = round(float(hit), 4), round(float(cover), 4)
        out.append({**row, "test_incidents": len(test), "train_incidents": len(train)})
    return pd.DataFrame(out)


def run_all(reports, inlets, in_zone, draws=N_DRAWS):
    """The biggest past storms plus Nov 18, 2026, oldest first."""
    main = live.TEST_START
    first = min(live.to_incidents(reports)[1])  # nothing earlier to learn from, so it can't be tested
    dates = sorted(biggest_storms(reports, skip=[main, first]) + [main])
    return pd.concat([run_storm(reports, inlets, d, draws=draws, in_zone=in_zone) for d in dates], ignore_index=True)


if __name__ == "__main__":
    from src import build_data, zone
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", help="test one storm day, YYYY-MM-DD")
    args = ap.parse_args()
    if not (build_data.RAW / "snapshot.json").exists():
        build_data.save_raw(*build_data.download())
    reports, inlets, flood_zone, downloaded = build_data.load_raw()
    in_zone = zone.inside(flood_zone, inlets["lat"], inlets["lon"])
    print(f"311 reports, drains and flood zone downloaded {downloaded}")
    table = run_storm(reports, inlets, args.date, in_zone=in_zone) if args.date else run_all(reports, inlets, in_zone)
    print(table.to_string(index=False))
