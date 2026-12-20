"""Shared synthetic data: a tiny fake city with a known flood history (no network, no real files)."""
import numpy as np
import pandas as pd
import pytest

LAT, LON = 37.76, -122.42
STEP = 0.003  # about 330 m of latitude, so each site is its own 100 m neighborhood


def site(i):
    return LAT + STEP * i, LON


def storm(date, sites, per_site, jitter=0.0004, seed=0):
    """`per_site` reports near each site on one day (spread out, so the 30 m merge keeps most of them)."""
    rng = np.random.default_rng(seed)
    rows = []
    for s in sites:
        la, lo = site(s)
        for _ in range(per_site):
            rows.append({"date": pd.Timestamp(date), "service_subtype": "flooding",
                         "lat": la + rng.uniform(-jitter, jitter), "lon": lo + rng.uniform(-jitter, jitter)})
    return rows


@pytest.fixture
def city():
    """(reports, inlets). Sites 0 and 1 flood in every storm; site 2 only in the last one; site 9 never."""
    rows = (storm("2020-01-10", [0, 1], 20, seed=1) + storm("2021-02-11", [0, 1], 30, seed=2)
            + storm("2022-03-12", [0, 1, 2], 40, seed=3) + storm("2022-06-01", [5], 3, seed=4))  # last: not a storm day
    reports = pd.DataFrame(rows)
    reports.insert(0, "service_request_id", [str(i) for i in range(len(reports))])
    inlets = pd.DataFrame([{"asset_id": f"CB-{i}-{j}", "drain_type": "Catch Basin", "neighborhood": f"Hood {i}",
                            "lat": site(i)[0] + j * 0.0001, "lon": site(i)[1]} for i in range(10) for j in range(3)])
    return reports, inlets


def zone_around(sites, half=0.001):
    """A flood-zone GeoJSON with one square around each site."""
    polys = []
    for s in sites:
        la, lo = site(s)
        polys.append([[[lo - half, la - half], [lo + half, la - half], [lo + half, la + half], [lo - half, la + half],
                       [lo - half, la - half]]])
    return {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {},
                                                       "geometry": {"type": "MultiPolygon", "coordinates": polys}}]}
