"""Spain's autonomous communities (states.json) and provinces (counties.json).

Communities: the same economic profile as a city, but summed over their provinces instead of shared out by
population: Eurostat's provincial employment and GDP (economy_es), the municipal register's population and its change
(INE padrón, summed over the municipalities, as for the nation and the cities), income per household (INE ADRH: the municipal means weighted by population), rent (MIVAU SERPAVI: the
municipal medians weighted by the dwellings let), the value of a 90 m² home at the provinces' appraised price per m²
(weighted by population), and unemployment (INE EPA: the provinces' rates weighted by population, an approximation
of the community's own rate). Plus ranks, a label anchor, land-cover shares and the mapped power plants, as in the US
states builder.

Provinces are the map's NUTS 3 units (59: the Balearic and Canary provinces are split into islands). INE figures by
province (paro, appraised price) go to each of its islands; figures INE gives by municipality (income, rent, census)
are summed over the municipalities in each unit. A municipality's unit is its province's, or for the island provinces
the island under its GeoNames seat.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.spain import PROVINCE_NUTS3
from ..core.store import load_interim, load_interim_payload, write_web
from .economy_es import SECTORS, YIELDS_ES, add, provinces
from .padron_es import SOURCES as PADRON_SOURCES, municipalities
from .states import PCT_KEYS, energy_by_state, label_anchor, land_shares

REQUIRES = ["_world", "gisco_nuts", *PADRON_SOURCES, "geonames_es", "eurostat_regional", "ine_epa_paro", "ine_adrh",
            "mivau_vivienda", "ine_censo", "resources.json", "cities.json"]
PRODUCES = ["states.json", "counties.json"]
REGIONS = ("spain",)

TYPICAL_HOME_M2 = 90
ENERGY_NOTE = ("Solo las centrales y agrupaciones eólicas y solares dibujadas como recursos, cada una por encima del "
               "tamaño mínimo de su tipo: no es toda la potencia instalada de la comunidad.")
COUNTY_LAND = ["forest", "crop", "pasture", "developed"]


def _r(x, nd=0):
    return None if x is None else (round(x) if nd == 0 else round(x, nd))


class Weighted:
    """Weighted means by key: add(key, value, weight) … mean(key)."""

    def __init__(self):
        self.s: dict[str, float] = {}
        self.w: dict[str, float] = {}

    def add(self, key, value, weight):
        if key is None or value is None or not weight:
            return
        self.s[key] = self.s.get(key, 0.0) + value * weight
        self.w[key] = self.w.get(key, 0.0) + weight

    def mean(self, key):
        return self.s[key] / self.w[key] if self.w.get(key) else None


def municipality_units(lau: dict, seats: dict, world: dict) -> dict[str, str]:
    """INE municipality code → its NUTS 3 unit (the island under its seat for the Balearic and Canary provinces)."""
    grid = HexGrid(**world["grid"])
    proj = MapProjection(**world["projection"])
    counties, county = world["counties"], world["county"]
    out = {}
    for code in lau:
        units = PROVINCE_NUTS3.get(code[:2])
        if not units:
            continue
        if len(units) == 1:
            out[code] = units[0]
            continue
        seat = seats.get(code)
        unit = None
        if seat:
            x, y = proj(seat["lon"], seat["lat"])
            cell = grid.cell_at(x, y)
            # The hex under the seat, or the nearest within 3 steps that belongs to one of the province's islands
            # (small islands and coastal seats can fall on a sea hex).
            seen, frontier = {cell}, [cell] if cell >= 0 else []
            for _ in range(4):
                hit = [c for c in frontier if county[c] >= 0 and counties[county[c]] in units]
                if hit:
                    unit = counties[county[hit[0]]]
                    break
                nxt = []
                for c in frontier:
                    for n in grid.neighbours(c):
                        if n not in seen:
                            seen.add(n)
                            nxt.append(n)
                frontier = nxt
        out[code] = unit or units[0]
    return out


def build() -> None:
    world = load_interim("_world")
    nuts = load_interim("gisco_nuts")
    lau_doc = municipalities()  # official population (INE padrón) with LAU names and areas
    lau = lau_doc["municipalities"]
    seats = load_interim("geonames_es")["seats"]
    eurostat = load_interim_payload("eurostat_regional")["data"]
    paro_payload = load_interim_payload("ine_epa_paro")
    paro = paro_payload["data"]["rates"]
    adrh_payload = load_interim_payload("ine_adrh")
    income = adrh_payload["data"]["municipalities"]
    housing = load_interim_payload("mivau_vivienda")["data"]
    censo = load_interim_payload("ine_censo")["data"]["tables"]
    cities = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
    prov_econ, emp_year, gdp_year = provinces(eurostat)

    grid = HexGrid(**world["grid"])
    owner, county = world["owner"], world["county"]
    state_codes, county_codes = world["states"], world["counties"]
    meta_state = {s["fips"]: s for s in nuts["states"]}
    meta_county = {c["geoid"]: c for c in nuts["counties"]}
    abbr_of = {f: meta_state[f]["abbr"] for f in state_codes}
    unit_of = municipality_units(lau, seats, world)

    # Population and growth from the municipal register (padrón: INE, cifras oficiales), like the nation and the cities, so
    # communities and provinces add up to the national figure and share its growth window.
    latest, growth_from = str(lau_doc["year"]), str(lau_doc["growth_from"])

    def unit_state(g: str) -> str:
        return meta_county[g]["state_fips"]

    # --- per province (NUTS 3) ------------------------------------------------------------------------------------
    pop: dict[str, int] = {}
    pop_before: dict[str, int] = {}
    area: dict[str, float] = {}
    inc_hh, inc_pp, rent = Weighted(), Weighted(), Weighted()
    for code, m in lau.items():
        g = unit_of.get(code)
        if not g:
            continue
        area[g] = area.get(g, 0.0) + (m.get("area_km2") or 0)
        pop[g] = pop.get(g, 0) + (m.get("population") or 0)
        pop_before[g] = pop_before.get(g, 0) + (m.get(f"population_{growth_from}") or 0)
        i = income.get(code) or {}
        inc_hh.add(g, i.get("per_household"), m["population"])
        inc_pp.add(g, i.get("per_person"), m["population"])
        inc_hh.add(unit_state(g), i.get("per_household"), m["population"])
        r = housing["rent"].get(code)
        if r and r["count"]:
            rent.add(g, r["rent"], r["count"])
            rent.add(unit_state(g), r["rent"], r["count"])
    unemp = {g: paro.get(p) for p, units in PROVINCE_NUTS3.items() for g in units}
    m2 = {g: housing["appraisal_eur_m2"].get(p) for p, units in PROVINCE_NUTS3.items() for g in units}

    # Census shares summed over each unit's municipalities.
    def census_share(table: str, num: list[str], den: str) -> dict[str, float]:
        acc: dict[str, list] = {}
        for code, cats in censo[table]["municipalities"].items():
            g = unit_of.get(code)
            if not g or cats.get(den) is None:
                continue
            a = acc.setdefault(g, [0, 0])
            a[0] += sum(cats.get(k) or 0 for k in num)
            a[1] += cats[den]
        return {g: n / d for g, (n, d) in acc.items() if d}

    born_abroad = census_share("birthplace", ["abroad"], "total")
    university = census_share("education", ["CJ", "CK", "CL", "CM"], "total")

    # Land cover and a representative cell: the province's hex nearest the centre of its hexes.
    cells_of: dict[int, list[int]] = {}
    for i, c in enumerate(county):
        if c >= 0 and owner[i] >= 0:
            cells_of.setdefault(c, []).append(i)
    pct, cover = world["pct"], world["cover"]

    def county_land(k: int) -> dict:
        cs = [i for i in cells_of.get(k, []) if cover[i]]
        return {key: (round(sum(pct[key][i] for i in cs) / len(cs) / 100, 3) if cs else None) for key in COUNTY_LAND}

    def centre_cell(k: int):
        cs = cells_of.get(k) or []
        if not cs:
            return None
        pts = [grid.center(*grid.col_row(i)) for i in cs]
        mx, my = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
        return min(cs, key=lambda i: (grid.center(*grid.col_row(i))[0] - mx) ** 2 + (grid.center(*grid.col_row(i))[1] - my) ** 2)

    columns = ["geoid", "name", "state", "population", "land_km2", "density", "growth", "gdp", "gdp_pc", "employed",
               "unemployment", "income", "income_household", "rent", "home_value", "foreign_born", "bachelors",
               *COUNTY_LAND, "cbsa", "cell"]
    rows = []
    for k, g in enumerate(county_codes):
        p, e = pop.get(g), prov_econ.get(g) or {}
        land = county_land(k)
        gr = p / pop_before[g] - 1 if p and pop_before.get(g) else None
        rows.append([
            g, meta_county[g]["name"], abbr_of[unit_state(g)], p, _r(area.get(g), 1),
            _r(p / area[g], 1) if p and area.get(g) else None, _r(gr, 4),
            _r(e.get("gdp")), _r(e["gdp"] / p) if e.get("gdp") and p else None,
            _r(e.get("employed")), unemp.get(g), _r(inc_pp.mean(g)), _r(inc_hh.mean(g)), _r(rent.mean(g)),
            _r(m2[g] * TYPICAL_HOME_M2, -2) if m2.get(g) else None,
            _r(born_abroad.get(g), 4), _r(university.get(g), 4),
            *[land[key] for key in COUNTY_LAND], None, centre_cell(k),
        ])
    write_web("counties.json", {
        "vintage": f"padrón {latest} (población); Eurostat {emp_year} (empleo), {gdp_year} (PIB); "
                   f"INE ADRH {adrh_payload['data']['year']}; EPA {paro_payload['data']['period'][1]}; censo del INE",
        "fields": county_fields(latest, growth_from, emp_year, gdp_year, adrh_payload["data"]["year"],
                                paro_payload["data"]["period"], housing),
        "columns": columns,
        "rows": rows,
    })

    # --- communities (NUTS 2) -------------------------------------------------------------------------------------
    energy = energy_by_state()
    st_pop, st_before = Weighted(), {}
    unemp_w, m2_w = Weighted(), Weighted()
    econ: dict[str, dict] = {}
    for g in county_codes:
        s = unit_state(g)
        if pop.get(g):
            unemp_w.add(s, unemp.get(g), pop[g])
            m2_w.add(s, m2.get(g), pop[g])
        st_before[s] = st_before.get(s, 0) + (pop_before.get(g) or 0)
        st_pop.add(s, 1, pop.get(g) or 0)
        if g in prov_econ:
            econ[s] = add(econ.get(s) or {"population": None, "employed": None, "jobs": {}, "gdp": None}, prov_econ[g])
    states = []
    for i, f in enumerate(state_codes):
        meta = meta_state[f]
        e = econ.get(f) or {"employed": None, "jobs": {k: None for k in SECTORS}, "gdp": None}
        jobs = {k: _r(e["jobs"].get(k)) for k in SECTORS}
        yields = {}
        for y in YIELDS_ES:
            if y["key"] == "gold":
                yields["gold"] = _r(e["gdp"])
            else:
                vals = [jobs[k] for k in y["industries"]]
                yields[y["key"]] = None if any(v is None for v in vals) else sum(vals)
        population = round(st_pop.w.get(f, 0)) or None
        inc = _r(inc_hh.mean(f))
        rt = _r(rent.mean(f))
        hv = _r(m2_w.mean(f) * TYPICAL_HOME_M2, -2) if m2_w.mean(f) else None
        un = unemp_w.mean(f)
        en = energy.get(meta["abbr"]) or energy[""] if energy is not None else None
        states.append({
            "fips": f, "abbr": meta["abbr"], "name": meta["name"],
            "population": population,
            "employed": _r(e["employed"]), "yields": yields, "jobs": jobs,
            "median_income": inc, "median_rent": rt, "home_value": hv,
            "unemployment": _r(un, 4), "rent_burden": _r(rt * 12 / inc, 4) if rt and inc else None,
            "gdp": _r(e["gdp"]), "gdp_year": int(gdp_year) if e["gdp"] else None,
            "growth": _r(population / st_before[f] - 1, 4) if population and st_before.get(f) else None,
            "growth_years": [int(growth_from), int(latest)],
            "ranks": {},
            "label": label_anchor(grid, owner, i, meta["name"]),
            "land": land_shares(world, i),
            "energy": {**en, "note": ENERGY_NOTE} if en is not None else None,
        })
    for y in YIELDS_ES:
        key = y["key"]
        ranked = sorted((s for s in states if s["yields"][key] is not None), key=lambda s: -s["yields"][key])
        for r, s in enumerate(ranked, 1):
            s["ranks"][key] = r
        for s in states:
            s["ranks"].setdefault(key, None)
    write_web("states.json", states)
    by_city = sum(1 for c in cities if c.get("counties"))
    print(f"    {len(states)} communities, {len(rows)} provinces and islands ({by_city} cities placed in one)")


def county_fields(latest, growth_from, emp_year, gdp_year, adrh_year, paro_period, housing) -> list[dict]:
    def f(key, label, fmt, unit=None, higher_is="neutral", source="", description=""):
        return {"key": key, "label": label, "format": fmt, "unit": unit, "higher_is": higher_is, "source": source,
                "description": description}
    return [
        f("geoid", "Código NUTS", "text", source="gisco_nuts", description="Código NUTS 3 de Eurostat."),
        f("name", "Provincia", "text", source="gisco_nuts",
          description="Provincia, o isla en Baleares y Canarias (las unidades NUTS 3 de Eurostat)."),
        f("state", "Comunidad", "text", source="gisco_nuts", description="Comunidad autónoma (abreviatura)."),
        f("population", "Población", "int", "habitantes", source="ine_padron",
          description=f"Habitantes según el padrón a 1 de enero de {latest}: la suma de sus municipios (INE, cifras oficiales)."),
        f("land_km2", "Superficie", "km2", "km²", source="gisco_lau",
          description="Suma de la superficie de sus municipios (Eurostat LAU)."),
        f("density", "Densidad", "float", "habitantes / km²", source="gisco_lau",
          description="Población ÷ superficie."),
        f("growth", "Crecimiento", "signed", "cambio de población", source="ine_padron",
          description=f"Cambio de la población del padrón entre el 1 de enero de {growth_from} y el de {latest} "
                      "(INE, cifras oficiales del padrón)."),
        f("gdp", "PIB", "money", "€ al año", source="eurostat_regional",
          description=f"Producto interior bruto de {gdp_year} en euros corrientes (Eurostat nama_10r_3gdp)."),
        f("gdp_pc", "PIB por persona", "usd", "€ por habitante", "good", "eurostat_regional",
          f"PIB de {gdp_year} ÷ habitantes del padrón de {latest}."),
        f("employed", "Ocupados", "int", "ocupados", source="eurostat_regional",
          description=f"Personas ocupadas en {emp_year}, donde trabajan (Eurostat nama_10r_3empers)."),
        f("unemployment", "Paro", "pct", "parados ÷ población activa", "bad", "ine_epa_paro",
          f"Tasa de paro de la provincia, media de {paro_period[0]} a {paro_period[1]} (INE, EPA). Las islas "
          "llevan la de su provincia."),
        f("income", "Renta por persona", "usd", "renta neta media por persona, €", "good", "ine_adrh",
          f"Renta neta media por persona de {adrh_year}: la media de sus municipios ponderada por población "
          "(INE, Atlas de Distribución de Renta de los Hogares)."),
        f("income_household", "Renta por hogar", "usd", "renta neta media por hogar, €", "good", "ine_adrh",
          f"Renta neta media por hogar de {adrh_year}, media de sus municipios ponderada por población (INE ADRH)."),
        f("rent", "Alquiler", "usd", "alquiler mensual mediano, €", "bad", "mivau_vivienda",
          f"Alquiler mensual mediano de sus municipios ponderado por las viviendas alquiladas (SERPAVI, "
          f"{housing['rent_year']})."),
        f("home_value", "Valor de la vivienda", "usd", f"€ por una vivienda de {TYPICAL_HOME_M2} m²", "neutral",
          "mivau_vivienda", f"Una vivienda tipo de {TYPICAL_HOME_M2} m² al valor tasado medio de la provincia "
          f"({housing['appraisal_period']}, Ministerio de Vivienda). Las islas llevan el de su provincia."),
        f("foreign_born", "Nacidos en el extranjero", "pct", "de los residentes", source="ine_censo",
          description="Residentes nacidos fuera de España (INE, censo anual de población)."),
        f("bachelors", "Con estudios universitarios", "pct", "de 15 años o más", "good", "ine_censo",
          "Personas de 15 años o más con grado, diplomatura, licenciatura, máster o doctorado (INE, censo; "
          "municipios de 500 habitantes o más)."),
        f("forest", "Bosque", "pct", "parte del suelo", source="corine",
          description="Parte del suelo con bosque (CORINE, media de sus hexágonos)."),
        f("crop", "Cultivos", "pct", "parte del suelo", source="corine",
          description="Parte del suelo con cultivos (CORINE, media de sus hexágonos)."),
        f("pasture", "Prados y dehesas", "pct", "parte del suelo", source="corine",
          description="Parte del suelo con prados y dehesas (CORINE, media de sus hexágonos)."),
        f("developed", "Urbano", "pct", "parte del suelo", source="corine",
          description="Parte del suelo urbanizada (CORINE, media de sus hexágonos)."),
        f("cbsa", "Ciudad", "text", description="Sin uso en España (una provincia tiene muchas ciudades)."),
        f("cell", "Hexágono", "int", description="El hexágono de la provincia más cercano al centro de los suyos."),
    ]


# ---------------------------------------------------------------------------------------------- check


def check(web_dir: Path) -> list[tuple[str, str]]:
    web_dir = Path(web_dir)
    out: list[tuple[str, str]] = []
    sp, cp = web_dir / "states.json", web_dir / "counties.json"
    if not sp.exists() or not cp.exists():
        return [("NOTE", "states.json / counties.json: missing (skipped)")]
    states = json.loads(sp.read_text(encoding="utf-8"))
    counties = json.loads(cp.read_text(encoding="utf-8"))
    if not states or not str(states[0].get("fips", "")).startswith("ES"):
        return [("NOTE", "states.json: not Spain's (skipped)")]
    bad = lambda m: out.append(("FAIL", m))  # noqa: E731
    cols = counties.get("columns") or []
    if [f.get("key") for f in counties.get("fields") or []] != cols:
        bad("counties.json: fields do not match columns")
    for r in counties.get("rows") or []:
        if len(r) != len(cols):
            bad(f"counties.json: row {r[:1]} has {len(r)} values for {len(cols)} columns")
    pop_c = sum(r[cols.index("population")] or 0 for r in counties.get("rows") or [])
    pop_s = sum(s.get("population") or 0 for s in states)
    if pop_c != pop_s:
        bad(f"population: provinces {pop_c} != communities {pop_s}")
    for s in states:
        if not s.get("population") or s.get("gdp") is None:
            bad(f"states.json {s.get('abbr')}: no population or GDP")
    if any(lv == "FAIL" for lv, _ in out):
        return out
    return [("PASS", f"states.json: {len(states)} communities; counties.json: {len(counties['rows'])} provinces and "
                     f"islands, {pop_s:,} people")]
