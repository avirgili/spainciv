"""Spain's wonders (wonders.json): the national parks and the World Heritage sites, from Wikidata.

Two rules: `national_park` (every national park on the map, ranked by yearly visitors where Wikidata has them) and
`world_heritage` (every UNESCO World Heritage site in Spain that is not already a national park, ranked by year of
inscription). A park's `cells` approximate its land: the land hexes within a circle of its area around its point
(its real outline is not in the data yet). Each wonder gets a `motif` (the sprite on its plinth) picked by hand.
"""

from __future__ import annotations

import json
import math
import re

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.region import REGION
from ..core.store import load_interim, load_interim_payload, write_web
from .cities import ring_search
from .infrastructure_es import Locator

REQUIRES = ["_world", "wikidata_es", REGION.boundaries, "cities.json"]
PRODUCES = ["wonders.json"]
REGIONS = ("spain",)

HEX_AREA_FACTOR = 1.5 * math.sqrt(3)
# Areas Wikidata gets wrong (km²): Caldera de Taburiente has 4,690 ha, recorded as 4.7.
AREA_FIX = {"Q23988114": 46.9}
# Years Wikidata takes from an earlier protection: Sierra de las Nieves was a natural park in 1989, national in 2021.
FOUNDED_FIX = {"Q1420336": 2021}
# UNESCO ids of the natural World Heritage sites (the rest are cultural or mixed, drawn as landmarks).
NATURAL_WHS = {"773", "1133"}
# What stands on each wonder's plinth (render/art/sites.js WONDER_MOTIFS), by UNESCO id or by a word of the park's name.
WHS_MOTIF = {
    "310": "carved", "311": "arch", "312": "mission", "313": "quarter", "314": "rotunda", "316": "mission",
    "318": "mission", "320": "spire", "347": "mission", "348": "quarter", "378": "spire", "379": "quarter",
    "381": "quarter", "383": "mission", "384": "quarter", "417": "coast", "518": "mission", "522": "quarter",
    "664": "arch", "665": "mission", "669": "memorial", "773": "peak", "781": "quarter", "782": "brickhall",
    "803": "canyon", "804": "brickhall", "805": "mission", "866": "carved", "874": "carved", "875": "arch",
    "876": "rotunda", "929": "quarter", "930": "forest", "987": "quarter", "988": "mission", "989": "mound",
    "1044": "rotunda", "1133": "forest", "1217": "bridge", "1312": "coast", "1313": "mound", "1371": "peak",
    "1501": "mound", "1528": "mound", "1560": "arch", "1578": "carved", "1618": "obelisk",
}
# Short names for the long official ones (map plates and lists); the rest use their full name.
WHS_SHORT = {
    "312": "Prerrománico asturiano", "314": "Alhambra", "318": "El Escorial", "320": "Obras de Gaudí",
    "347": "Santiago de Compostela", "348": "Ávila", "378": "Mudéjar de Aragón", "379": "Toledo", "381": "Salamanca",
    "383": "Catedral y Alcázar de Sevilla", "384": "Cáceres", "522": "Úbeda y Baeza", "664": "Mérida romana",
    "665": "Monasterio de Guadalupe", "669": "Camino de Santiago", "773": "Monte Perdido", "781": "Cuenca",
    "804": "Palau de la Música y Sant Pau", "805": "San Millán de la Cogolla", "866": "Siega Verde",
    "874": "Arte rupestre levantino", "875": "Tarraco", "876": "Alcalá de Henares", "929": "La Laguna",
    "988": "Románico del Valle de Bohí", "989": "Atapuerca", "1044": "Aranjuez", "1133": "Hayedos primarios",
    "1217": "Puente de Vizcaya", "1313": "Almadén", "1371": "Serra de Tramuntana", "1501": "Dólmenes de Antequera",
    "1528": "Menorca talayótica", "1618": "Paseo del Prado y el Retiro",
}
# Inscription years Wikidata lacks (UNESCO's list): Ibiza, Paseo del Prado y el Retiro.
WHS_YEAR = {"417": 1999, "1618": 2021}
PARK_MOTIF = [
    ("Teide", "peak"), ("Timanfaya", "geyser"), ("Taburiente", "peak"), ("Garajonay", "forest"),
    ("Doñana", "coast"), ("Picos", "peak"), ("Ordesa", "canyon"), ("Aigüestortes", "peak"), ("Sierra Nevada", "peak"),
    ("Guadarrama", "peak"), ("Cabañeros", "forest"), ("Monfragüe", "canyon"), ("Daimiel", "dam"),
    ("Atlánticas", "coast"), ("Cabrera", "coast"), ("Nieves", "forest"),
]

RULES = [
    {"id": "national_park", "kind": "natural", "kinds": ["natural"],
     "text": "Los 16 Parques Nacionales de España, ordenados por año de declaración. Los visitantes, cuando Wikidata "
             "los tiene, son de años distintos. Su superficie en el mapa es aproximada: un círculo de su área "
             "alrededor de su posición."},
    {"id": "world_heritage", "kind": "landmark", "kinds": ["landmark", "natural"],
     "text": "Todos los sitios de Patrimonio de la Humanidad de la UNESCO en España (salvo los que ya son Parque "
             "Nacional), ordenados por año de inscripción. Los sitios en serie o compartidos con otros países se "
             "dibujan en una de sus partes españolas."},
]


PARK_PREFIX = re.compile(r"^parque nacional (y natural )?(mar[ií]timo-terrestre )?(del? )?(la |las |los )?", re.I)


def short_name(name: str) -> str:
    """"Parque Nacional Marítimo-Terrestre de las Islas Atlánticas" -> "Islas Atlánticas"."""
    rest = PARK_PREFIX.sub("", name)
    return rest[:1].upper() + rest[1:]


def park_cells(grid: HexGrid, owner: list, cell: int, area_km2: float | None) -> list[int] | None:
    hex_area = HEX_AREA_FACTOR * grid.radius ** 2
    if not area_km2 or area_km2 < 2 * hex_area:
        return None
    r_km = math.sqrt(area_km2 / math.pi)
    cx, cy = grid.center(*grid.col_row(cell))
    rings = int(r_km / (math.sqrt(3) * grid.radius)) + 1
    cells = [c for _, c in ring_search(grid, cell, rings)
             if owner[c] >= 0 and math.dist(grid.center(*grid.col_row(c)), (cx, cy)) <= r_km]
    return sorted(cells) if len(cells) > 1 else None


def build() -> None:
    world = load_interim("_world")
    grid, proj, owner = HexGrid(**world["grid"]), MapProjection(**world["projection"]), world["owner"]
    payload = load_interim_payload("wikidata_es")
    wd = payload["data"]
    bounds = load_interim(REGION.boundaries)
    cities = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
    loc = Locator(world, grid, proj, {s["fips"]: s["abbr"] for s in bounds["states"]}, cities)

    wonders, skipped = [], []
    # --- national parks ---
    parks = []
    for p in wd["national_parks"]:
        at = loc.place(*p["point"]) if p["point"] else None
        if at is None:
            skipped.append(p["name"])
            continue
        year = max(p["visits"]) if p["visits"] else None
        p["area_km2"] = AREA_FIX.get(p["id"], p["area_km2"])
        p["founded"] = FOUNDED_FIX.get(p["id"], p["founded"])
        motif = next((m for word, m in PARK_MOTIF if word in p["name"]), None)
        parks.append({
            "id": f"pn-{p['id']}", "name": p["name"], "short": short_name(p["name"]), "kind": "natural",
            "rule": "national_park", "curated": False, "motif": motif,
            "metrics": {"visits": p["visits"][year] if year else None, "year": int(year) if year else None,
                        "area_km2": p["area_km2"], "founded": p["founded"], "unit_type": None},
            **at, "cells": park_cells(grid, owner, at["cell"], p["area_km2"]),
        })
    # Ranked by year of declaration: Wikidata's visitor counts cover few parks and different years.
    parks.sort(key=lambda w: (w["metrics"]["founded"] or 9999, w["name"]))
    for k, w in enumerate(parks, 1):
        w["rank"] = k
    # --- World Heritage sites ---
    sites = []
    for s in wd["world_heritage"]:
        if "parque nacional" in s["name"].lower():
            continue  # a national park already holds it
        at = None
        for lon, lat in s["points"] + s["parts"]:  # the main entry's point, else a Spanish part's
            at = loc.place(lon, lat)
            if at is not None and owner[at["cell"]] >= 0:
                break
        if at is None:
            skipped.append(s["name"])
            continue
        name = s["name"][:1].upper() + s["name"][1:]
        sites.append({
            "id": f"whs-{s['id']}", "name": name, "short": WHS_SHORT.get(s["id"], name),
            "kind": "natural" if s["id"] in NATURAL_WHS else "landmark",
            "rule": "world_heritage", "curated": False, "motif": WHS_MOTIF.get(s["id"]),
            "metrics": {"inscribed": s["year"] or WHS_YEAR.get(s["id"]), "unesco_id": s["id"]}, **at, "cells": None,
        })
    sites.sort(key=lambda w: (w["metrics"]["inscribed"] or 9999, w["name"]))
    for k, w in enumerate(sites, 1):
        w["rank"] = k
    wonders = parks + sites

    visits = [w["metrics"]["visits"] for w in parks if w["metrics"]["visits"]]
    years = [w["metrics"]["year"] for w in parks if w["metrics"]["year"]]
    write_web("wonders.json", {
        "version": 1,
        "vintage": {"parks": payload["vintage"], "landmarks": payload["vintage"]},
        "sources": ["wikidata_es"],
        "rules": RULES,
        "national": {"park_visits": sum(visits) if visits else None, "park_visits_year": max(years) if years else None,
                     "parks_with_visits": len(visits)},
        "wonders": wonders,
    })
    print(f"    {len(parks)} national parks ({len(visits)} with visitors), {len(sites)} World Heritage sites; "
          f"not placed: {skipped}")
