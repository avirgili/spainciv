"""Spain's cities: municipalities of 50,000+ inhabitants and every provincial and regional capital.

The US map's cities are metro areas; here a city is one municipality (Madrid, Móstoles and Getafe are three cities),
since Spain has no metro-area statistics for every city. Each is drawn at its town (GeoNames seat), with its official
population (INE padrón). Its economy (workers by sector, GDP, yields) is its province's × its share of the province's population
(see economy_es.py); its unemployment rate is its province's (INE EPA), its household income its own municipality's
(INE ADRH) and its growth its own population change (padrón). Housing (MIVAU): the municipality's median monthly rent
(SERPAVI), the rent burden (rent × 12 ÷ household income) and the value of a typical 90 m² home at its province's
appraised price per m² (there is no municipal figure). Also writes nation.json: Spain's population and economy, the yields and the sector names.
"""

from __future__ import annotations

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.region import REGION
from ..core.store import load_interim, load_interim_payload, write_web
from .cities import add_ranks, free_cell, nearest_land, ring_search
from .economy_es import CURRENCY, INDUSTRIES, YIELDS_ES, add, economy, provinces
from .padron_es import SOURCES as PADRON_SOURCES, municipalities

REQUIRES = ["_world", *PADRON_SOURCES, "geonames_es", "eurostat_regional", "ine_epa_paro", "ine_adrh", "mivau_vivienda",
            REGION.boundaries]
GROWTH_CAP = 0.25  # |growth| above this is not believable for a municipality of this size: left null
PRODUCES = ["cities.json", "nation.json"]
REGIONS = ("spain",)

MIN_POP = 50_000
TYPICAL_HOME_M2 = 90  # the "vivienda tipo" of the Banco de España's and INE's housing-effort indicators
NATIONAL_CAPITAL = "28079"  # Madrid
# INE codes of the provincial capitals and the regional capitals that are not one (Santiago de Compostela, Mérida).
CAPITALS = {
    "01059", "02003", "03014", "04013", "05019", "06015", "07040", "08019", "09059", "10037", "11012", "12040",
    "13034", "14021", "15030", "16078", "17079", "18087", "19130", "20069", "21041", "22125", "23050", "24089",
    "25120", "26089", "27028", "28079", "29067", "30030", "31201", "32054", "33044", "34120", "35016", "36038",
    "37274", "38038", "39075", "40194", "41091", "42173", "43148", "44216", "45168", "46250", "47186", "48020",
    "49275", "50297", "51001", "52001", "15078", "06083",
}
# Official names are in the co-official language; the map shows the name most Spanish speakers use.
DISPLAY_NAME = {
    "03014": "Alicante", "46250": "Valencia", "20069": "San Sebastián", "01059": "Vitoria", "12040": "Castellón",
    "07040": "Palma", "08101": "L'Hospitalet",
}
# Hexes of a city on the map (City view): its own cell plus nearby built-up cells, more rings for bigger cities.
FOOTPRINT_RINGS = ((1_500_000, 3), (500_000, 2), (100_000, 1))
FOOTPRINT_MIN_DEVELOPED = 20  # % of the hex's land


def official_name(name: str) -> str:
    """'Coruña, A' → 'A Coruña'; "Hospitalet de Llobregat, L'" → "L'Hospitalet de Llobregat"."""
    if ", " in name:
        base, article = name.rsplit(", ", 1)
        if len(article) <= 3:
            return f"{article}{'' if article.endswith(chr(39)) else ' '}{base}"
    return name


def footprint(grid: HexGrid, world: dict, cell: int, population: int, claimed: set) -> list[int]:
    rings = next((r for pop, r in FOOTPRINT_RINGS if population >= pop), 0)
    owner, developed = world["owner"], world["pct"]["developed"]
    cells = {cell}
    for ring, c in ring_search(grid, cell, rings):
        if ring and owner[c] >= 0 and c not in claimed and developed[c] >= FOOTPRINT_MIN_DEVELOPED:
            if any(n in cells for n in grid.neighbours(c)):  # contiguous with the city
                cells.add(c)
    return sorted(cells)


def build() -> None:
    world = load_interim("_world")
    eurostat_payload = load_interim_payload("eurostat_regional")
    prov_econ, emp_year, gdp_year = provinces(eurostat_payload["data"])
    lau = municipalities()  # official population (INE padrón) with LAU names and areas
    paro_payload = load_interim_payload("ine_epa_paro")
    paro = paro_payload["data"]["rates"]
    adrh_payload = load_interim_payload("ine_adrh")
    income = adrh_payload["data"]["municipalities"]
    housing_payload = load_interim_payload("mivau_vivienda")
    housing = housing_payload["data"]
    rents, appraisal = housing["rent"], housing["appraisal_eur_m2"]
    years = [lau["growth_from"], lau["year"]]
    before_key = f"population_{lau['growth_from']}"

    def growth(now, before):
        if not now or not before:
            return None
        g = now / before - 1
        return round(g, 4) if abs(g) <= GROWTH_CAP else None
    seats = load_interim("geonames_es")["seats"]
    bounds = load_interim(REGION.boundaries)
    proj = MapProjection(**world["projection"])
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    abbr_of = {s["fips"]: s["abbr"] for s in bounds["states"]}
    name_of_province = {c["geoid"]: c["name"] for c in bounds["counties"]}

    cities, off_map, no_seat = [], [], []
    for code, m in lau["municipalities"].items():
        if m["population"] < MIN_POP and code not in CAPITALS:
            continue
        seat = seats.get(code)
        if not seat:
            no_seat.append(m["name"])
            continue
        x, y = proj(seat["lon"], seat["lat"])
        cell = grid.cell_at(x, y)
        if cell < 0:
            off_map.append(m["name"])
            continue
        name = official_name(m["name"])
        cities.append({
            "id": code,
            "name": DISPLAY_NAME.get(code, name),
            "full": name,
            "states": [],
            "metro": m["population"] >= MIN_POP,
            "capital": code == NATIONAL_CAPITAL,
            "x": round(x, 1),
            "y": round(y, 1),
            "cell": cell,
            "population": m["population"],
            "growth": growth(m["population"], m[before_key]),
            "growth_years": years,
            "counties": [],
            "pop_series": None,
        })
    cities.sort(key=lambda c: -c["population"])

    # Banner cells: on Spanish land, one city per cell where possible (bigger cities choose first). The community
    # and province come from the city's true position when it is on Spanish land, else from its banner cell.
    taken: set[int] = set()
    claimed: set[int] = set()
    snapped, moved, shared, no_econ, no_social = [], [], [], [], []
    for c in cities:
        true_cell = c["cell"]
        cell = true_cell
        if owner[cell] < 0:
            cell = nearest_land(grid, owner, cell, c["x"], c["y"], -1)
            if cell < 0:
                raise ValueError(f"{c['name']}: no Spanish land within reach of its position")
            snapped.append(c["name"])
        state = owner[cell]
        if cell in taken:
            alt = free_cell(grid, owner, taken, cell, c["x"], c["y"], state)
            if alt is None:
                shared.append(c["name"])
            else:
                cell = alt
                moved.append(c["name"])
        taken.add(cell)
        c["cell"] = cell
        where = true_cell if owner[true_cell] >= 0 else cell
        c["states"] = [abbr_of[world["states"][owner[where]]]]
        county = world["county"][where]
        c["counties"] = [world["counties"][county]] if county >= 0 else []
        province = name_of_province.get(c["counties"][0]) if c["counties"] else None
        c["full"] = f"{c['full']} ({province})" if province and province != c["full"] else c["full"]
        c["footprint"] = footprint(grid, world, cell, c["population"], claimed)
        claimed.update(c["footprint"])
        # Economy: the province's × the city's share of its population (same year as the LAU population).
        prov = prov_econ.get(c["counties"][0]) if c["counties"] else None
        if prov and prov["population"]:
            share = min(1.0, c["population"] / prov["population"])
        else:
            prov, share = None, 0.0
            no_econ.append(c["name"])
        c.update(economy(prov, share, gdp_year))
        c["economy_basis"] = {"province": c["counties"][0] if prov else None, "share": round(share, 4)}
        c["unemployment"] = paro.get(c["id"][:2])  # the province's rate
        c["median_income"] = income.get(c["id"], {}).get("per_household")  # the municipality's own mean
        if c["unemployment"] is None or c["median_income"] is None:
            no_social.append(c["name"])
        rent = rents.get(c["id"])
        c["median_rent"] = round(rent["rent"]) if rent else None
        c["rent_burden"] = (round(rent["rent"] * 12 / c["median_income"], 4)
                            if rent and c["median_income"] else None)
        m2 = appraisal.get(c["id"][:2])
        c["home_value"] = round(m2 * TYPICAL_HOME_M2, -2) if m2 else None
        c["housing_basis"] = {"rent_year": housing["rent_year"], "rent_kind": rent["kind"] if rent else None,
                              "rent_count": rent["count"] if rent else None, "eur_m2": m2,
                              "appraisal_period": housing["appraisal_period"]}
    add_ranks(cities)

    print(f"    {len(cities)} cities ({sum(c['metro'] for c in cities)} with {MIN_POP:,}+ inhabitants, the rest capitals)")
    for label, items in (
        ("off the map", off_map),
        ("without a GeoNames seat", no_seat),
        ("snapped off water/foreign cells", snapped),
        ("moved to a free neighbouring cell", moved),
        ("still sharing a cell", shared),
        ("without a province economy", no_econ),
        ("without unemployment or income", no_social),
    ):
        if items:
            print(f"    {len(items)} {label}: {', '.join(items[:8])}{' …' if len(items) > 8 else ''}")

    total = {"population": 0, "employed": None, "jobs": {}, "gdp": None}
    for prov in prov_econ.values():
        total = add(total, prov)
    munis = lau["municipalities"]
    pop_now = sum(m["population"] for m in munis.values())
    pop_before = sum(m[before_key] or 0 for m in munis.values())
    # Spain's household income: the municipalities' means weighted by population (ADRH has no national figure).
    weighted = [(income[c]["per_household"], m["population"]) for c, m in munis.items() if income.get(c, {}).get("per_household")]
    nation = {"population": pop_now, **economy(total, 1.0, gdp_year),
              "growth": growth(pop_now, pop_before), "growth_years": years}
    nation["unemployment"] = paro.get("00")
    nation["median_income"] = round(sum(v * w for v, w in weighted) / sum(w for _, w in weighted))
    # Spain's rent: the municipal medians weighted by the dwellings let (SERPAVI has no national median).
    let = [(r["rent"], r["count"]) for r in rents.values() if r["count"]]
    nation["median_rent"] = round(sum(v * w for v, w in let) / sum(w for _, w in let))
    nation["rent_burden"] = round(nation["median_rent"] * 12 / nation["median_income"], 4)
    nation["home_value"] = round(appraisal["00"] * TYPICAL_HOME_M2, -2) if appraisal.get("00") else None
    print(f"    Spain: {nation['employed']:,} workers ({emp_year}), GDP {CURRENCY}{nation['gdp'] / 1e9:,.0f} bn ({gdp_year}), "
          f"unemployment {nation['unemployment']:.1%}, income {CURRENCY}{nation['median_income']:,}/household, "
          f"growth {nation['growth']:+.1%} ({years[0]}-{years[1]})")
    write_web("cities.json", cities)
    write_web("nation.json", {
        "vintage": f"{lau['vintage']}; empleo de Eurostat ({emp_year}); paro: {paro_payload['vintage']}; "
                   f"{adrh_payload['vintage']}; {housing_payload['vintage']}",
        "housing_note": f"Alquiler: mediana mensual de las viviendas alquiladas del municipio (SERPAVI "
                        f"{housing['rent_year']}). Valor de la vivienda: una vivienda tipo de {TYPICAL_HOME_M2} m² al "
                        f"valor tasado medio de la provincia ({housing['appraisal_period']}); no hay dato por "
                        f"municipio. Esfuerzo del alquiler: alquiler × 12 ÷ renta media por hogar.",
        "year": lau["year"],
        "gdp_vintage": f"Eurostat, PIB de {gdp_year}",
        "currency": CURRENCY,
        "nation": nation,
        "yields": YIELDS_ES,
        "industries": INDUSTRIES,
        "gdp_industries": {},
    })


def check(web_dir) -> list[tuple[str, str]]:
    import json

    path = web_dir / "cities.json"
    if not path.exists():
        return [("NOTE", "cities.json not built")]
    cities = json.loads(path.read_text(encoding="utf-8"))
    try:
        states = json.loads((web_dir / "world.json").read_text(encoding="utf-8"))["states"]
        spanish = bool(states) and all(s["fips"].startswith("ES") for s in states)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        spanish = False
    if not spanish or not isinstance(cities, list):
        return [("NOTE", "not a map of Spain; Spanish city checks skipped")]
    out = []
    cells = [c["cell"] for c in cities]
    out.append(("PASS" if len(set(cells)) == len(cells) else "WARN", f"{len(cities)} cities, {len(set(cells))} distinct banner cells"))
    caps = {c["id"] for c in cities} & CAPITALS
    out.append(("PASS" if len(caps) >= 50 else "WARN", f"{len(caps)} provincial/regional capitals on the map"))
    return out
