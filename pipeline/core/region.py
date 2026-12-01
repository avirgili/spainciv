"""Which country the map draws: projection, hex size and the lon/lat window of the downloads.

Everything that depends on the country's place on the globe reads it from here, so switching the map
is one setting. Pick the region with the environment variable CIV_REGION (default: spain), e.g.

    $env:CIV_REGION = "usa"; uv run python -m pipeline build world      # PowerShell
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Region:
    key: str
    name: str
    # Albers equal-area conic (spherical): two standard parallels, the origin's latitude and the central meridian.
    # Rule of thumb: put the parallels 1/6 in from the top and bottom of the country and lon0 through its middle.
    lat1: float
    lat2: float
    lat0: float
    lon0: float
    hex_radius_km: float  # centre-to-corner; a hex is sqrt(3) * radius wide
    margin_km: float  # how much sea and neighbouring land to show around the country
    # lon/lat window the raster sources (relief, land cover) download: the country plus the margin.
    lon_min: float
    lat_min: float
    lon_max: float
    lat_max: float
    # Where the country's own outlines come from (a source id whose interim has "states" and "counties"), its land
    # cover (a source id with the `nlcd` interim's shape), the country's code in Natural Earth (left out of the
    # foreign land), and the Natural Earth scale to use.
    boundaries: str
    cover: str
    adm0: str
    ne_scale: str

    def projection_params(self) -> dict:
        return {"lat1": self.lat1, "lat2": self.lat2, "lat0": self.lat0, "lon0": self.lon0}


USA = Region(
    key="usa", name="United States (lower 48)",
    lat1=29.5, lat2=45.5, lat0=37.5, lon0=-96.0,  # the standard USGS parameters
    hex_radius_km=25.0, margin_km=200.0,
    lon_min=-131.0, lat_min=22.0, lon_max=-60.0, lat_max=56.0,
    boundaries="census_boundaries", cover="nlcd", adm0="USA", ne_scale="50m",
)

# Peninsular Spain, the Balearic Islands, Ceuta and Melilla; Canarias will come later as an inset. 7 km hexes give a
# 108 × 108 grid, about as many cells as the US map (117 × 90), so the browser has the same load.
SPAIN = Region(
    key="spain", name="España",
    lat1=37.0, lat2=43.0, lat0=40.0, lon0=-3.5,
    hex_radius_km=7.0, margin_km=80.0,
    lon_min=-11.0, lat_min=34.0, lon_max=6.5, lat_max=44.8,  # south to 34°: Melilla plus the margin
    # 1:10m Natural Earth: the 1:50m coasts and rivers are too coarse for 7 km hexes.
    boundaries="gisco_nuts", cover="corine", adm0="ESP", ne_scale="10m",
)

REGIONS = {r.key: r for r in (USA, SPAIN)}


def active() -> Region:
    key = os.environ.get("CIV_REGION", "spain").lower()
    if key not in REGIONS:
        raise SystemExit(f"CIV_REGION={key!r} is not one of {', '.join(REGIONS)}")
    return REGIONS[key]


REGION = active()
