"""The city flood-map baseline: which drains are in the zone, and that the baseline only picks those."""
import numpy as np
import pytest

from src import backtest, zone
from tests.conftest import site, zone_around


def test_inside_respects_holes_and_separate_parts():
    sq = lambda a, b: [[a, a], [b, a], [b, b], [a, b], [a, a]]
    gj = {"features": [{"geometry": {"type": "MultiPolygon", "coordinates": [[sq(0, 10), sq(4, 6)], [sq(20, 22)]]}}]}
    assert list(zone.inside(gj, lat=[1, 5, 21, 15], lon=[1, 5, 21, 15])) == [True, False, True, False]


def test_zone_baselines_only_pick_drains_in_the_zone(city):
    reports, inlets = city
    in_zone = zone.inside(zone_around([1]), inlets["lat"], inlets["lon"])
    assert in_zone.sum() == 3
    row = backtest.run_storm(reports, inlets, "2022-03-12", ks=(2,), draws=20, in_zone=in_zone).iloc[0]
    assert row["flood_zone_hit_rate"] == row["flood_zone_random_hit_rate"] == 1.0  # site 1 floods every time
    dry = zone.inside(zone_around([9]), inlets["lat"], inlets["lon"])
    row = backtest.run_storm(reports, inlets, "2022-03-12", ks=(2,), draws=20, in_zone=dry).iloc[0]
    assert row["flood_zone_hit_rate"] == row["flood_zone_random_hit_rate"] == 0.0


def test_too_few_drains_in_the_zone_is_an_error(city):
    with pytest.raises(ValueError, match="flood zone"):
        backtest.run_storm(*city, "2022-03-12", ks=(2,), draws=5, in_zone=np.zeros(len(city[1]), bool))


def test_committed_backtest_has_the_flood_zone_for_every_storm():
    from src.data import load_table
    b = load_table("backtest.csv")
    cols = [f"{m}_{x}" for m in ("flood_zone", "flood_zone_random") for x in ("hit_rate", "coverage")]
    assert b[cols].notna().all().all()
