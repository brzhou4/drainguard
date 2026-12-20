"""SFPUC 100-Year Storm Flood Risk Zone (DataSF jzu3-4yxp): download it, and find the drains inside it.

The zone follows parcel lines, while drains sit in the street, so only about 5% of mapped drains are strictly inside.
"""
import numpy as np
import requests

URL = "https://data.sf.gov/resource/jzu3-4yxp.geojson"


def fetch():
    r = requests.get(URL, params={"$limit": 1000}, timeout=120)
    r.raise_for_status()
    gj = r.json()
    if not gj.get("features"):
        raise ValueError("DataSF returned an empty flood zone")
    return gj


def inside(geojson, lat, lon):
    """True for each point strictly inside the zone (holes in the zone count as outside)."""
    from src.flood.calc import _in_ring
    lat, lon = np.asarray(lat, float), np.asarray(lon, float)
    hit = np.zeros(len(lat), bool)
    for f in geojson["features"]:
        g = f["geometry"]
        for poly in [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]:
            part = _in_ring(lon, lat, np.asarray(poly[0], float)[:, :2])
            for hole in poly[1:]:
                part &= ~_in_ring(lon, lat, np.asarray(hole, float)[:, :2])
            hit |= part
    return hit
