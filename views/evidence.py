"""Evidence: does the prediction actually work? Both metrics, every storm tested, weak results included."""
import streamlit as st

from src.data import PROCESSED, last_updated_text, load_results, load_table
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
           f"from DataSF. Trained on {s['train_incidents']:,} incidents from "
           f"{s['storm_days_used']} storm days (last training day {s['train_last_date']}); "
           f"tested on {s['test_incidents']:,} incidents from Nov 18, 2026.")

st.subheader("Seven storms, not just one")
n = tests["storm_date"].nunique()
st.write(f"We repeated the test on the {n - 1} biggest storm days before Nov 18, 2026, by number of 311 reports. "
         "Each time, the picks used only reports from before that storm.")
k = st.segmented_control("How many drains are picked", sorted(tests["k"].unique()), default=25, required=True, key="ev_k") or 25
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
    f"{s['drains']:,} mapped drains). Ranked by past reports, DrainGuard beat it on hit rate in {zone_hit[0]} of {zone_hit[1]} "
    f"storms and on coverage in {zone_cov[0]} of {zone_cov[1]}. With random drains from the zone, DrainGuard won "
    f"{alone_hit[0]} of {alone_hit[1]} on hit rate and {alone_cov[0]} of {alone_cov[1]} on coverage.\n\n"
    "We treat the ranked version as the main comparison: the map has no ranking of its own, so we give it the same report "
    "history DrainGuard uses. The zone map is from July 2022, so for earlier storms it has the benefit of hindsight.\n\n"
    "Drains ranked only by past reports often sit on the same few corners, so one flooded corner can make most of them a \"hit\" while the rest of "
    "the city goes unchecked. DrainGuard spreads its picks out, which lowers its hit rate and raises its coverage.")

for title, fname in [("Checks", "checks.md"), ("Limits", "limits.md")]:
    st.subheader(title)
    f = PROCESSED / fname
    if f.exists():
        st.markdown(f.read_text())
    elif title == "Checks":
        st.markdown("- Leakage check: no data from Nov 18 or later used in training\n"
                    "- Duplicate reports merged vs. raw\n- Radius 50 / 100 / 150 m\n"
                    "- 40 report texts read by hand\n- Reports per neighborhood vs. risk")
    else:
        st.markdown("- 311 reports are resident reports, not measured floods\n"
                    "- The drain map is incomplete and has no clog or pipe data\n"
                    "- Only seven storms tested, all from 2014 to 2026\n"
                    "- \"Likely to need checking\" is not \"will clog\"; covering a report is not preventing a flood")

st.subheader("Method")
st.markdown("1. 311 flood + clogged-drain reports, storm days only, duplicates merged  \n"
            "2. Storm day = 25+ flood reports citywide; same-day reports within 30 m merged into one incident  \n"
            "3. Only incidents before Nov 18, 2026 are used to pick drains (leakage check in code)  \n"
            "4. Greedy maximum coverage picks drains that cover the most past incidents within 100 m "
            "(guaranteed ≥ 63% of the best possible coverage). Ranks 1-25 Urgent, 26-100 High, 101-250 Watch  \n"
            "5. Tested on Nov 18-19 against random drains and against simply ranking by past report count  \n"
            "*Next: the team's logistic-regression model adds terrain and the city flood zone.*")

st.subheader("Data sources")
st.markdown("- [SF 311 Cases](https://data.sf.gov/resource/vw6y-z8j6.json)\n"
            "- [Stormwater inlets, drains and catch basins](https://data.sf.gov/d/jtgq-b7c5)\n"
            "- [SFPUC 100-Year Storm Flood Risk Zone](https://data.sf.gov/d/jzu3-4yxp)\n"
            "- [NOAA daily rain, SF Downtown](https://www.ncei.noaa.gov/data/global-historical-climatology-network-daily/access/USW00023272.csv)")
