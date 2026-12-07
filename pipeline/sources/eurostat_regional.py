"""Spain's regional economy from Eurostat: GDP, employment by sector and population by province (NUTS 3).

Eurostat publishes Spanish provincial employment in only 6 broad sectors (NACE A*6 aggregates: A, B-E, F, G-J, K-N,
O-U). The finer split the map's yields need (information J, professional M_N, arts & other services R-U...) exists
only by autonomous community (NUTS 2), as hours worked. So each province's broad sector is split by its community's
shares: e.g. a province's R-U = its O-U × (R-U / O-U hours in its community). process() keeps the raw series; the
`cities_es` builder does the split, so the rule lives in one place.

All requests use Eurostat's public dissemination API (JSON-stat 2.0, no key).
"""

import json

from ..core.source import Source, SourceInfo

API = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data"
SINCE = 2019
DATASETS = {
    # file stem: (dataset, filters)
    "gdp_nuts3": ("nama_10r_3gdp", "unit=MIO_EUR&geoLevel=nuts3"),
    "emp_nuts3": ("nama_10r_3empers", "unit=THS&wstatus=EMP&geoLevel=nuts3"),
    "hours_nuts2": ("nama_10r_2emhrw", "unit=THS&wstatus=EMP&geoLevel=nuts2"),
    "pop_nuts3": ("demo_r_pjanaggr3", "unit=NR&sex=T&age=TOTAL&geoLevel=nuts3"),
}
COUNTRY = "ES"


def jsonstat_series(doc: dict, keep) -> dict:
    """{geo: {nace: {year: value}}} (or {geo: {year: value}} for a dataset without sectors) from a JSON-stat 2.0
    dataset, for the geos `keep(geo)` accepts.
    Every other dimension must have a single category (the request filters them)."""
    dims, sizes = doc["id"], doc["size"]
    index = {k: doc["dimension"][k]["category"]["index"] for k in dims}
    for k, s in zip(dims, sizes):
        if s != 1 and k not in ("geo", "time", "nace_r2"):
            raise ValueError(f"{doc.get('label')}: dimension {k} has {s} categories, expected 1")
    out: dict = {}
    strides, acc = {}, 1
    for k, s in zip(reversed(dims), reversed(sizes)):
        strides[k], acc = acc, acc * s
    naces = index.get("nace_r2", {None: 0})
    for geo, gi in index["geo"].items():
        if not keep(geo):
            continue
        for nace, ni in naces.items():
            for year, ti in index["time"].items():
                pos = gi * strides["geo"] + ti * strides["time"] + (ni * strides["nace_r2"] if nace else 0)
                v = doc["value"].get(str(pos))
                if v is not None:
                    by_geo = out.setdefault(geo, {})
                    (by_geo.setdefault(nace, {}) if nace else by_geo)[year] = v
    return out


class EurostatRegional(Source):
    info = SourceInfo(
        id="eurostat_regional",
        title="Cuentas económicas regionales y población (NUTS 2 y 3)",
        publisher="Eurostat",
        homepage="https://ec.europa.eu/eurostat/web/regions/database",
        license="Reutilización libre citando la fuente (© Unión Europea, Eurostat)",
        description="PIB a precios corrientes por provincia (nama_10r_3gdp), empleo por provincia en 6 grandes sectores "
        "(nama_10r_3empers), horas trabajadas por comunidad autónoma en 10 sectores (nama_10r_2emhrw), que reparten los "
        "grandes sectores de cada provincia, y población por provincia a 1 de enero (demo_r_pjanaggr3).",
        used_for=["Oro (PIB)", "Comida, Producción, Ciencia y Cultura (trabajadores por sector)", "Paneles de economía"],
    )

    def _file(self, stem: str) -> str:
        return f"{stem}_since{SINCE}.json"

    def fetch(self, force=False):
        for stem, (dataset, filters) in DATASETS.items():
            url = f"{API}/{dataset}?format=JSON&lang=EN&{filters}&sinceTimePeriod={SINCE}"
            self.download(url, self._file(stem), force=force)

    def process(self):
        out = {}
        for stem, (dataset, _) in DATASETS.items():
            doc = json.loads((self.raw_dir / self._file(stem)).read_text(encoding="utf-8"))
            if "error" in doc:
                raise ValueError(f"Eurostat {dataset}: {doc['error']}")
            series = jsonstat_series(doc, lambda g: g.startswith(COUNTRY) and len(g) == (4 if "nuts2" in stem else 5))
            out[stem] = series
            years = sorted({y for g in series.values() for k, s in g.items() for y in (s if isinstance(s, dict) else [k])})
            print(f"    {dataset}: {len(series)} Spanish regions, years {years[0]}-{years[-1]}")
        return {
            "vintage": "Eurostat regional accounts and population (latest release)",
            "_files": [self._file(s) for s in DATASETS],
            **out,
        }
