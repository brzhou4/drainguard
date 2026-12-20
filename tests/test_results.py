"""The sentences and averages the app shows must come from the backtest, with both metrics and the weak results."""
import pandas as pd
import pytest

from src import results


@pytest.fixture
def table():
    def row(date, k, dg, rand, past):
        r = {"storm_date": date, "k": k, "test_incidents": 10}
        for name, (h, c) in {"drainguard": dg, "random": rand, "past_reports": past, "flood_zone": past,
                               "flood_zone_random": rand}.items():
            r[f"{name}_hit_rate"], r[f"{name}_coverage"] = h, c
        return r
    return pd.DataFrame([row("2020-01-01", 25, (0.2, 0.10), (0.1, 0.01), (0.9, 0.02)),
                         row("2021-01-01", 25, (0.6, 0.04), (0.1, 0.01), (0.5, 0.03)),
                         row("2021-01-01", 50, (0.0, 0.0), (0.1, 0.01), (0.5, 0.03))])


def test_headline_gives_both_numbers_and_random():
    text = results.headline({"hit_rate": 0.76, "coverage": 0.0666, "random_hit_rate": 0.2185, "random_coverage": 0.0114})
    for part in ("76%", "7%", "22%", "1%", "100 m"):
        assert part in text


def test_average_uses_only_the_chosen_k(table):
    avg = results.averages(table, 25)
    assert avg["drainguard_hit_rate"] == pytest.approx(0.4)
    assert avg["drainguard_coverage"] == pytest.approx(0.07)


def test_worst_storm_is_found_for_each_metric(table):
    assert results.worst(table, 25, "hit_rate")["storm_date"] == "2020-01-01"
    assert results.worst(table, 25, "coverage")["storm_date"] == "2021-01-01"


def test_wins_count_losses_too(table):
    assert results.wins(table, 25, "past_reports", "hit_rate") == (1, 2)
    assert results.wins(table, 25, "past_reports", "coverage") == (2, 2)


def test_display_table_puts_both_metrics_in_one_cell_so_every_method_fits(table):
    shown = results.display_table(table, 25)
    assert shown.shape == (3, 2 + len(results.METHODS))
    assert list(shown["DrainGuard"]) == ["20% / 10.0%", "60% / 4.0%", "40% / 7.0%"]
