"""Spain's tile improvements: motorways, main roads and railways on hex links, plus ports and airports.

Same output (infrastructure.json) and line rasterising as the US builder (infrastructure.py), with Spanish data:
Natural Earth 1:10m roads and rail clipped to Spain (they carry no country outside the US), Eurostat port tonnage
placed at the town each port is named after (GeoNames), and Eurostat airport passengers placed with OurAirports.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict

from ..core.geo import MapProjection, Shape, ShapeIndex
from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.region import REGION
from ..core.store import load_interim, load_interim_payload, write_web
from ..sources.geonames_es import fold
from .infrastructure import SITE_RINGS, links_of, sample_cells

REQUIRES = ["_world", "natural_earth_roads", "natural_earth", "osm_rail_hs", "eurostat_ports", "eurostat_airports", "geonames_es",
            REGION.boundaries, "cities.json"]
PRODUCES = ["infrastructure.json"]
REGIONS = ("spain",)

# Spain's Natural Earth network falls apart under the US map's rank filters (Barcelona's rail joins the rest only
# through rank 8-10 pieces), so every line is kept: rank only picks the class or tier.
MAJOR_MAX_SCALERANK = 99
RAIL_MAX_SCALERANK = 99
RAIL_MAIN_SCALERANK = 7
# Ids kept from the US map (the browser styles links by class index); names in Spanish.
ROAD_CLASSES = [{"id": "interstate", "name": "Autovía o autopista"}, {"id": "major", "name": "Carretera principal"}]
# Tier 2 is new to Spain (the browser draws it apart): the high-speed lines, from OpenStreetMap.
RAIL_TIERS = [{"id": "main", "name": "Línea principal"}, {"id": "secondary", "name": "Línea secundaria"},
              {"id": "high_speed", "name": "Alta velocidad"}]
HIGH_SPEED = 2
# Airport classes by share of Spain's passengers, the FAA's hub rule: 1%+, 0.25-1%, 0.05-0.25%, less.
HUBS = {"L": "Gran aeropuerto", "M": "Aeropuerto mediano", "S": "Aeropuerto pequeño", "N": "Aeropuerto regional"}
HUB_SHARES = [("L", 0.01), ("M", 0.0025), ("S", 0.0005)]
# Ports Eurostat names differently from the town (GeoNames) they are in.
PORT_TOWN = {
    "La Coruña": "A Coruña", "Pasajes": "Pasaia", "Villagarcía (de Arosa)": "Vilagarcía de Arousa",
    "Marín-Pontevedra": "Marín", "Las Palmas": "Las Palmas de Gran Canaria", "Palma de Mallorca": "Palma",
    "Castellón": "Castelló de la Plana", "Morro Jable": "Morro del Jable",
}

# Names shown in the game: the official current name where Eurostat keeps an older one.
PORT_NAME = {"La Coruña": "A Coruña", "Villagarcía (de Arosa)": "Vilagarcía de Arousa"}

# OurAirports names are in English ("Seville Airport"); these are Aena's names, by ICAO code.
AIRPORT_NAME = {
    "LEMD": "Aeropuerto Adolfo Suárez Madrid-Barajas", "LEBL": "Aeropuerto Josep Tarradellas Barcelona-El Prat",
    "LEPA": "Aeropuerto de Palma de Mallorca", "LEMG": "Aeropuerto de Málaga-Costa del Sol",
    "LEAL": "Aeropuerto de Alicante-Elche Miguel Hernández", "GCLP": "Aeropuerto de Gran Canaria",
    "GCTS": "Aeropuerto de Tenerife Sur", "LEVC": "Aeropuerto de Valencia", "LEZL": "Aeropuerto de Sevilla",
    "LEIB": "Aeropuerto de Ibiza", "GCRR": "Aeropuerto César Manrique-Lanzarote",
    "GCXO": "Aeropuerto de Tenerife Norte-Ciudad de La Laguna", "LEBB": "Aeropuerto de Bilbao",
    "GCFV": "Aeropuerto de Fuerteventura", "LEMH": "Aeropuerto de Menorca",
    "LEST": "Aeropuerto de Santiago-Rosalía de Castro", "LEGE": "Aeropuerto de Girona-Costa Brava",
    "LEAS": "Aeropuerto de Asturias", "GCLA": "Aeropuerto de La Palma", "LERS": "Aeropuerto de Reus",
    "LECO": "Aeropuerto de A Coruña", "LEGR": "Aeropuerto Federico García Lorca Granada-Jaén",
    "LEVX": "Aeropuerto de Vigo", "LEXJ": "Aeropuerto Seve Ballesteros-Santander",
    "LEMI": "Aeropuerto Internacional de la Región de Murcia", "LEJR": "Aeropuerto de Jerez",
    "LEAM": "Aeropuerto de Almería", "LEZG": "Aeropuerto de Zaragoza", "GEML": "Aeropuerto de Melilla",
    "LESO": "Aeropuerto de San Sebastián", "GCHI": "Aeropuerto de El Hierro", "LEVT": "Aeropuerto de Vitoria",
    "LEPP": "Aeropuerto de Pamplona", "LEVD": "Aeropuerto de Valladolid", "LEBG": "Aeropuerto de Burgos",
    "LELN": "Aeropuerto de León", "LEBZ": "Aeropuerto de Badajoz", "LELC": "Aeropuerto de San Javier",
    "LEHC": "Aeropuerto de Huesca-Pirineos", "LERJ": "Aeropuerto de Logroño-Agoncillo",
    "LECH": "Aeropuerto de Castellón", "LEDA": "Aeropuerto de Lleida-Alguaire", "LESA": "Aeropuerto de Salamanca",
    "GCGM": "Aeropuerto de La Gomera", "LEAB": "Aeropuerto de Albacete", "LEBA": "Aeropuerto de Córdoba",
    "LERL": "Aeropuerto de Ciudad Real", "LEMO": "Aeropuerto de Sevilla-Morón",
}


# OurAirports towns that are in English or not a municipality.
AIRPORT_CITY = {
    "Seville": "Sevilla", "Gran Canaria Island": "Gran Canaria", "Ibiza (Eivissa)": "Ibiza", "El Matorral": "Puerto del Rosario",
    "Mahón (Maó)": "Mahón", "Ranón": "Castrillón", "Sta Cruz de la Palma, La Palma Island": "Santa Cruz de La Palma",
    "El Hierro Island": "El Hierro", "Alava": "Vitoria",
}


def airport_name(icao: str, name: str) -> str:
    """Aena's name, or the English one turned into "Aeropuerto de …"."""
    if icao in AIRPORT_NAME:
        return AIRPORT_NAME[icao]
    base = name.removesuffix(" Airport").removesuffix(" International").strip()
    return f"Aeropuerto de {base}" if base else name


RULES = {
    "roads": "Carreteras de Natural Earth 1:10m dentro de España, tomadas cada 4 km y llevadas a enlaces entre "
             "centros de hexágono. Clase 0: autovías y autopistas. Clase 1: el resto de carreteras de Natural Earth "
             "(salvo pistas), donde no hay ya una autovía entre los mismos dos hexágonos. Es dibujo, no estadística: "
             "el trazado de Natural Earth es antiguo.",
    "rail": "Todos los ferrocarriles de Natural Earth 1:10m, recortados a España; línea principal = rango "
            f"{RAIL_MAIN_SCALERANK} o menos, secundaria el resto. Alta velocidad: las vías marcadas como tal en "
            "OpenStreetMap (highspeed=yes, de ancho internacional o ibérico), que sustituyen a la vía de Natural Earth "
            "por donde pasan.",
    "ports": "Los principales puertos de España por toneladas de mercancías (Eurostat), dibujados en la localidad "
             "que les da nombre.",
    "airports": "Los aeropuertos con tráfico regular por pasajeros (Eurostat), con su posición de OurAirports. "
                "Clases por su parte del total de pasajeros de España: grande 1% o más, mediano 0,25%, pequeño 0,05%.",
}


def route_name(local: str | None) -> str | None:
    """'A7' → 'A-7', 'AP7' → 'AP-7', 'N634' → 'N-634'; anything else as is."""
    if not local:
        return None
    m = re.fullmatch(r"([A-Z]{1,3})(\d+)", local.replace("-", "").replace(" ", ""))
    return f"{m.group(1)}-{m.group(2)}" if m else local


def route_key(name: str):
    m = re.fullmatch(r"([A-Z]+)-(\d+)", name)
    order = {"AP": 0, "A": 1, "M": 2, "N": 3}
    return (order.get(m.group(1), 9), int(m.group(2))) if m else (10, name)


def rasterise(grid, proj, owner, lines, keep):
    """Every neighbouring-cell link the lines cross, on Spanish land (not into a neighbouring country)."""
    for line in lines:
        pts = [proj(lon, lat) for lon, lat in line]
        for run in sample_cells(grid, pts, keep):
            for a, b in links_of(grid, run):
                if owner[a] == -2 or owner[b] == -2 or (owner[a] < 0 and owner[b] < 0):
                    continue
                yield a, b


def build_roads(grid, proj, owner, ne, keep):
    cls_of = defaultdict(lambda: 9)
    names = defaultdict(Counter)
    for f in ne["roads"]:
        sr = f["scalerank"] if f["scalerank"] is not None else 99
        if f["expressway"]:
            cls = 0
        elif sr <= MAJOR_MAX_SCALERANK and f["type"] != "Track":
            cls = 1
        else:
            continue
        name = route_name(f.get("local"))
        for a, b in rasterise(grid, proj, owner, f["lines"], keep):
            if cls < cls_of[(a, b)]:
                cls_of[(a, b)] = cls
                names[(a, b)].clear()
            if cls == cls_of[(a, b)] and name:
                names[(a, b)][name] += 1
    return [[a, b, cls, min(names[(a, b)], key=route_key) if names[(a, b)] else None]
            for (a, b), cls in sorted(cls_of.items())]


def build_rail(grid, proj, owner, ne, keep, high_speed=()):
    tier_of = {}
    hs = set()
    for f in high_speed:
        hs.update(rasterise(grid, proj, owner, [f["line"]], keep))
    for f in ne["rail"]:
        sr = f["scalerank"] if f["scalerank"] is not None else 99
        if sr > RAIL_MAX_SCALERANK:
            continue
        tier = 0 if sr <= RAIL_MAIN_SCALERANK else 1
        for a, b in rasterise(grid, proj, owner, f["lines"], keep):
            tier_of[(a, b)] = min(tier, tier_of.get((a, b), 9))
    for link in hs:  # a high-speed line takes over the hex link from Natural Earth's track
        tier_of[link] = HIGH_SPEED
    return [[a, b, t] for (a, b), t in sorted(tier_of.items())]


def land_arcs(grid: HexGrid, owner: list, cell: int) -> int:
    """How many separate stretches of land surround a hex: 1 on a straight coast, 2+ in a channel (ría, strait)."""
    nb = grid.neighbours(cell)
    if len(nb) < 6:
        return 0  # map edge
    land = [owner[n] >= 0 for n in nb]  # neighbours come in order around the hex
    return sum(1 for k in range(6) if land[k] and not land[k - 1])


def drop_sea_stubs(links: list, owner: list, grid: HexGrid) -> tuple[list, int]:
    """Links into a water hex are kept only where that hex is a crossing: linked to at least two land hexes and a
    channel with land on separate sides (a bridge over a ría or a bay, such as Rande or Cádiz). The US map keeps any
    link with one end on land; on Spain's jagged coasts that drew roads running along the shore out over the sea.
    Where a dropped water hex joined two land hexes that are neighbours, they are linked directly instead."""
    shores: dict[int, set] = defaultdict(set)
    for a, b, *_ in links:
        if owner[a] < 0 <= owner[b]:
            shores[a].add(b)
        elif owner[b] < 0 <= owner[a]:
            shores[b].add(a)
    bridge = {c for c, s in shores.items() if len(s) >= 2 and land_arcs(grid, owner, c) >= 2}
    kept = [l for l in links if all(owner[c] >= 0 or c in bridge for c in l[:2])]
    have = {(l[0], l[1]) for l in kept}
    attrs = {}
    for l in links:  # the attributes (class, name) of the links into each dropped water hex
        for c in l[:2]:
            if owner[c] < 0 and c not in bridge:
                attrs.setdefault(c, l[2:])
    for c, s in shores.items():
        if c in bridge:
            continue
        land = sorted(s)
        for i, a in enumerate(land):
            for b in land[i + 1:]:
                if b in grid.neighbours(a) and (a, b) not in have:
                    kept.append([a, b, *attrs[c]])
                    have.add((a, b))
    kept.sort()
    return kept, len(links) - len(kept)


class Locator:
    """A site's land cell (or the nearest within SITE_RINGS hexes), its province, community and city."""

    def __init__(self, world, grid, proj, abbr_of, cities):
        self.grid, self.proj, self.owner = grid, proj, world["owner"]
        self.county, self.geoids = world["county"], world["counties"]
        self.abbrs = [abbr_of.get(f) for f in world["states"]]
        self.city_of = {}
        for c in sorted(cities, key=lambda c: c["population"]):  # bigger cities win shared cells
            for cell in c["footprint"]:
                self.city_of[cell] = c["id"]

    def land_cell(self, x, y):
        cell = self.grid.cell_at(x, y)
        if cell < 0 or self.owner[cell] >= 0:
            return cell
        seen, frontier = {cell}, [cell]
        for _ in range(SITE_RINGS):
            ring = list(dict.fromkeys(n for c in frontier for n in self.grid.neighbours(c) if n not in seen))
            seen.update(ring)
            land = [n for n in ring if self.owner[n] >= 0]
            if land:
                return min(land, key=lambda n: math.dist(self.grid.center(*self.grid.col_row(n)), (x, y)))
            frontier = ring
        return -1

    def place(self, lon, lat) -> dict | None:
        x, y = self.proj(lon, lat)
        cell = self.land_cell(x, y)
        if cell < 0:
            return None
        ci = self.county[cell]
        return {"x": round(x, 1), "y": round(y, 1), "cell": cell, "county": self.geoids[ci] if ci >= 0 else None,
                "cbsa": self.city_of.get(cell), "state": self.abbrs[self.owner[cell]]}


def build() -> None:
    world = load_interim("_world")
    grid, proj, owner = HexGrid(**world["grid"]), MapProjection(**world["projection"]), world["owner"]
    ne_payload = load_interim_payload("natural_earth_roads")
    ne = ne_payload["data"]
    foreign = load_interim("natural_earth")["countries"]
    foreign_idx = ShapeIndex([Shape([[proj(lon, lat) for lon, lat in r] for r in c["rings"]]) for c in foreign],
                             cell_km=100)

    def keep(x, y):
        return foreign_idx.locate(x, y) < 0

    roads, road_stubs = drop_sea_stubs(build_roads(grid, proj, owner, ne, keep), owner, grid)
    hs_payload = load_interim_payload("osm_rail_hs")
    rail, rail_stubs = drop_sea_stubs(build_rail(grid, proj, owner, ne, keep, hs_payload["data"]["lines"]), owner, grid)
    print(f"    links over the sea: {road_stubs} road and {rail_stubs} rail links fewer (dropped, or rerouted on land)")

    bounds = load_interim(REGION.boundaries)
    cities = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
    loc = Locator(world, grid, proj, {s["fips"]: s["abbr"] for s in bounds["states"]}, cities)
    places = load_interim("geonames_es")["places"]

    ports_payload = load_interim_payload("eurostat_ports")
    ports, unplaced = [], []
    for rank, p in enumerate(ports_payload["data"]["ports"], 1):
        town = places.get(fold(PORT_TOWN.get(p["name"], p["name"])))
        at = loc.place(town[0], town[1]) if town else None
        if at is None:
            unplaced.append(p["name"])
            continue
        ports.append({"id": p["id"], "name": PORT_NAME.get(p["name"], p["name"]), "type": "coastal", "rank": rank, "tons": p["tonnes"],
                      "domestic": None, "foreign": None, "imports": None, "exports": None, "year": p["year"], **at})

    air_payload = load_interim_payload("eurostat_airports")
    total = sum(a["passengers"] for a in air_payload["data"]["airports"])
    airports = []
    for a in air_payload["data"]["airports"]:
        at = loc.place(a["lon"], a["lat"])
        if at is None:
            unplaced.append(a["id"])
            continue
        share = a["passengers"] / total
        hub = next((h for h, s in HUB_SHARES if share >= s), "N")
        airports.append({"id": a["iata"] or a["id"], "icao": a["id"], "name": airport_name(a["id"], a["name"]), "city": AIRPORT_CITY.get(a["city"], a["city"]), "hub": hub,
                         # "enplanements" is the field the browser reads; here it holds passengers (arrivals + departures)
                         "enplanements": a["passengers"], "enplanements_prev": a["passengers_prev"],
                         "cargo_lbs": None, "year": a["year"], **at})

    write_web("infrastructure.json", {
        "version": 1,
        "vintage": {"roads": ne_payload["vintage"], "rail": f"{ne_payload['vintage']}; alta velocidad: {hs_payload['vintage']}", "ports": ports_payload["vintage"],
                    "airports": air_payload["vintage"]},
        "sources": ["natural_earth_roads", "osm_rail_hs", "eurostat_ports", "eurostat_airports"],
        "rules": RULES,
        "road_classes": ROAD_CLASSES,
        "rail_tiers": RAIL_TIERS,
        "hubs": HUBS,
        "units": {"ports": "t", "airports": "passengers"},  # metric tonnes; passengers, not boardings
        "roads": roads,
        "rail": rail,
        "ports": ports,
        "airports": airports,
    })
    land = sum(1 for o in owner if o >= 0)
    road_cells = {c for a, b, *_ in roads for c in (a, b) if owner[c] >= 0}
    n0 = sum(1 for r in roads if r[2] == 0)
    print(f"    roads: {n0} motorway + {len(roads) - n0} main-road links on {len(road_cells)} of {land} land hexes; "
          f"rail: {len(rail)} links; {len(ports)} ports, {len(airports)} airports")
    if unplaced:
        print(f"    ! not placed: {unplaced}")
