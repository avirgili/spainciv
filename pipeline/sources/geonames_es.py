"""Where each Spanish municipality's town is, from GeoNames.

A municipality's polygon centroid can be far from its town (Lorca, Cáceres and Jerez cover hundreds of km²), so each
city is placed at the GeoNames populated place that is the municipality's seat. GeoNames stores the INE municipality
code in `admin3 code`, the same code as GISCO's LAU table (source `gisco_lau`).
"""

import unicodedata
import zipfile

from ..core.source import Source, SourceInfo

URL = "https://download.geonames.org/export/dump/ES.zip"
FILE = "ES.zip"
# Seats first: the national capital, then the seats of 1st- to 4th-order divisions (PPLA3 is a municipal seat).
SEAT_RANK = {"PPLC": 0, "PPLA": 1, "PPLA2": 2, "PPLA3": 3, "PPLA4": 4}
COLS = ("id", "name", "ascii", "alt", "lat", "lon", "fclass", "fcode", "cc", "cc2", "a1", "a2", "a3", "a4", "pop")


class GeonamesEs(Source):
    info = SourceInfo(
        id="geonames_es",
        title="Nomenclátor GeoNames (España)",
        publisher="GeoNames",
        homepage="https://www.geonames.org/",
        license="CC BY 4.0",
        description="Núcleos de población de España con sus coordenadas. Cada ciudad se dibuja en la capital de su "
        "municipio (emparejada por código INE), no en el centro del término municipal.",
        used_for=["Posición de las ciudades"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        best: dict[str, tuple] = {}
        places: dict[str, tuple] = {}
        with zipfile.ZipFile(self.raw_dir / FILE) as z:
            text = z.read("ES.txt").decode("utf-8")
        for line in text.splitlines():
            r = dict(zip(COLS, line.split("\t")))
            if r["fclass"] != "P" or not r["fcode"].startswith("PPL") or r["fcode"] in ("PPLH", "PPLQ", "PPLX", "PPLW"):
                continue  # only living places: no historical, abandoned, destroyed or city-section entries
            # Every living place by name (accents and case folded), the most populous of each name: to place sites
            # named after a town, such as ports.
            key = fold(r["name"])
            if key not in places or int(r["pop"] or 0) > places[key][2]:
                places[key] = (round(float(r["lon"]), 5), round(float(r["lat"]), 5), int(r["pop"] or 0))
            code = r["a3"]
            if len(code) != 5 or not code.isdigit():
                continue
            # Prefer the seat, then the most populous place, then the name that matches the code's first entry.
            score = (SEAT_RANK.get(r["fcode"], 9), -int(r["pop"] or 0))
            if code not in best or score < best[code][0]:
                best[code] = (score, r)
        seats = {
            code: {"name": r["name"], "lon": round(float(r["lon"]), 5), "lat": round(float(r["lat"]), 5),
                   "feature": r["fcode"]}
            for code, (_, r) in sorted(best.items())
        }
        print(f"    {len(seats)} municipalities with a populated place; {len(places)} place names")
        return {"vintage": "volcado diario de GeoNames", "_files": [FILE], "seats": seats,
                "places": {k: list(v) for k, v in sorted(places.items())}}  # folded name → [lon, lat, population]


def fold(name: str) -> str:
    """Lower case without accents, for matching place names: "Gijón" → "gijon"."""
    return unicodedata.normalize("NFD", name).encode("ascii", "ignore").decode().lower().strip()
