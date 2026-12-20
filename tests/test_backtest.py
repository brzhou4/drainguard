"""The multi-storm test: correct numbers on a small known city, and no peeking at the test storm."""
import numpy as np
import pandas as pd
import pytest

from src import backtest, live
from tests.conftest import storm

DATE = pd.Timestamp("2022-03-12")


def test_split_trains_only_before_and_tests_only_on_the_date(city):
    train, test = backtest.split(city[0], DATE)
    assert train["date"].max() < DATE
    assert set(test["date"]) == {DATE}


@pytest.mark.parametrize("leaked_date", ["2022-03-12", "2022-03-13", "2026-01-01"])
def test_leakage_check_fails_on_any_training_incident_on_or_after_the_date(city, leaked_date):
    train, _ = backtest.split(city[0], DATE)
    backtest.check_no_leakage(train, DATE)  # clean data passes
    leaked = pd.concat([train, train.head(1).assign(date=pd.Timestamp(leaked_date))])
    with pytest.raises(ValueError, match="leakage"):
        backtest.check_no_leakage(leaked, DATE)


def test_picks_do_not_change_when_the_test_storm_and_the_future_change(city):
    reports, inlets = city
    future = pd.DataFrame(storm("2022-03-12", [7, 8], 90, seed=9) + storm("2023-01-01", [8], 90, seed=8))
    changed = pd.concat([reports[reports["date"] < DATE], future], ignore_index=True)
    assert backtest.drainguard_picks(reports, inlets, DATE, 5) == backtest.drainguard_picks(changed, inlets, DATE, 5)


def test_hit_rate_and_coverage_on_a_known_city(city):
    reports, inlets = city
    row = backtest.run_storm(reports, inlets, DATE, ks=(2,), draws=200).iloc[0]
    _, test = backtest.split(reports, DATE)
    # Two picks land on the two sites that always flood: both hit, and they cover everything but site 2.
    at_site2 = (test["lat"] - (37.76 + 2 * 0.003)).abs() < 0.001
    assert row["drainguard_hit_rate"] == 1.0
    assert row["drainguard_coverage"] == pytest.approx((~at_site2).mean(), abs=1e-4)
    assert row["random_hit_rate"] == pytest.approx(0.3, abs=0.06)  # 3 of the 10 sites flooded
    assert row["test_incidents"] == len(test)


def test_past_reports_baseline_can_pick_neighboring_drains(city):
    row = backtest.run_storm(*city, DATE, ks=(2,), draws=10).iloc[0]
    assert row["past_reports_hit_rate"] == 1.0
    assert row["past_reports_coverage"] < row["drainguard_coverage"]  # both picks are on the same corner


def test_date_without_a_storm_is_an_error_not_a_zero(city):
    with pytest.raises(ValueError, match="2022-06-01"):
        backtest.run_storm(*city, "2022-06-01", ks=(2,), draws=10)


def test_biggest_storms_by_report_count_breaks_ties_by_flood_only_reports():
    day = lambda d, n, sub: [{"date": pd.Timestamp(d), "service_subtype": sub}] * n
    reports = pd.DataFrame(day("2021-01-01", 50, "flooding") + day("2022-01-01", 30, "flooding")
                           + day("2022-01-01", 20, "catch_basin") + day("2023-01-01", 60, "flooding")
                           + day("2024-01-01", 24, "flooding"))
    assert backtest.biggest_storms(reports, 2) == [pd.Timestamp("2023-01-01"), pd.Timestamp("2021-01-01")]
    assert len(backtest.biggest_storms(reports, 10)) == 3  # 24 reports is not a storm day
    assert pd.Timestamp("2023-01-01") not in backtest.biggest_storms(reports, 10, skip=["2023-01-01"])


def test_live_ranking_uses_the_tested_method(city):
    """Given only what was known before the storm, the live code picks exactly the drains the backtest scored."""
    reports, inlets = city
    ranked = live.rank_drains(reports[reports["date"] < DATE], inlets)
    picks = backtest.drainguard_picks(reports, inlets, DATE, live.N_RANKED)
    assert list(ranked["asset_id"]) == list(inlets["asset_id"].iloc[picks])


def test_live_ranking_learns_from_the_latest_storm(city, monkeypatch):
    monkeypatch.setattr(live, "TEST_START", DATE)  # the main test storm must not be a cutoff for the live list
    ranked = live.rank_drains(*city)
    assert "Hood 2" in set(ranked["neighborhood"])  # site 2 flooded only in the last storm
    cells = live.flood_risk_cells(*city, ranked)
    assert cells["n_days"].iloc[0] == 3  # all three storm days, not just the first two


def test_results_json_separates_the_live_list_from_the_test():
    from src.data import load_results
    r = load_results()
    assert r["train_last_date"] < "2026-11-18" <= r["ranking_last_date"]
    assert r["ranking_incidents"] > r["train_incidents"] + r["test_incidents"]
    assert r["ranking_storm_days"] > r["storm_days_used"]


def test_committed_backtest_has_every_storm_and_matches_the_headline():
    from src.data import load_results, load_table
    b = load_table("backtest.csv")
    assert {"storm_date", "k", "drainguard_hit_rate", "drainguard_coverage", "random_hit_rate", "random_coverage",
            "past_reports_hit_rate", "past_reports_coverage", "test_incidents"} <= set(b.columns)
    assert "2026-11-18" in set(b["storm_date"]) and b["storm_date"].nunique() == 7
    assert set(b.groupby("storm_date")["k"].apply(tuple)) == {(25, 50, 100, 250)}
    top = b[(b["storm_date"] == "2026-11-18") & (b["k"] == 25)].iloc[0]
    assert load_results()["hit_rate"] == top["drainguard_hit_rate"]
    assert np.all(b.filter(regex="rate|coverage").to_numpy() <= 1)
