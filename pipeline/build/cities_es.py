"""Spain's cities: municipalities of 50,000+ inhabitants and every provincial and regional capital.

The US map's cities are metro areas; here a city is one municipality (Madrid, Móstoles and Getafe are three cities),
since Spain has no metro-area statistics for every city. Each is drawn at its town (GeoNames seat), with its LAU
population. The economy (employment, GDP, yields) comes in a later step, so those fields are null for now.
Also writes nation.json with Spain's total population.
"""

from __future__ import annotations

import math

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.region import REGION
from ..core.store import load_interim, load_interim_payload, write_web
from .cities import add_ranks, free_cell, nearest_land, ring_search
from .yields import GDP_INDUSTRIES, INDUSTRY_LINES, YIELDS

REQUIRES = ["_world", "gisco_lau", "geonames_es", REGION.boundaries]
PRODUCES = ["cities.json", "nation.json"]
REGIONS = ("spain",)

MIN_POP = 50_000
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
    lau_payload = load_interim_payload("gisco_lau")
    lau = lau_payload["data"]
    seats = load_interim("geonames_es")["seats"]
    bounds = load_interim(REGION.boundaries)
    proj = MapProjection(**world["projection"])
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    abbr_of = {s["fips"]: s["abbr"] for s in bounds["states"]}
    name_of_province = {c["geoid"]: c["name"] for c in bounds["counties"]}

    empty_economy = {
        "employed": None, "yields": {y["key"]: None for y in YIELDS}, "jobs": {k: None for k in INDUSTRY_LINES},
        "median_income": None, "median_rent": None, "home_value": None, "unemployment": None, "rent_burden": None,
        "gdp": None, "gdp_year": None,
    }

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
            off_map.append(m["name"])  # Canarias: not on this map yet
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
            **empty_economy,
            "growth": None,
            "growth_years": None,
            "counties": [],
            "pop_series": None,
        })
    cities.sort(key=lambda c: -c["population"])

    # Banner cells: on Spanish land, one city per cell where possible (bigger cities choose first). The community
    # and province come from the city's true position when it is on Spanish land, else from its banner cell.
    taken: set[int] = set()
    claimed: set[int] = set()
    snapped, moved, shared = [], [], []
    for c in cities:
        true_cell = c["cell"]
        cell = true_cell
        if owner[cell] < 0:
            cell = nearest_land(grid, owner, cell, c["x"], c["y"], -1)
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
    add_ranks(cities)

    print(f"    {len(cities)} cities ({sum(c['metro'] for c in cities)} with {MIN_POP:,}+ inhabitants, the rest capitals)")
    for label, items in (
        ("off the map (Canarias)", off_map),
        ("without a GeoNames seat", no_seat),
        ("snapped off water/foreign cells", snapped),
        ("moved to a free neighbouring cell", moved),
        ("still sharing a cell", shared),
    ):
        if items:
            print(f"    {len(items)} {label}: {', '.join(items[:8])}{' …' if len(items) > 8 else ''}")

    nation = {"population": sum(m["population"] for m in lau["municipalities"].values()), **empty_economy,
              "growth": None, "growth_years": None}
    write_web("cities.json", cities)
    write_web("nation.json", {
        "vintage": lau_payload["vintage"],
        "year": lau["year"],
        "gdp_vintage": "",
        "nation": nation,
        "yields": YIELDS,
        "industries": {k: label for k, (_, label) in INDUSTRY_LINES.items()},
        "gdp_industries": GDP_INDUSTRIES,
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
