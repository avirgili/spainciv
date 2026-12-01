import csv

from ..core.region import REGION
from ..core.source import Source, SourceInfo

# ETOPO1 (1 arc-minute, ~1.85 km) via NOAA ERDDAP. The window is the active region's (the country plus the margin
# into its neighbours and the sea). The stride keeps about 20 samples per hex: every 5th point (~9 km) for the
# US's 25 km hexes, every point for Spain's 6 km hexes.
STRIDE = max(1, round(REGION.hex_radius_km / 5))
LAT, LON = (REGION.lat_min, REGION.lat_max), (REGION.lon_min, REGION.lon_max)
URL = (
    "https://coastwatch.pfeg.noaa.gov/erddap/griddap/etopo180.csv"
    f"?altitude%5B({LAT[0]:g}):{STRIDE}:({LAT[1]:g})%5D%5B({LON[0]:g}):{STRIDE}:({LON[1]:g})%5D"
)
FILE = f"etopo_lat{LAT[0]:g}_{LAT[1]:g}_lon{LON[0]:g}_{LON[1]:g}_stride{STRIDE}.csv"


class Etopo(Source):
    info = SourceInfo(
        id="etopo",
        title="ETOPO1 global relief model",
        publisher="NOAA National Centers for Environmental Information (via ERDDAP)",
        homepage="https://www.ncei.noaa.gov/products/etopo-global-relief-model",
        license="Public domain (U.S. Government work)",
        description=f"Land elevation and ocean depth, sampled every ~{1.85 * STRIDE:.0f} km. Each hex's relief (flat, hills, mountains, "
        "peaks) comes from the mean and roughness (standard deviation) of the land samples inside it.",
        used_for=["Relief (hills, mountains)", "Hill-shading", "Ocean depth"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        lat, lon, alt = [], [], []
        with open(self.raw_dir / FILE, newline="") as f:
            rows = csv.reader(f)
            next(rows), next(rows)  # header + units
            for la, lo, al in rows:
                if al == "NaN":
                    continue
                lat.append(round(float(la), 4))
                lon.append(round(float(lo), 4))
                alt.append(int(float(al)))
        return {
            "vintage": f"ETOPO1, 1 arc-minute, sampled every ~{1.85 * STRIDE:.0f} km",
            "_files": [FILE],
            "lat": lat,
            "lon": lon,
            "alt": alt,
        }
