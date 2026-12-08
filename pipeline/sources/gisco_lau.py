"""Population of every Spanish municipality (LAU) from Eurostat GISCO's attribute tables, for two years: the latest
(city population) and an earlier one (population growth).

GISCO_ID is "ES_" + the INE municipality code (2-digit province + 3-digit municipality, e.g. ES_28079 = Madrid), the
same code GeoNames uses for Spanish municipalities, which places the towns on the map (source `geonames_es`).
"""

import csv

from ..core.source import Source, SourceInfo

YEAR = 2023  # the 2024 edition has no population for Spain yet (all zeros)
GROWTH_FROM = 2021  # growth = population(YEAR) / population(GROWTH_FROM) - 1
COUNTRY = "ES"


def _file(year: int) -> str:
    return f"LAU_RG_01M_{year}_4326.csv"


def _area(row: dict, year: str) -> float | None:
    """km². GISCO's 2023 file repeats the density in AREA_KM2, so the area is population ÷ density when they match."""
    area = float(row["AREA_KM2"] or 0)
    dens = float(row.get(f"POP_DENS_{year}") or 0)
    pop = float(row.get(f"POP_{year}") or 0)
    if dens and abs(area - dens) < 1e-6 * max(1.0, dens):
        return round(pop / dens, 2) if pop else None
    return round(area, 2) if area else None


class GiscoLau(Source):
    info = SourceInfo(
        id="gisco_lau",
        title=f"Unidades administrativas locales (LAU) {GROWTH_FROM} y {YEAR}: municipios y población",
        publisher="Eurostat GISCO",
        homepage="https://ec.europa.eu/eurostat/web/gisco/geodata/statistical-units/local-administrative-units",
        license="© EuroGeographics por los límites administrativos; reutilización libre citando la fuente",
        description=f"Todos los municipios de España con su población a 1 de enero de {YEAR} y de {GROWTH_FROM} (Padrón "
        "continuo, comunicado por el INE a Eurostat) y su superficie. Los municipios más grandes son las ciudades del "
        f"mapa; su crecimiento es el cambio de población entre {GROWTH_FROM} y {YEAR}.",
        used_for=["Población de las ciudades", "Población de España", "Crecimiento de la población"],
    )

    def fetch(self, force=False):
        for year in (YEAR, GROWTH_FROM):
            self.download(f"https://gisco-services.ec.europa.eu/distribution/v2/lau/csv/{_file(year)}", _file(year), force=force)

    def _read(self, year: int) -> dict:
        out = {}
        with open(self.raw_dir / _file(year), newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row["CNTR_CODE"] == COUNTRY:
                    out[row["GISCO_ID"].split("_", 1)[1]] = row
        total = sum(int(float(r[f"POP_{year}"])) for r in out.values())
        if total < 40_000_000:
            raise ValueError(f"LAU {year} has only {total:,} inhabitants for Spain: population not filled in yet")
        return out

    def process(self):
        latest, earlier = self._read(YEAR), self._read(GROWTH_FROM)
        municipalities = {}
        for code, row in latest.items():
            before = earlier.get(code)
            municipalities[code] = {
                "name": row["LAU_NAME"].strip(),
                "population": int(float(row[f"POP_{YEAR}"])),
                # None when the municipality did not exist with this code then (a merger or a split)
                f"population_{GROWTH_FROM}": int(float(before[f"POP_{GROWTH_FROM}"])) if before else None,
                "area_km2": _area(row, YEAR),
            }
        total = sum(m["population"] for m in municipalities.values())
        print(f"    {len(municipalities)} municipalities, {total:,} inhabitants; "
              f"{sum(m[f'population_{GROWTH_FROM}'] is None for m in municipalities.values())} without {GROWTH_FROM} data")
        return {
            "vintage": f"padrón a 1 de enero de {YEAR} y {GROWTH_FROM} (Eurostat LAU)",
            "year": YEAR,
            "growth_from": GROWTH_FROM,
            "_files": [_file(YEAR), _file(GROWTH_FROM)],
            "municipalities": municipalities,
        }
