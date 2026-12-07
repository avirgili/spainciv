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
        title="Modelo global de relieve ETOPO1",
        publisher="NOAA National Centers for Environmental Information (via ERDDAP)",
        homepage="https://www.ncei.noaa.gov/products/etopo-global-relief-model",
        license="Dominio público (obra del Gobierno de EE. UU.)",
        description=f"Altitud del terreno y profundidad del mar, con un punto cada ~{1.85 * STRIDE:.0f} km. El relieve de cada "
        "hexágono (llano, colinas, montañas, cumbres) sale de la media y la rugosidad (desviación típica) de sus puntos.",
        used_for=["Relieve (colinas, montañas)", "Sombreado", "Profundidad del mar"],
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
