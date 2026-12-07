"""Which country the map draws: projection, hex size and the lon/lat window of the downloads.

Everything that depends on the country's place on the globe reads it from here, so switching the map
is one setting. Pick the region with the environment variable CIV_REGION (default: spain), e.g.

    $env:CIV_REGION = "usa"; uv run python -m pipeline build world      # PowerShell
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Inset:
    """A part of the country drawn away from its true place, in a box of the map (Canarias beside the Peninsula).

    Points inside the lon/lat window are projected with the inset's own Albers projection (so its shapes and areas are
    true), and its centre (lon0, lat0) lands where the main projection puts (at_lon, at_lat): an empty stretch of sea.
    The window is also what the raster sources download for it.
    """

    key: str
    name: str
    lon_min: float
    lat_min: float
    lon_max: float
    lat_max: float
    lat1: float
    lat2: float
    lat0: float
    lon0: float
    at_lon: float
    at_lat: float

    def to_dict(self) -> dict:
        return dict(self.__dict__)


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
    insets: tuple[Inset, ...] = ()

    def projection_params(self) -> dict:
        return {"lat1": self.lat1, "lat2": self.lat2, "lat0": self.lat0, "lon0": self.lon0}


USA = Region(
    key="usa", name="United States (lower 48)",
    lat1=29.5, lat2=45.5, lat0=37.5, lon0=-96.0,  # the standard USGS parameters
    hex_radius_km=25.0, margin_km=200.0,
    lon_min=-131.0, lat_min=22.0, lon_max=-60.0, lat_max=56.0,
    boundaries="census_boundaries", cover="nlcd", adm0="USA", ne_scale="50m",
)

# Canarias, about 480 × 200 km and 1,000 km south-west of the Peninsula: drawn in the Atlantic west of the Gulf of
# Cádiz, between the Algarve and Morocco, as on most maps of Spain.
CANARIAS = Inset(
    key="canarias", name="Canarias",
    lon_min=-18.4, lat_min=27.5, lon_max=-13.3, lat_max=29.5,  # stops short of the African coast (Tarfaya, -12.9°)
    lat1=27.8, lat2=29.2, lat0=28.5, lon0=-15.8,
    at_lon=-10.23, at_lat=35.70,
)

# The Peninsula, the Balearic Islands, Ceuta and Melilla, plus Canarias in its box. 7 km hexes: the map is about
# 135 × 108 hexes, a bit more than the US map (117 × 90).
SPAIN = Region(
    key="spain", name="España",
    lat1=37.0, lat2=43.0, lat0=40.0, lon0=-3.5,
    hex_radius_km=7.0, margin_km=80.0,
    # Melilla plus the margin, and the Atlantic out to the map's western corners, which the Canarias box pushes west.
    lon_min=-16.5, lat_min=33.4, lon_max=6.5, lat_max=45.6,
    # 1:10m Natural Earth: the 1:50m coasts and rivers are too coarse for 7 km hexes.
    boundaries="gisco_nuts", cover="corine", adm0="ESP", ne_scale="10m",
    insets=(CANARIAS,),
)

REGIONS = {r.key: r for r in (USA, SPAIN)}


def active() -> Region:
    key = os.environ.get("CIV_REGION", "spain").lower()
    if key not in REGIONS:
        raise SystemExit(f"CIV_REGION={key!r} is not one of {', '.join(REGIONS)}")
    return REGIONS[key]


REGION = active()
