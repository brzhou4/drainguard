"""Folium map builders."""
import json

import folium
from branca.element import MacroElement
from jinja2 import Template
from folium.plugins import HeatMap

from src.data import CHECKED_COLOR, DONE_STATUSES, OTHER_DRAIN_COLOR, PROCESSED, TIER_COLORS

SF_CENTER = (37.758, -122.44)

FONT_LINK = ('<link rel="preconnect" href="https://fonts.googleapis.com">'
             '<link href="https://fonts.googleapis.com/css2?family=Roboto+Flex:wght@400;500;600;700&family=Roboto+Slab:wght@500;600;700&display=swap" '
             'rel="stylesheet">')
# Remove Leaflet's default white tooltip box + arrow so only our dark card shows.
TOOLTIP_RESET = ("<style>.leaflet-tooltip{background:transparent!important;border:none!important;"
                 "box-shadow:none!important;padding:0!important;}"
                 ".leaflet-tooltip:before,.leaflet-tooltip-top:before,.leaflet-tooltip-bottom:before,"
                 ".leaflet-tooltip-left:before,.leaflet-tooltip-right:before{display:none!important;}"
                 ".nhood-label{pointer-events:none!important;background:none!important;border:none!important;}"
                 ".hide-labels .nhood-label{display:none!important;}"
                 # Night mode (like Google Maps' dark mode): invert the street map and turn hues back, so water,
                 # parks and roads keep their colors but dark, and the drains stay the brightest thing on it.
                 ".dg-night{filter:invert(1) hue-rotate(180deg) brightness(.9) contrast(.88) saturate(.55);}"
                 ".leaflet-container{font-family:'Roboto Flex',sans-serif!important;background:#0E0E10!important}"
                 ".leaflet-control-attribution{background:rgba(14,14,16,.75)!important;color:#A1A1AA!important}"
                 ".leaflet-control-attribution a{color:#C4B5FD!important}</style>")
TIP_CSS = ("background-color:#FFFFFF;color:#1B1F24;font-family:'Roboto Flex',sans-serif;font-size:13px;"
           "border:1px solid #E3E6EB;border-radius:10px;padding:9px 12px;box-shadow:0 6px 20px rgba(16,24,40,.14);")

# Flood risk % (share of past storm days with flooding in a ~250 m square). Water blues, darker = higher.
RISK_BINS = [(0.0001, "#C6E6F5"), (2, "#7CC4E8"), (5, "#3A9AD9"), (10, "#1F66B8"), (20, "#0B3A7E")]


class _MapScript(MacroElement):
    _template = Template("""
        {% macro script(this, kwargs) %}
        (function(){
          var map = {{ this._parent.get_name() }};
          if (!document.getElementById('dg-style')) {
            var st = document.createElement('style'); st.id = 'dg-style';
            st.innerHTML = ".leaflet-tooltip{background:transparent!important;border:none!important;box-shadow:none!important;padding:0!important;}"
              + ".leaflet-tooltip:before{display:none!important;}"
              + ".nhood-label{pointer-events:none!important;background:none!important;border:none!important;}"
              + ".hide-labels .nhood-label{display:none!important;}";
            document.head.appendChild(st);
            var f = document.createElement('link'); f.rel = 'stylesheet';
            f.href = 'https://fonts.googleapis.com/css2?family=Roboto+Flex:wght@400;500;600;700&family=Roboto+Slab:wght@500;600;700&display=swap';
            document.head.appendChild(f);
          }
          function lbl(){ map.getContainer().classList.toggle('hide-labels', map.getZoom() < 14); }
          map.on('zoomend', lbl); lbl();
          function frame(){
            {% if this.view %}map.setView({{ this.view[0] }}, {{ this.view[1] }});
            {% else %}map.fitBounds([[37.708, -122.515], [37.812, -122.357]]);{% endif %}
          }
          [200, 800].forEach(function(t){ setTimeout(function(){ map.invalidateSize(); frame(); lbl(); }, t); });
        })();
        {% endmacro %}
    """)


def risk_color(pct):
    color = None
    for lo, c in RISK_BINS:
        if pct >= lo:
            color = c
    return color


def _swatch(c):
    return f'<span style="display:inline-block;width:10px;height:10px;border-radius:2px;background:{c};margin-right:6px"></span>'

# Free basemaps (no API key). USGS = official US Geological Survey National Map tiles.
BASEMAPS = {
    # Night mode: OpenStreetMap streets restyled dark with a CSS filter (see .dg-night). Free, no key.
    "Dark": dict(class_name="dg-night", tiles="https://tile.openstreetmap.org/{z}/{x}/{y}.png",
                 attr="&copy; OpenStreetMap contributors", max_native_zoom=19),
    "Streets": dict(tiles="https://tile.openstreetmap.org/{z}/{x}/{y}.png",
                    attr="&copy; OpenStreetMap contributors", max_native_zoom=19),
    "Topographic (USGS)": dict(tiles="https://basemap.nationalmap.gov/arcgis/rest/services/USGSTopo/MapServer/tile/{z}/{y}/{x}",
                               attr="USGS The National Map", max_native_zoom=16),
    "Contour lines": dict(tiles="https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png",
                          attr="Map data &copy; OpenStreetMap contributors, SRTM | Style &copy; OpenTopoMap (CC-BY-SA)",
                          max_native_zoom=17),
    "Terrain shading (USGS)": dict(tiles="https://basemap.nationalmap.gov/arcgis/rest/services/USGSShadedReliefOnly/MapServer/tile/{z}/{y}/{x}",
                                   attr="USGS The National Map: shaded relief from 3DEP elevation", max_native_zoom=16),
    "Satellite": dict(tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
                      attr="Tiles &copy; Esri, Maxar, Earthstar Geographics", max_native_zoom=19),
}


def add_basemap(m, basemap):
    """Tile layer for a BASEMAPS entry ('Dark' = night-mode streets)."""
    b = BASEMAPS.get(basemap, BASEMAPS["Dark"])
    extra = {"class_name": b["class_name"]} if "class_name" in b else {}
    folium.TileLayer(tiles=b["tiles"], attr=b["attr"], name=basemap, max_zoom=19,
                     max_native_zoom=b["max_native_zoom"], **extra).add_to(m)


def ink(basemap):
    """Color for outlines, paths and report dots: light on the dark map, navy on the light ones."""
    return "#7DD3FC" if basemap == "Dark" else "#1F3A5F"


def legend_html(dark=False):
    items = "".join(
        f'<div><span style="display:inline-block;width:12px;height:12px;border-radius:50%;'
        f'background:{c};margin-right:6px"></span>{t.upper()}</div>'
        for t, c in TIER_COLORS.items()
    )
    items += (f'<div><span style="display:inline-block;width:12px;height:12px;border-radius:50%;'
              f'border:3px solid {CHECKED_COLOR};box-sizing:border-box;margin-right:6px"></span>CHECKED (RING)</div>'
              f'<div><span style="display:inline-block;width:6px;height:6px;border-radius:50%;'
              f'background:{OTHER_DRAIN_COLOR};margin:0 9px 2px 3px"></span>OTHER DRAINS</div>')
    bg, fg, line = ('#1A1A1D', '#EDEDED', '#2E2E33') if dark else ('white', '#1B1F24', '#ccc')
    return (f'<div style="position:fixed;bottom:24px;left:24px;z-index:9999;background:{bg};color:{fg};'
            f'padding:8px 10px;border:1px solid {line};border-radius:8px;font:12px Roboto Flex,sans-serif">'
            f'{items}</div>')


def drain_map(drains, show_heat=True, show_zone=False, show_nov18=False, center=None, zoom=12, you=None,
              radius_m=None, focus=None, all_drains=None, basemap="Dark", cells=None, hoods=None,
              stops=None, height="540px"):
    """stops: optional DataFrame with lat, lon, stop (walking order) drawn as numbered pins + a path from `you`."""
    line = ink(basemap)
    # Canvas only when drawing 24k gray dots; SVG otherwise (more reliable inside Streamlit).
    m = folium.Map(location=center or SF_CENTER, zoom_start=zoom, tiles=None,
                   prefer_canvas=all_drains is not None and len(all_drains) > 0, max_zoom=19,
                   width="100%", height=height)
    m.get_root().header.add_child(folium.Element(FONT_LINK + TOOLTIP_RESET))
    add_basemap(m, basemap)
    if basemap == "Terrain shading (USGS)":  # add street labels on top of the shading
        folium.TileLayer(tiles=BASEMAPS["Streets"]["tiles"], attr=BASEMAPS["Streets"]["attr"],
                         name="Streets", opacity=0.35, max_zoom=19, max_native_zoom=19).add_to(m)

    # Flood risk % squares with an election-map style hover card.
    if cells is not None and len(cells):
        avg = float(cells["city_avg"].iloc[0])
        feats = []
        for r in cells.itertuples():
            c = risk_color(r.pct)
            if c is None:
                continue
            diff = r.pct - avg
            tip = (f'<div style="opacity:.75;font-size:12px">{r.neighborhood}</div>'
                   f'<div style="font-size:14px">{_swatch(c)}Flood risk: <b>{r.pct:.0f}%</b> '
                   f'<span style="opacity:.75">({diff:+.0f} vs city)</span></div>'
                   f'<div style="opacity:.75;font-size:12px">Flooded on {int(r.flood_days)} of {int(r.n_days)} past storm days'
                   + (f' · {int(r.ranked)} priority drain{"s" if r.ranked != 1 else ""}' if r.ranked else '') + '</div>')
            feats.append({"type": "Feature", "properties": {"tip": tip, "color": c},
                          "geometry": {"type": "Polygon", "coordinates": [[
                              [r.lon0, r.lat0], [r.lon1, r.lat0], [r.lon1, r.lat1], [r.lon0, r.lat1], [r.lon0, r.lat0]]]}})
        folium.GeoJson(
            {"type": "FeatureCollection", "features": feats}, name="Flood risk %",
            style_function=lambda f: {"fillColor": f["properties"]["color"], "color": f["properties"]["color"],
                                      "weight": 0.5, "fillOpacity": 0.62},
            highlight_function=lambda f: {"weight": 2, "color": "#FFFFFF", "dashArray": "4 3", "fillOpacity": 0.85},
            tooltip=folium.GeoJsonTooltip(fields=["tip"], labels=False, sticky=True, style=TIP_CSS),
        ).add_to(m)

    # Neighborhood outlines: hover highlights the area and shows its name.
    labels = []
    if hoods and hoods.get("features"):
        counts = drains.groupby("neighborhood")["tier"].value_counts().unstack(fill_value=0) if len(drains) else None
        feats = []
        for f in hoods["features"]:
            name = (f.get("properties") or {}).get("nhood", "")
            n_u = int(counts.loc[name].get("Urgent", 0)) if counts is not None and name in counts.index else 0
            n_all = int(counts.loc[name].sum()) if counts is not None and name in counts.index else 0
            tip = (f'<div style="font-size:15px;font-weight:700">{name}</div>'
                   f'<div style="opacity:.75;font-size:12px">{n_all} priority drain{"s" if n_all != 1 else ""} shown'
                   + (f' · {n_u} urgent' if n_u else '') + '</div>')
            feats.append({"type": "Feature", "properties": {"tip": tip}, "geometry": f["geometry"]})
            # label position: average of the largest ring's points
            geom = f["geometry"]
            polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
            ring = max((p[0] for p in polys), key=len)
            labels.append((name, sum(pt[1] for pt in ring) / len(ring), sum(pt[0] for pt in ring) / len(ring)))
        folium.GeoJson(
            {"type": "FeatureCollection", "features": feats}, name="Neighborhoods",
            style_function=lambda f: {"fillColor": line, "fillOpacity": 0, "color": line,
                                      "weight": 1, "opacity": 0.45},
            highlight_function=lambda f: {"weight": 3, "color": line, "dashArray": "6 4",
                                          "fillOpacity": 0.10, "opacity": 1},
            tooltip=folium.GeoJsonTooltip(fields=["tip"], labels=False, sticky=True, style=TIP_CSS),
        ).add_to(m)

    # Every mapped drain as a small gray dot (one compact GeoJSON layer so 24k points stay fast).
    if all_drains is not None and len(all_drains):
        feats = [{"type": "Feature", "properties": {},
                  "geometry": {"type": "Point", "coordinates": [round(lo, 5), round(la, 5)]}}
                 for la, lo in zip(all_drains["lat"], all_drains["lon"])]
        folium.GeoJson({"type": "FeatureCollection", "features": feats}, name="All drains",
                       marker=folium.CircleMarker(radius=2, weight=0, fill=True,
                                                  fill_color=OTHER_DRAIN_COLOR, fill_opacity=0.7)).add_to(m)

    if show_zone:
        zone = PROCESSED / "flood_zone.geojson"
        if zone.exists():
            folium.GeoJson(json.loads(zone.read_text()), name="SFPUC 100-year flood zone",
                           style_function=lambda _: {"color": "#3B6EA8", "weight": 1, "fillOpacity": 0.15}).add_to(m)

    if show_nov18:
        inc = PROCESSED / "nov18_incidents.csv"
        if inc.exists():
            import pandas as pd
            fg = folium.FeatureGroup(name="Nov 18-19 reports")
            for _, r in pd.read_csv(inc).iterrows():
                folium.CircleMarker((r["lat"], r["lon"]), radius=2, color=line, fill=True,
                                    fill_opacity=0.6, weight=0).add_to(fg)
            fg.add_to(m)

    if show_heat and len(drains):
        HeatMap(drains[["lat", "lon", "risk"]].values.tolist(), radius=25, blur=20, name="Risk").add_to(m)

    # Size and shape carry meaning too, not just color: bigger = more urgent, hollow ring = checked.
    order = drains.sort_values("rank", ascending=False) if "rank" in drains else drains  # Urgent drawn on top
    for _, r in order.iterrows():
        checked = r.get("status", "Not checked") in DONE_STATUSES
        color = CHECKED_COLOR if checked else TIER_COLORS.get(r["tier"], OTHER_DRAIN_COLOR)
        folium.CircleMarker(
            (r["lat"], r["lon"]), radius={"Urgent": 9, "High": 7}.get(r["tier"], 5),
            color=CHECKED_COLOR if checked else "white", weight=3 if checked else 1, fill=True,
            fill_color="#0E0E10" if checked else color, fill_opacity=0.35 if checked else 0.95,
            tooltip=folium.Tooltip(
                f'<div style="opacity:.75;font-size:12px">{r["neighborhood"]} · {r["asset_id"]}</div>'
                f'<div style="font-size:14px">{_swatch(color)}<b>#{int(r["rank"])} {r["tier"]}</b>'
                f' <span style="opacity:.75">· {r.get("status", "Not checked")}</span></div>'
                f'<div style="opacity:.75;font-size:12px;max-width:240px;white-space:normal">{r["reason"]}</div>',
                style=TIP_CSS, sticky=True),
            popup=folium.Popup(f"<b>#{int(r['rank'])} {r['tier']}</b><br>{r['asset_id']}<br>"
                               f"{r['reason']}<br>Status: {r.get('status', 'Not checked')}", max_width=260),
        ).add_to(m)

    # Neighborhood names on top of the drains, with a white halo so they stay readable.
    for name, la, lo in labels:
        folium.Marker((la, lo), icon=folium.DivIcon(
            icon_size=(160, 20), icon_anchor=(80, 10), class_name="nhood-label",
            html=(f'<div style="pointer-events:none;text-align:center;font:700 11px Roboto Flex,sans-serif;'
                  f'letter-spacing:.06em;color:#1B1F24;text-transform:uppercase;'
                  f'text-shadow:0 0 3px #fff,0 0 3px #fff,0 0 3px #fff,0 0 3px #fff">{name}</div>'))).add_to(m)

    if focus is not None:
        hit = drains[drains["asset_id"] == focus]
        if len(hit):
            r = hit.iloc[0]
            folium.Marker((r["lat"], r["lon"]), tooltip=f"Selected: #{int(r['rank'])}",
                          icon=folium.Icon(color="black", icon="star")).add_to(m)

    if stops is not None and len(stops):
        path = ([list(you)] if you else []) + stops[["lat", "lon"]].values.tolist()
        folium.PolyLine(path, color=line, weight=3, opacity=0.7, dash_array="6 6").add_to(m)
        for r in stops.itertuples():
            folium.Marker((float(r.lat), float(r.lon)), tooltip=f"Stop {int(r.stop)}", icon=folium.DivIcon(
                icon_size=(26, 26), icon_anchor=(13, 13),
                html=(f'<div style="width:26px;height:26px;border-radius:50%;background:#1F3A5F;color:#fff;'
                      f'border:2px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.4);text-align:center;'
                      f'font:700 13px/22px Roboto Flex,sans-serif">{int(r.stop)}</div>'))).add_to(m)

    if you:
        folium.Marker(you, tooltip="You", icon=folium.Icon(color="blue", icon="user")).add_to(m)
        if radius_m:
            folium.Circle(you, radius=radius_m, color=line, weight=1, fill=False).add_to(m)

    m.get_root().html.add_child(folium.Element(legend_html(dark=basemap == "Dark")))
    # Only show neighborhood names when zoomed in enough that they don't pile up.
    # (Attached to the map itself so streamlit-folium includes it.)
    ms = _MapScript()
    ms.view = [list(center), zoom] if center is not None else None
    ms.add_to(m)
    return m
