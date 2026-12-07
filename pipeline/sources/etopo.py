import csv

from ..core.region import REGION
from ..core.source import Source, SourceInfo

# ETOPO1 (1 arc-minute, ~1.85 km) via NOAA ERDDAP. One window for the main map (the country plus the margin into its
# neighbours and the sea) and one per inset (Canarias). The stride keeps about 20 samples per hex: every 5th point
# (~9 km) for the US's 25 km hexes, every point for Spain's 7 km hexes.
STRIDE = max(1, round(REGION.hex_radius_km / 5))
WINDOWS = [((REGION.lat_min, REGION.lat_max), (REGION.lon_min, REGION.lon_max))] + [
    ((i.lat_min, i.lat_max), (i.lon_min, i.lon_max)) for i in REGION.insets
]


def _url(lat, lon) -> str:
    return (
        "https://coastwatch.pfeg.noaa.gov/erddap/griddap/etopo180.csv"
        f"?altitude%5B({lat[0]:g}):{STRIDE}:({lat[1]:g})%5D%5B({lon[0]:g}):{STRIDE}:({lon[1]:g})%5D"
    )


def _file(lat, lon) -> str:
    return f"etopo_lat{lat[0]:g}_{lat[1]:g}_lon{lon[0]:g}_{lon[1]:g}_stride{STRIDE}.csv"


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
        for lat, lon in WINDOWS:
            self.download(_url(lat, lon), _file(lat, lon), force=force)

    def process(self):
        lat, lon, alt = [], [], []
        for wlat, wlon in WINDOWS:
            with open(self.raw_dir / _file(wlat, wlon), newline="") as f:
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
            "_files": [_file(la, lo) for la, lo in WINDOWS],
            "lat": lat,
            "lon": lon,
            "alt": alt,
        }
