# DrainGuard

**Which San Francisco storm drains to check first before the next storm, ranked from past 311 flood reports.**

DrainGuard is an independent student project using San Francisco open data. It is not affiliated with or endorsed by the City and County of San Francisco or SFPUC. Report flooding or clogged drains to SF 311.

Built at Acalanes Data Fest (Nov 21, 2026, BRIDGEGOOD, Oakland).

## The problem

On Nov 18, 2026, record rain flooded the Mission District and other parts of San Francisco, and 311 logged 837 "Sewer / flooding" reports on Nov 18–19. The city has about 25,000 storm drains, and crews can't check them all before a storm.

## The question

Using only data from before a storm, could we have picked the storm drains to check that sat closest to that day's flooding? Did we beat random picks and the city's official 100-Year Storm Flood Risk Map?

**Short answer:** DrainGuard beat random drains on both measures in all seven storms we tested. Against the city's flood map it reached more of the flooding every time, but a simpler method often had a better hit rate. See [Results](#results).

## Data (all public)

| Dataset | Source |
| --- | --- |
| SF 311 Cases (flood + clogged-drain reports) | https://data.sf.gov/resource/vw6y-z8j6.json |
| Stormwater inlets, drains and catch basins (23,907) | https://data.sf.gov/d/jtgq-b7c5 |
| SFPUC 100-Year Storm Flood Risk Zone | https://data.sf.gov/d/jzu3-4yxp |
| NOAA daily rain, SF Downtown (USW00023272) | https://www.ncei.noaa.gov/data/global-historical-climatology-network-daily/access/USW00023272.csv |
| AWS Terrain Tiles (elevation, from USGS 3DEP/NED) | https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png |
| NOAA Atlas 14 precipitation frequency, SF (PFDS) | https://hdsc.nws.noaa.gov/cgi-bin/new/fe_text_mean.csv |
| NWS observations (KSFO, KOAK) + gridpoint rain forecast | https://api.weather.gov/stations/KSFO/observations, https://api.weather.gov/gridpoints/MTR/{x},{y} |
| SF Analysis Neighborhoods (city boundary, names) | https://data.sf.gov/resource/j2bu-swwd.geojson |

Note: the 311 flood label changed in June 2024 (`Sewer Issues` / `Flooding` → `Sewer` / `flooding`).

## Method

1. Take 311 flood and clogged-drain reports. Keep storm days only (25 or more reports citywide) and merge same-day reports within about 30 m into one incident.
2. Keep only incidents from before the test date. The code stops if any later incident gets in.
3. Pick drains by greedy maximum coverage: each pick is the drain within 100 m of the most past incidents that earlier picks don't already cover.
4. Score the picks on past storms against random drains, the drains with the most past reports, and SFPUC's 100-year flood zone.

This is a ranking from past reports, not a trained prediction model. It does not use rain, elevation, pipes or drain condition.

## Results

Each cell is **hit rate / coverage** for 25 drains.

- **Hit rate:** the share of the 25 drains that had a flood or clogged-drain report within 100 m that day.
- **Coverage:** the share of all that day's incidents that were within 100 m of one of the 25 drains.

| Storm | Incidents | DrainGuard | Random drains | Most past reports | City flood zone, ranked by past reports | City flood zone, random drains |
| --- | --- | --- | --- | --- | --- | --- |
| Dec 11, 2014 | 247 | 24% / 2.8% | 9% / 1.0% | 100% / 1.2% | 100% / 0.8% | 20% / 2.0% |
| Jan 17, 2019 | 287 | 36% / 3.8% | 9% / 1.0% | 52% / 1.4% | 0% / 0.0% | 11% / 1.2% |
| Dec 7, 2019 | 355 | 64% / 7.6% | 11% / 0.9% | 48% / 0.6% | 0% / 0.0% | 12% / 1.1% |
| Oct 24, 2021 | 328 | 60% / 6.1% | 9% / 0.9% | 92% / 1.8% | 80% / 0.6% | 19% / 1.6% |
| Dec 31, 2022 | 288 | 56% / 7.3% | 10% / 1.2% | 80% / 3.8% | 92% / 2.8% | 36% / 6.2% |
| Nov 22, 2024 | 346 | 64% / 7.8% | 12% / 1.1% | 100% / 3.2% | 96% / 2.3% | 32% / 3.6% |
| Nov 18, 2026 | 751 | 76% / 6.7% | 22% / 1.1% | 44% / 1.6% | 96% / 2.4% | 57% / 3.8% |
| **Average** | | **54% / 6.0%** | **12% / 1.0%** | **74% / 1.9%** | **66% / 1.3%** | **27% / 2.8%** |

The storms are the six biggest days before Nov 18, 2026 by 311 report count, plus Nov 18. All values, including 50, 100 and 250 drains, are in `data/processed/backtest.csv`.

What this shows:

- DrainGuard's coverage was the highest of every method in all seven storms, but 25 drains still reach only about 3% to 8% of incidents.
- Two simpler methods often had a better hit rate. Ranking all drains by past reports beat DrainGuard in five of seven storms, and ranking only the flood zone's drains also won five of seven (not the same five), including Nov 18, 2026: 96% against 76%. Those methods pick many drains on the same few corners, so one flooded corner counts as many hits.
- DrainGuard's worst storm was Dec 11, 2014: 24% hit rate and 2.8% coverage.

**About the flood-map baseline.** The city's map marks an area but does not rank drains. The main comparison ranks the zone's drains by past reports, so it gets the same history DrainGuard uses. Random drains inside the zone show what the map does alone. Only drains strictly inside the zone count (1,187 of 23,900). The map is from July 2022, so it has hindsight for the earlier storms.

## Rebuild the data and run the backtest

The app reads only the files in `data/processed/`. It downloads no drain or 311 data when it starts.

```bash
python -m src.build_data                  # download fresh data and rebuild every file (about 10 s)
python -m src.build_data --offline        # rebuild from the last download, saved in data/raw/
python -m src.backtest                    # print the backtest for every storm
python -m src.backtest --date 2023-01-10  # test any storm day
```

Commit the new files in `data/processed/` to update the deployed app. The **Refresh data** button on the Command Center does the same rebuild on the server, at most once an hour, but the result is lost when the app restarts. City staff can edit 311 records, so a later download may change the numbers slightly.

## App

A 4-page Streamlit app:
- **Command Center:** urgency list, map, and a summary of the National Weather Service forecast.
- **Volunteer:** share your location (or type an address or tap the map), see the closest priority drain on a map with walking directions, and a link to report sewer problems or flooding to SF 311. No sign-up. Look and report only, never during a storm, and under-18s must bring an adult (the page asks before it gives directions).
- **Evidence:** test results and limits.
- **Flood Calculator:** where would a storm flood SF, given the drains and the hills?
  - Rain from today's weather (NWS observed + forecast), a past storm (NOAA record), or a storm you type in (inches, hours, shape).
  - Map of water depth across the city, the deepest spots by neighborhood, and drains that get overwhelmed.
  - How common the storm is ("about once every 7 years") from NOAA Atlas 14 and the downtown gauge since 1921.
  - Settings: blocked drains (%), share of rain that runs off, and grid size (30 m or 60 m). Details: `docs/flood_calculator.md`.

```bash
pip install -r requirements.txt            # app only
pip install -r requirements-analysis.txt   # + notebook packages
streamlit run app.py --server.address 0.0.0.0
python -m pytest -q                        # tests (fast, no network)
```

### Flood calculator from the command line

```bash
python -m src.flood --list-storms                     # wettest SF days on record
python -m src.flood --date 2026-11-18                 # replay a past storm
python -m src.flood --depth 2.5 --duration 6 --shape burst --png flood.png   # your own storm
python -m src.flood --today                           # today's observed + forecast rain
```

Other flags: `--clog 30` (percent of drain capacity lost), `--runoff 0.85`, `--cell 60`, `--geojson out.geojson`, `--csv hotspots.csv`. Each run takes about 2–4 s.

### Deploy on Streamlit Community Cloud

1. Go to https://share.streamlit.io and sign in with GitHub.
2. Click **Create app**, choose this repo, branch `main`, main file `app.py`.
3. Under **Advanced settings → Secrets**, paste:
   ```toml
   CITY_TOPIC = "<a long random name>"   # optional: turns storm alerts on
   SUPABASE_URL = "<your project URL>"    # optional: keeps volunteer and drain-check data
   SUPABASE_KEY = "<your service_role key>"
   ```
4. Deploy. Without Supabase, drain checks and volunteer data reset when the app restarts, and the Command Center and Volunteer pages say so. To keep them, create the tables with `docs/supabase_schema.sql`.

### Storm alerts are public

Alerts go through [ntfy.sh](https://ntfy.sh). **Anyone who knows a topic's name can read it and post to it**, including fake alerts. So:

- The topic comes only from the `CITY_TOPIC` secret. There is no default, and alerts are off without it.
- Use a long random name, don't share it publicly, and change it if it leaks.
- Never put names, addresses or volunteer locations in an alert.
- A real deployment should use an access-controlled topic or the city's own alert system.

No page sends alerts. Send one by hand with `python -m src.alerts "Title" "Message"`.

### Files `python -m src.build_data` writes to `data/processed/`

| File | Used by |
| --- | --- |
| `drain_scores.csv` (the 250 ranked drains) | Command Center, Volunteer |
| `all_drains.csv` | Command Center map |
| `flood_risk_cells.csv` | not shown in the app yet |
| `nov18_incidents.csv` (Nov 18-19) | Command Center map, Flood Calculator check |
| `flood_zone.geojson` | flood-map baseline, Flood Calculator check |
| `backtest.csv` (every storm and K) | Evidence |
| `results_table.csv` (Nov 18, 2026 only, as percentages) | reading by hand |
| `results.json` (headline numbers and the "last updated" date) | all pages |

## Repo layout

```text
app.py                 # Streamlit entry point
views/                 # Command Center, Volunteer, Evidence, Flood Calculator
src/                   # alerts.py, geo.py, analysis code
src/flood/             # flood calculator: terrain, drains, weather_input, frequency, hydro, calc, render, cli
tests/                 # pytest tests (python -m pytest -q)
notebooks/             # analysis notebook
data/raw/              # downloaded datasets (not committed if large)
data/processed/        # drain_scores.csv etc. built by python -m src.build_data
docs/                  # build plan + app plan, flood_calculator.md, accessibility.md
```

## Limits

- 311 reports come from residents. They are not measured floods, and some neighborhoods report more than others.
- A hit means a report within 100 m. It does not show that the drain was clogged, or that checking it would have prevented flooding.
- Since June 2024, 311 has a separate clogged-drain category, and we count it as a report. Earlier years have flooding reports only, so counts before and after are not fully comparable.
- Seven storms is a small sample, and we use today's drain map for all of them.
- The drain map is incomplete and has no clog or pipe data.
- The ranking uses past reports only, so it misses new problem spots.
- The list in the app learns from every storm in the data, including Nov 18, 2026. The method is the one tested above, but the drains differ, so today's list has no score until the next big storm. The test results always use only data from before each storm.

Flood calculator limits:
- It is a 30 m surface model, not SFPUC's sewer model. The pipe network is not public, so each drain's intake is an estimate by inlet type and the pipes are assumed to carry SFPUC's 5-year, 3-hour design storm (1.24 in, about 10.5 mm/h).
- It does not include tides, sea level, combined-sewer backups, or buildings. Water in low spots is shown as one flat pool, so the deepest numbers (several feet in a few pits) are upper bounds.
- Today's and recent rain comes from the SF Airport gauge (about 18 km south of downtown), because the downtown station does not publish rain through the NWS API. City totals can differ.
