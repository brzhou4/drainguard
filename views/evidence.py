"""Evidence: does the prediction actually work? Both metrics, every storm tested, weak results included."""
import streamlit as st

from src.data import last_updated_text, load_results, load_table
from src.results import COVERAGE_MEANING, HIT_MEANING, averages, day, display_table, wins, worst

s = load_results()
tests = load_table("backtest.csv")

st.title("Does it work?")
st.write(s["headline"])
h, c = st.columns(2)
for col, name, key, meaning in [(h, "Hit rate, top 25 drains", "hit_rate", HIT_MEANING),
                                (c, "Coverage, top 25 drains", "coverage", COVERAGE_MEANING)]:
    with col.container(border=True):
        st.metric(name, f"{s[key]:.0%}")
        st.markdown(f"Random drains: **{s['random_' + key]:.0%}**  \nThis is {meaning}.")
st.caption(f"{last_updated_text()}. {s['reports_downloaded']:,} flood / clogged-drain reports and {s['drains']:,} drains "
           f"from DataSF. This test trained on {s['train_incidents']:,} incidents from "
           f"{s['storm_days_used']} storm days (last training day {s['train_last_date']}); "
           f"tested on {s['test_incidents']:,} incidents from Nov 18, 2026.")

st.subheader("Seven storms, not just one")
n = tests["storm_date"].nunique()
st.write(f"We repeated the test on the {n - 1} biggest storm days before Nov 18, 2026, by number of 311 reports. "
         "Each time, the picks used only reports from before that storm.")
k = st.segmented_control("How many drains are picked", sorted(tests["k"].unique()), default=25, required=True, key="ev_k") or 25
st.write("Each cell shows **hit rate / coverage**. \"City flood zone, ranked\" means the zone's drains with the most past reports.")
st.dataframe(display_table(tests, k), hide_index=True, use_container_width=True)

avg, low_hit, low_cov = averages(tests, k), worst(tests, k, "hit_rate"), worst(tests, k, "coverage")
st.markdown(
    f"- **Average storm, top {k}:** hit rate {avg['drainguard_hit_rate']:.0%}, coverage {avg['drainguard_coverage']:.1%} "
    f"(random drains: {avg['random_hit_rate']:.0%} and {avg['random_coverage']:.1%}).\n"
    f"- **Worst storm for hit rate:** {day(low_hit['storm_date'])}, {low_hit['drainguard_hit_rate']:.0%}.\n"
    f"- **Worst storm for coverage:** {day(low_cov['storm_date'])}, {low_cov['drainguard_coverage']:.1%}.")

st.subheader("Where simpler methods do better")
hit_w, cov_w, zone_hit, zone_cov, alone_hit, alone_cov = (
    wins(tests, k, m, x) for m in ("past_reports", "flood_zone", "flood_zone_random") for x in ("hit_rate", "coverage"))
st.markdown(
    f"**Most past reports** picks the {k} drains with the most past incidents within 100 m. DrainGuard beat it on hit rate "
    f"in {hit_w[0]} of {hit_w[1]} storms, and on coverage in {cov_w[0]} of {cov_w[1]}.\n\n"
    f"**City flood zone** picks only drains inside SFPUC's 100-Year Storm Flood Risk Zone ({s['drains_in_flood_zone']:,} of "
    f"{s['drains']:,} mapped drains). When those drains are ranked by past reports, DrainGuard beat them on hit rate in {zone_hit[0]} of {zone_hit[1]} "
    f"storms and on coverage in {zone_cov[0]} of {zone_cov[1]}. Against random drains from the zone, DrainGuard won "
    f"{alone_hit[0]} of {alone_hit[1]} on hit rate and {alone_cov[0]} of {alone_cov[1]} on coverage.\n\n"
    "We treat the ranked version as the main comparison: the map has no ranking of its own, so we give it the same report "
    "history DrainGuard uses. The zone map is from July 2022, so for earlier storms it has the benefit of hindsight.\n\n"
    "Drains ranked only by past reports often sit on the same few corners, so one flooded corner can make most of them a \"hit\" while the rest of "
    "the city goes unchecked. DrainGuard spreads its picks out, which lowers its hit rate and raises its coverage.")

st.subheader("Method")
st.markdown(
    "1. Take 311 flood and clogged-drain reports. Keep storm days only (25 or more reports citywide) and merge same-day "
    "reports within about 30 m into one incident.\n"
    "2. Keep only incidents from before the test date. The code stops if any later incident gets in.\n"
    "3. Pick drains by **greedy maximum coverage**: each pick is the drain within 100 m of the most past incidents that "
    "earlier picks don't already cover. Ranks 1-25 are Urgent, 26-100 High, 101-250 Watch.\n"
    "4. Score the picks on the test date against random drains, the drains with the most past reports, and SFPUC's "
    "100-year flood zone.\n\n"
    "This is a ranking from past reports, not a trained prediction model. It does not use rain, elevation, pipes or drain "
    "condition.\n\n"
    f"**Today's list also learns from Nov 18, 2026 and later storms** ({s['ranking_incidents']:,} incidents from "
    f"{s['ranking_storm_days']} storm days, through {day(s['ranking_last_date'])}). The method is the one tested above, but the "
    "drains are not the same, so today's list has no score until the next big storm.")

st.subheader("Limits")
st.markdown(
    "- 311 reports come from residents. They are not measured floods, and some neighborhoods report more than others.\n"
    "- A \"hit\" means a report within 100 m. It does not show that the drain was clogged or that checking it would have "
    "prevented the flooding.\n"
    "- Since June 2024, 311 has a separate clogged-drain category, and we count it. Earlier years have flooding reports only, "
    "so counts before and after are not fully comparable.\n"
    f"- Only {n} storms were tested, and we use today's drain map for all of them.\n"
    "- The drain map is incomplete and has no clog or pipe data.\n"
    "- It can only find places that were reported before. New problem spots are missed.")

st.subheader("Data sources")
st.markdown("- [SF 311 Cases](https://data.sf.gov/resource/vw6y-z8j6.json)\n"
            "- [Stormwater inlets, drains and catch basins](https://data.sf.gov/d/jtgq-b7c5)\n"
            "- [SFPUC 100-Year Storm Flood Risk Zone](https://data.sf.gov/d/jzu3-4yxp)\n"
            "- [NOAA daily rain, SF Downtown](https://www.ncei.noaa.gov/data/global-historical-climatology-network-daily/access/USW00023272.csv)")
