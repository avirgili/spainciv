"""Official population of every Spanish municipality (Padrón municipal, cifras oficiales) from INE.

INE table 29005, "Cifras oficiales del padrón por municipio": every municipality's population at 1 January of each
year, as declared official by royal decree each December. The latest year is the city population; GROWTH_FROM is
the base of population growth. Codes are INE's 5-digit municipality codes (province + municipality, 28079 = Madrid),
the same as GISCO LAU and GeoNames, which give the names, areas and places (sources `gisco_lau`, `geonames_es`).
"""

import json

from ..core.source import Source, SourceInfo

TABLE = 29005
GROWTH_FROM = 2021  # growth = population(latest) / population(GROWTH_FROM) - 1
YEARS = 6  # enough to reach GROWTH_FROM from the latest year (2026 - 2021 + 1)
# tv=18:451 keeps "Sexo = Total" (the table also has men and women).
URL = f"https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/{TABLE}?nult={YEARS}&tip=AM&tv=18:451"
FILE = f"padron_{TABLE}_last{YEARS}.json"


class InePadron(Source):
    info = SourceInfo(
        id="ine_padron",
        title="Cifras oficiales de población de los municipios (revisión del Padrón municipal)",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage="https://www.ine.es/dyngs/INEbase/operacion.htm?c=Estadistica_C&cid=1254736177011",
        license="Reutilización libre citando la fuente (© INE)",
        description=f"Población oficial de cada municipio a 1 de enero (tabla {TABLE}), aprobada cada año por real "
        "decreto. El mapa usa el último año para la población de ciudades, provincias, comunidades y España, y "
        f"{GROWTH_FROM} como punto de partida del crecimiento.",
        used_for=["Población de las ciudades, provincias, comunidades y España", "Crecimiento de la población"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        series = json.loads((self.raw_dir / FILE).read_text(encoding="utf-8"))
        by_year: dict[int, dict[str, int]] = {}
        names: dict[str, str] = {}
        for s in series:
            meta = {m.get("T3_Variable"): m for m in s.get("MetaData", [])}
            muni, sex = meta.get("Municipios"), meta.get("Sexo")
            if not muni or not sex or sex.get("Nombre") != "Total" or len(muni.get("Codigo") or "") != 5:
                continue
            code = muni["Codigo"]
            names[code] = muni["Nombre"].strip()
            for d in s.get("Data", []):
                if d.get("Valor") is not None:
                    by_year.setdefault(int(d["Anyo"]), {})[code] = int(d["Valor"])
        if not by_year:
            raise ValueError(f"INE table {TABLE}: no municipal population found")
        year = max(by_year)
        latest, before = by_year[year], by_year.get(GROWTH_FROM, {})
        total = sum(latest.values())
        if total < 40_000_000 or len(latest) < 8000:
            raise ValueError(f"INE table {TABLE}: {len(latest)} municipalities, {total:,} inhabitants in {year}")
        if not before:
            raise ValueError(f"INE table {TABLE}: no {GROWTH_FROM} data (raise YEARS)")
        municipalities = {
            code: {"name": names[code], "population": pop, f"population_{GROWTH_FROM}": before.get(code)}
            for code, pop in latest.items()
        }
        print(f"    {len(municipalities)} municipalities, {total:,} inhabitants at 1 January {year}; "
              f"{sum(m[f'population_{GROWTH_FROM}'] is None for m in municipalities.values())} without {GROWTH_FROM} data")
        return {
            "vintage": f"padrón a 1 de enero de {year} (INE, cifras oficiales)",
            "_files": [FILE],
            "year": year,
            "growth_from": GROWTH_FROM,
            "municipalities": municipalities,  # INE code → {name, population, population_<GROWTH_FROM>}
        }
