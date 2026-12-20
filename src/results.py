"""Turn the backtest into the numbers and sentences the app shows, so no result is typed in by hand."""
import pandas as pd

METHODS = {"drainguard": "DrainGuard", "random": "Random drains", "past_reports": "Most past reports",
           "flood_zone": "City flood zone, most past reports", "flood_zone_random": "City flood zone, random drains"}
METRICS = {"hit_rate": "hit rate", "coverage": "coverage"}
HIT_MEANING = "the share of the drains we picked that had a flood or clogged-drain report within 100 m that day"
COVERAGE_MEANING = "the share of all that day's reports that were within 100 m of a drain we picked"


def headline(r):
    """Both metrics in one sentence, from results.json."""
    return (f"On Nov 18, 2026, {r['hit_rate']:.0%} of our top 25 drains were within 100 m of a flood report; together "
            f"they covered {r['coverage']:.0%} of all flood incidents "
            f"(random drains: {r['random_hit_rate']:.0%} and {r['random_coverage']:.0%}).")


def averages(table, k):
    """Mean over storms (each storm counts once) for every method and metric."""
    rows = table[table["k"] == k]
    return rows[[f"{m}_{x}" for m in METHODS for x in METRICS]].mean()


def worst(table, k, metric):
    """DrainGuard's worst storm for one metric."""
    rows = table[table["k"] == k]
    return rows.loc[rows[f"drainguard_{metric}"].idxmin()]


def wins(table, k, other, metric):
    """(storms where DrainGuard beat the other method, storms tested)."""
    rows = table[table["k"] == k]
    return int((rows[f"drainguard_{metric}"] > rows[f"{other}_{metric}"]).sum()), len(rows)


def day(date):
    d = pd.Timestamp(date)
    return f"{d:%b} {d.day}, {d.year}"


def display_table(table, k):
    """One row per storm plus the average, as text percentages."""
    rows = table[table["k"] == k]
    out = pd.DataFrame({"Storm": [day(d) for d in rows["storm_date"]] + [f"Average of {len(rows)} storms"],
                        "Incidents that day": [f"{n:,}" for n in rows["test_incidents"]] + [""]})
    avg = averages(table, k)
    for m, name in METHODS.items():
        for x, label in METRICS.items():
            digits = 0 if x == "hit_rate" else 1
            out[f"{name}: {label}"] = [f"{100 * v:.{digits}f}%" for v in [*rows[f"{m}_{x}"], avg[f"{m}_{x}"]]]
    return out
