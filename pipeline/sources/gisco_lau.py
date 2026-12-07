"""Population of every Spanish municipality (LAU 2024) from Eurostat GISCO's attribute table.

GISCO_ID is "ES_" + the INE municipality code (2-digit province + 3-digit municipality, e.g. ES_28079 = Madrid), the
same code GeoNames uses for Spanish municipalities, which places the towns on the map (source `geonames_es`).
"""

import csv

from ..core.source import Source, SourceInfo

YEAR = 2023  # the 2024 edition has no population for Spain yet (all zeros)
FILE = f"LAU_RG_01M_{YEAR}_4326.csv"
URL = f"https://gisco-services.ec.europa.eu/distribution/v2/lau/csv/{FILE}"
COUNTRY = "ES"


class GiscoLau(Source):
    info = SourceInfo(
        id="gisco_lau",
        title=f"Unidades administrativas locales (LAU) {YEAR}: municipios y población",
        publisher="Eurostat GISCO",
        homepage="https://ec.europa.eu/eurostat/web/gisco/geodata/statistical-units/local-administrative-units",
        license="© EuroGeographics por los límites administrativos; reutilización libre citando la fuente",
        description=f"Todos los municipios de España con su población de {YEAR} (Padrón continuo, comunicado por el INE "
        "a Eurostat) y su superficie. Los municipios más grandes son las ciudades del mapa.",
        used_for=["Población de las ciudades", "Población de España"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        municipalities = {}
        with open(self.raw_dir / FILE, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row["CNTR_CODE"] != COUNTRY:
                    continue
                code = row["GISCO_ID"].split("_", 1)[1]
                municipalities[code] = {
                    "name": row["LAU_NAME"].strip(),
                    "population": int(float(row[f"POP_{YEAR}"])),
                    "area_km2": round(float(row["AREA_KM2"]), 2),
                }
        total = sum(m["population"] for m in municipalities.values())
        if total < 40_000_000:
            raise ValueError(f"LAU {YEAR} has only {total:,} inhabitants for Spain: population not filled in yet")
        print(f"    {len(municipalities)} municipalities, {total:,} inhabitants")
        return {
            "vintage": f"LAU {YEAR}, population on 1 January {YEAR}",
            "year": YEAR,
            "_files": [FILE],
            "municipalities": municipalities,
        }
