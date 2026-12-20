"""Command Center: the city crew lead's view (laptop)."""
import streamlit as st
from streamlit_folium import st_folium

from src.build_data import RefreshBusy, refresh
from src.data import (DONE_STATUSES, STATUSES, TIERS, all_drains, check_cutoff, check_ttl_days, drains_with_status,
                      last_updated_text, load_results, load_table, load_volunteers, log_status, neighborhoods_geojson,
                      round_start, sf311_report_url, visible_on_maps)
from src.results import COVERAGE_MEANING, HIT_MEANING, day
from src.store import backend
from src.maps import BASEMAPS, drain_map
from src.weather import current_storm

drains = drains_with_status()

# Map-first layout (inspired by electionmapsf.com): city-wide numbers on the left, the map in the middle with
# the storm alert on top of it, and the drain list on the right.
st.markdown("""<style>
.block-container{padding:3.2rem clamp(1rem,2.5vw,3rem) 2rem;max-width:100%}
[data-testid] [data-testid="stMarkdownContainer"] .dg-panel-title,
[data-testid] [data-testid="stMarkdownContainer"] .dg-alert-head{font-family:'Roboto Slab',serif!important}
[data-testid] [data-testid="stMarkdownContainer"] .dg-brand{font-size:24px!important;overflow-wrap:normal!important;font-weight:700!important;margin-bottom:2px!important}
.dg-panel-title{font-weight:600;font-size:22px;margin:0 0 2px}
.dg-big{font-size:40px!important;font-weight:600;line-height:1.1!important;margin:2px 0 8px!important}
.dg-label{font-size:14px!important;font-weight:600;margin:14px 0 0!important;color:#EDEDED}
.dg-muted{font-size:13px!important;color:#A1A1AA;margin:2px 0!important;line-height:1.5}
.dg-lede{font-size:17px!important;font-weight:600;line-height:1.4!important;margin:4px 0 8px!important;color:#EDEDED}
ol.dg-steps{margin:4px 0 0 0!important;padding-left:20px!important}
ol.dg-steps li{font-size:13px!important;color:#A1A1AA;line-height:1.5!important;margin:0 0 4px!important}
ol.dg-steps b{color:#EDEDED}
.dg-safety{font-size:13px!important;color:#FDE68A;background:#2A2410;border:1px solid #5C4A12;border-radius:8px;padding:8px 10px;margin:12px 0!important}
.dg-muted b{color:#EDEDED}
.dg-kpis{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:8px 0}
.dg-kpis div{display:flex;flex-direction:column;background:#1A1A1D;border:1px solid #2E2E33;border-radius:12px;padding:8px 12px;font-size:13px;color:#A1A1AA}
.dg-kpis b{color:#EDEDED}
.dg-kpis .dg-big{font-size:32px!important;color:#EDEDED;margin:0!important}
.dg-now{background:#1A1A1D;border:1px solid #2E2E33;border-radius:12px;padding:12px 14px;margin:4px 0 10px}
.dg-row{display:flex;justify-content:space-between;gap:8px;font-size:13px;color:#A1A1AA;margin:4px 0}
.dg-row b{color:#EDEDED;font-size:15px;white-space:nowrap}
.dg-bar{height:10px;border-radius:5px;background:#2E2E33;overflow:hidden;margin:4px 0 6px}
.dg-bar span{display:block;height:100%;background:#4EA1F3;border-radius:5px}
</style>""", unsafe_allow_html=True)

if backend() != "supabase":
    st.info("**Demo only.** Drain checks and volunteer data on this site are not saved. They reset when the app restarts.",
            icon=":material/info:")

# ---------- Storm alert (sits on top of the map) ----------
LINE_LABEL = {  # outline + label color on a dark card (each label color is 4.5:1 or better on #1A1A1D)
    "storm": ("#A78BFA", "STORM LIKELY"),
    "watch": ("#FB923C", "RAIN WATCH"),
    "clear": ("#4ADE80", "NO STORM FORECAST"),
    "unknown": ("#A1A1AA", "FORECAST"),
    "loading": ("#A1A1AA", "FORECAST"),
}
unchecked = int(((drains["tier"] == "Urgent") & ~drains["status"].isin(DONE_STATUSES)).sum())
waiting = current_storm()["level"] == "loading"


@st.fragment(run_every=2 if waiting else None)  # the page never waits for the forecast; this box fills in later
def storm_alert():
    storm = current_storm()  # NWS forecast (STORM_OVERRIDE can force it for demos)
    if waiting and storm["level"] != "loading":
        st.rerun()  # full rerun once, which also stops the 2-second polling
    line, label = LINE_LABEL[storm["level"]]
    action = (f"{unchecked} Urgent drains still need checking before the rain." if storm["level"] in ("storm", "watch")
              else f"{unchecked} Urgent drains not yet checked.")
    st.markdown(f"""<div role="status" style="background:#1A1A1D;color:#FFFFFF;border:2px solid {line};border-radius:12px;padding:12px 16px;margin:0 0 10px">
  <div style="display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 12px">
    <span style="font-size:12px;font-weight:700;letter-spacing:.12em;color:{line}">{label}</span>
    <span class="dg-alert-head" style="font-size:21px;font-weight:600">{storm['headline']}</span>
    <span style="font-size:15px;font-weight:600">{action}</span>
  </div>
  <details style="margin-top:4px;font-size:13px;color:#A1A1AA"><summary style="cursor:pointer">Forecast details</summary>
  {storm['detail']}<br>DrainGuard's summary of the National Weather Service forecast, updated every 30 min. This is not an official alert.</details>
</div>""", unsafe_allow_html=True)


# ---------- Shared numbers ----------
urgent = drains[drains["tier"] == "Urgent"]
checked_urgent = int(urgent["status"].isin(DONE_STATUSES).sum())
summary = load_results()

stats_col, center_col, list_col = st.columns([1.0, 2.75, 1.3], gap="medium")

# ---------- Right: filters + urgency list (like the race list) ----------
with list_col:
    st.markdown('<p class="dg-panel-title" role="heading" aria-level="2">Drains to check</p>', unsafe_allow_html=True)
    st.markdown('<p class="dg-muted">Ranked to cover the most past flood spots</p>', unsafe_allow_html=True)
    tier_pick = st.pills("Tier", TIERS, selection_mode="multi", default=["Urgent", "High"], key="f_tier")
    hoods = ["All neighborhoods"] + sorted(drains["neighborhood"].dropna().unique())
    hood_pick = st.selectbox("Neighborhood", hoods, key="f_hood")
    status_pick = st.pills("Status", STATUSES, selection_mode="multi", default=STATUSES, key="f_status")

    view = drains[drains["tier"].isin(tier_pick or TIERS)]
    if hood_pick != "All neighborhoods":
        view = view[view["neighborhood"] == hood_pick]
    view = view[view["status"].isin(status_pick or STATUSES)].reset_index(drop=True)
    filter_key = f"{sorted(tier_pick or TIERS)}|{hood_pick}|{sorted(status_pick or STATUSES)}"

    selected = None
    if view.empty:
        st.write("No drains match these filters. Turn a filter back on to see more.")
    else:
        st.caption(f"{len(view)} drains. This list is the text version of the map. Select a row to zoom in and see its location.")
        event = st.dataframe(
            view[["rank", "tier", "neighborhood", "status"]],
            hide_index=True, use_container_width=True, height=420,
            on_select="rerun", selection_mode="single-row",
            key=f"drain_table-{hash(filter_key)}",  # new filters = fresh table, no stale selection
            column_config={
                "rank": st.column_config.NumberColumn("#", width="small"),
                "tier": st.column_config.TextColumn("Tier", width="small"),
                "neighborhood": "Neighborhood", "status": "Status",
            },
        )
        rows = event.selection.rows if event and event.selection else []
        if rows and rows[0] < len(view):
            selected = view.iloc[rows[0]]

    # ---------- Selected drain: details + check buttons ----------
    if selected is not None:
        with st.container(border=True):
            st.markdown(f"**#{int(selected['rank'])} {selected['tier'].upper()} · {selected['neighborhood']}**  \n"
                        f"`{selected['asset_id']}` · Status: **{selected['status']}**  \n"
                        f"Location: {selected['lat']:.5f}, {selected['lon']:.5f}")
            st.write(selected["reason"])
            st.link_button("Open in Maps", f"https://www.google.com/maps?q={selected['lat']},{selected['lon']}",
                           icon=":material/directions:", use_container_width=True)
            for label, status, icon in [("Clear", "Checked - clear", ":material/check_circle:"),
                                        ("Blocked", "Blocked", ":material/block:"),
                                        ("Can't reach", "Couldn't reach", ":material/do_not_disturb_on:")]:
                if st.button(label, key=f"cc-{status}-{selected['asset_id']}", icon=icon, use_container_width=True):
                    log_status(selected["asset_id"], status, "City crew")
                    st.toast(f"Marked {selected['asset_id']} as {status}.", icon=":material/check_circle:")
                    st.rerun()
            if selected["status"] == "Blocked":  # the app never files a 311 report itself
                st.caption("DrainGuard does not send this to the city. Report it to SF 311, then confirm here.")
                st.link_button("Open the SF 311 form", sf311_report_url(selected), icon=":material/open_in_new:",
                               use_container_width=True)
                if st.button("I reported it to 311", key=f"cc-311-{selected['asset_id']}", icon=":material/task_alt:",
                             use_container_width=True):
                    log_status(selected["asset_id"], "Blocked - reported to 311", "City crew")
                    st.rerun()
            if st.button("Reset to Not checked", key=f"cc-reset-{selected['asset_id']}", use_container_width=True):
                log_status(selected["asset_id"], "Not checked", "City crew")
                st.rerun()

# ---------- Center: storm alert on top of the map (the main feature) ----------
with center_col:
    storm_alert()
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        basemap = st.segmented_control(
            "Map style", list(BASEMAPS), default="Dark", key="basemap", label_visibility="collapsed",
            help="Topographic and terrain views show hills and low spots: water flows downhill to the low drains.") or "Dark"
        if st.button("Redraw map", icon=":material/refresh:", help="Reload statuses and redraw the map"):
            st.rerun()
    with st.container(horizontal=True, gap="medium"):
        show_hoods = st.toggle("Neighborhoods", value=True, help="Neighborhood names and outlines; hover to highlight an area")
        show_all = st.toggle("Other drains", value=False, help="Show every other mapped drain (not ranked) as small gray dots")
        show_heat = st.toggle("Risk heatmap", value=False)
        show_nov18 = st.toggle("Nov 18-19 reports", value=False, help="311 flood and clogged-drain reports from both days")
    show_zone = False  # SFPUC 100-year flood zone layer: not wired up yet
    if selected is not None:
        center, zoom, focus = (selected["lat"], selected["lon"]), 17, selected["asset_id"]
    elif hood_pick != "All neighborhoods" and len(view):
        center, zoom, focus = (float(view["lat"].mean()), float(view["lon"].mean())), 14, None
    else:
        center, zoom, focus = None, 12, None
    st_folium(drain_map(visible_on_maps(view), show_heat, show_zone, show_nov18,
                        center=center, zoom=zoom, focus=focus,
                        all_drains=all_drains() if show_all else None, basemap=basemap,
                        hoods=neighborhoods_geojson() if show_hoods else None, height="680px"),
              key="main-map", height=690, use_container_width=True, returned_objects=[])
    if show_nov18:
        with st.expander("Nov 18-19 reports by neighborhood (text version)"):
            counts = load_table("nov18_incidents.csv")["neighborhood"].value_counts()
            st.dataframe(counts.rename_axis("Neighborhood").reset_index(name="Incidents"), hide_index=True,
                         use_container_width=True)
    if selected is not None:
        st.caption(f"Zoomed to drain #{int(selected['rank'])} ({selected['neighborhood']}). "
                   "Deselect the row to see the whole city.")

# ---------- Left: what DrainGuard is (intro), then the live numbers ----------
with stats_col:
    n_drains = f"{summary['drains']:,}"
    st.markdown(f"""<p class="dg-panel-title dg-brand" role="heading" aria-level="1">DrainGuard</p>
<p class="dg-lede">Before a storm, DrainGuard shows San Francisco which storm drains to check first.</p>
<p class="dg-muted">The city has {n_drains} storm drains and crews can only check a few before the rain.
We pick the {len(drains)} that together sit closest to the most past flooding, using years of 311 reports and the city's drain map.</p>
<p class="dg-label">How it works</p>
<ol class="dg-steps">
<li><b>Rank.</b> Drains near spots that flooded in past storms rise to the top.</li>
<li><b>Check.</b> Crews and volunteers visit the closest Urgent drains and tap Clear, Blocked or Can't reach.</li>
<li><b>Report.</b> Report blocked drains to SF 311 so the city can clear them before the rain. DrainGuard does not send reports for you.</li>
</ol>
<p class="dg-label">Does it work?</p>
<p class="dg-muted">We picked 25 drains using only data from before the Nov 18, 2026 storm, then checked them against that day's reports.
Today's list also learns from that storm and later ones, so it is newer than the list we tested.</p>
<div class="dg-kpis">
<div><span class="dg-big">{summary['hit_rate']:.0%}</span><b>Hit rate</b><span>random drains: {summary['random_hit_rate']:.0%}</span></div>
<div><span class="dg-big">{summary['coverage']:.0%}</span><b>Coverage</b><span>random drains: {summary['random_coverage']:.0%}</span></div>
</div>
<p class="dg-muted"><b>Hit rate</b> is {HIT_MEANING}. <b>Coverage</b> is {COVERAGE_MEANING}.
Most reports are far from any 25 drains, so coverage stays low. Results for seven storms, including weak ones, are on the Evidence page.</p>
<p class="dg-safety">Look and report only. Never clear a drain during a storm or step into pooled water.</p>""",
                unsafe_allow_html=True)

    pct = checked_urgent / len(urgent) if len(urgent) else 0
    st.markdown(f"""<div class="dg-now">
<p class="dg-label" style="margin-top:0!important">Right now</p>
<div class="dg-row"><span>Urgent drains checked</span><b>{checked_urgent} of {len(urgent)}</b></div>
<div class="dg-bar" role="progressbar" aria-label="Urgent drains checked" aria-valuenow="{pct * 100:.0f}" aria-valuemin="0" aria-valuemax="100"><span style="width:{pct * 100:.1f}%"></span></div>
<div class="dg-row"><span>All drains checked</span><b>{int(drains["status"].isin(DONE_STATUSES).sum())} of {len(drains)}</b></div>
<div class="dg-row"><span>Volunteers</span><b>{len(load_volunteers())}</b></div>
</div>""", unsafe_allow_html=True)
    st.download_button("Crew route sheet (CSV)", view.to_csv(index=False).encode(),
                       "drainguard_route_sheet.csv", "text/csv", icon=":material/download:", use_container_width=True)
    with st.expander("About this data", icon=":material/info:"):
        st.caption(f"Ranked from real SF data: {summary['reports_downloaded']:,} flood reports, {summary['drains']:,} drains, "
                   f"{summary['ranking_storm_days']} storm days through {day(summary['ranking_last_date'])}. {last_updated_text()}.")
        if st.button("Refresh data", icon=":material/cloud_download:", use_container_width=True,
                     help="Download the latest 311 reports and drains from DataSF and rebuild the ranking. "
                          "Lasts until the app restarts; run python -m src.build_data and commit to keep it."):
            try:
                with st.spinner("Downloading from DataSF and re-ranking..."):
                    refresh()
                st.rerun()
            except RefreshBusy as e:
                st.info(str(e))
            except Exception as e:
                st.error(f"Refresh failed, so the saved data is still in use. ({type(e).__name__})")
        rs = round_start()
        st.caption(f"Checks count for {check_ttl_days()} days"
                   + (f" or since the round started {rs:%b %d %H:%M}" if rs is not None else "")
                   + f". Counting from {check_cutoff():%b %d %H:%M}. Saved to: "
                   + ("Supabase" if backend() == "supabase" else "local files (reset on restart)") + ". "
                   + "Statuses come from this app's buttons; the city does not publish drain-cleaning records. "
                   + "Drains a volunteer is walking to are hidden from the map until they report or time runs out.")
