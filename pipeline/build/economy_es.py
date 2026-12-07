"""Spain's yields and economy, from Eurostat's regional accounts (source `eurostat_regional`). A helper, not a builder.

Every number is a province's (NUTS 3). Provinces publish employment in 6 broad sectors; each is split into the
map's sectors by the hours-worked shares of its autonomous community (NUTS 2), e.g. a province's arts & other
services (R-U) = its O-U workers × R-U / (O-Q + R-U) hours in its community. A city gets its province's figures
times its share of the province's population: an estimate, since Spain has no city-level GDP or employment by
sector for every city.

The sector keys reuse the US map's industry keys (and so its icons): "manufacturing" here is all industry (B-E),
"retail" is trade, transport and hospitality (G-I), "public_admin" is public administration, education and health
(O-Q), "arts" is arts, entertainment and other services (R-U).
"""

from __future__ import annotations

from .yields import YIELDS

CURRENCY = "€"
# map key: (Eurostat NUTS 3 aggregate, NACE part of it at NUTS 2 or None, label)
SECTORS = {
    "agriculture": ("A", None, "Agricultura, ganadería, silvicultura y pesca"),
    "manufacturing": ("B-E", None, "Industria: manufacturas, energía, agua y minería"),
    "construction": ("F", None, "Construcción"),
    "retail": ("G-J", "G-I", "Comercio, transporte y hostelería"),
    "information": ("G-J", "J", "Información y comunicaciones"),
    "finance": ("K-N", "K", "Finanzas y seguros"),
    "real_estate": ("K-N", "L", "Actividades inmobiliarias"),
    "professional": ("K-N", "M_N", "Actividades profesionales, científicas, técnicas y administrativas"),
    "public_admin": ("O-U", "O-Q", "Administración pública, educación y sanidad"),
    "arts": ("O-U", "R-U", "Arte, ocio y otros servicios"),
}
INDUSTRIES = {k: label for k, (_, _, label) in SECTORS.items()}

_SOURCE = ("Cuentas regionales de Eurostat: trabajadores por sector de cada provincia (NUTS 3), repartidos con las "
           "proporciones de su comunidad autónoma donde Eurostat solo da grandes sectores; una ciudad recibe el dato de "
           "su provincia × su parte de la población provincial.")
_DESC = {
    "food": "Trabajadores de agricultura, ganadería, silvicultura y pesca. " + _SOURCE,
    "production": "Trabajadores de la industria (manufacturas, energía, agua, minería) y la construcción. " + _SOURCE,
    "gold": "Producto interior bruto anual en euros corrientes (Eurostat nama_10r_3gdp, por provincia). Una ciudad "
            "recibe el PIB de su provincia × su parte de la población provincial.",
    "science": "Trabajadores de información y comunicaciones y de actividades profesionales, científicas, técnicas y "
               "administrativas. " + _SOURCE,
    "culture": "Trabajadores de arte, ocio, entretenimiento y otros servicios (Eurostat R-U). " + _SOURCE,
}
_INDUSTRIES = {
    "food": ["agriculture"], "production": ["manufacturing", "construction"], "gold": [],
    "science": ["information", "professional"], "culture": ["arts"],
}
# Same keys, icons and colours as the US yields; "usd" is the money unit, shown in nation.json `currency`.
_LABEL = {"food": "Comida", "production": "Producción", "gold": "Oro", "science": "Ciencia", "culture": "Cultura"}
YIELDS_ES = [{**y, "label": _LABEL[y["key"]], "industries": _INDUSTRIES[y["key"]], "description": _DESC[y["key"]]}
             for y in YIELDS]


def common_year(eurostat: dict, dataset: str, nace=None) -> str:
    """The latest year that most Spanish provinces have in `dataset` (for sector `nace`, if it has sectors)."""
    counts: dict[str, int] = {}
    for geo, series in eurostat[dataset].items():
        for year in (series.get(nace, {}) if nace else series):
            counts[year] = counts.get(year, 0) + 1
    most = max(counts.values())
    return max(y for y, n in counts.items() if n >= 0.9 * most)


def provinces(eurostat: dict) -> tuple[dict, str, str]:
    """({nuts3: economy}, employment year, GDP year). Economy: population, employed, jobs {sector: workers},
    gdp (euros). Values are None where Eurostat has none."""
    emp_year = common_year(eurostat, "emp_nuts3", "TOTAL")
    gdp_year = common_year(eurostat, "gdp_nuts3")
    hours = eurostat["hours_nuts2"]
    out = {}
    for geo, by_nace in eurostat["emp_nuts3"].items():
        if geo.endswith("ZZZ"):
            continue  # extra-regio
        comm = hours.get(geo[:4], {})

        def part_share(parent: str, part: str) -> float | None:
            parts = [p for _, (par, p, _) in SECTORS.items() if par == parent]
            vals = {p: comm.get(p, {}).get(emp_year) for p in parts}
            if any(v is None for v in vals.values()) or not sum(vals.values()):
                return None
            return vals[part] / sum(vals.values())

        jobs = {}
        for key, (parent, part, _) in SECTORS.items():
            v = by_nace.get(parent, {}).get(emp_year)
            share = 1.0 if part is None else part_share(parent, part)
            jobs[key] = None if v is None or share is None else v * 1000 * share
        total = by_nace.get("TOTAL", {}).get(emp_year)
        gdp = eurostat["gdp_nuts3"].get(geo, {}).get(gdp_year)
        pop = eurostat["pop_nuts3"].get(geo, {}).get(emp_year)
        out[geo] = {
            "population": pop,
            "employed": None if total is None else total * 1000,
            "jobs": jobs,
            "gdp": None if gdp is None else gdp * 1e6,
        }
    return out, emp_year, gdp_year


def economy(prov: dict | None, share: float, gdp_year: str) -> dict:
    """A city's (or the nation's) economy: the province's figures × `share`, rounded, as the cities.json fields."""
    prov = prov or {"employed": None, "jobs": {k: None for k in SECTORS}, "gdp": None}

    def part(v):
        return None if v is None else round(v * share)

    jobs = {k: part(v) for k, v in prov["jobs"].items()}
    gdp = part(prov["gdp"])
    yields = {}
    for y in YIELDS_ES:
        if y["key"] == "gold":
            yields["gold"] = gdp
        else:
            vals = [jobs[k] for k in y["industries"]]
            yields[y["key"]] = None if any(v is None for v in vals) else sum(vals)
    return {
        "employed": part(prov["employed"]),
        "yields": yields,
        "jobs": jobs,
        "median_income": None, "median_rent": None, "home_value": None, "unemployment": None, "rent_burden": None,
        "gdp": gdp,
        "gdp_year": int(gdp_year) if gdp is not None else None,
    }


def add(a: dict, b: dict) -> dict:
    """Sum two province economies (None stays None only if both are)."""
    def s(x, y):
        return y if x is None else x if y is None else x + y
    return {
        "population": s(a.get("population"), b.get("population")),
        "employed": s(a["employed"], b["employed"]),
        "jobs": {k: s(a["jobs"].get(k), b["jobs"].get(k)) for k in SECTORS},
        "gdp": s(a["gdp"], b["gdp"]),
    }
