"""resources.json for Spain: the large power plants and the wind and solar clusters, from OpenStreetMap.

* Single plants: nuclear (every one in service), pumped-storage and conventional hydro, and thermal plants burning gas
  or oil, each above a size threshold.
* Wind, solar photovoltaic and solar thermal are many small plants: their capacity is summed per hex and a hex is
  shown when its total passes a threshold.
* Coal plants are left out: Spain has closed nearly all of them since 2019, and OpenStreetMap does not mark which of
  the few left still burn coal.
* There are no mines yet: OpenStreetMap's mines in Spain are mostly historic, and there is no open list of the active
  ones with positions.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.region import REGION
from ..core.store import load_interim, load_interim_payload, write_web
from .infrastructure_es import Locator

REQUIRES = ["_world", "osm_power", REGION.boundaries, "cities.json"]
PRODUCES = ["resources.json"]
REGIONS = ("spain",)

SRC = "osm_power"
PLANT_MIN = {"hydro": 150, "pumped_storage": 200, "thermal": 300}  # MW, single plants
CLUSTER_MIN = {"wind": 100, "solar": 100, "solar_thermal": 50}     # MW summed per hex
THERMAL_FUELS = {"gas", "oil", "diesel"}
CLOSED = re.compile(r"cerrad|desmantel|antigua", re.I)

CLUSTER = ("Se suma la potencia de todas las plantas de cada hexágono (un parque grande se registra a menudo como "
           "varias plantas)")
OSM_NOTE = "Potencia según OpenStreetMap; las plantas sin potencia anotada no cuentan."


def _t(id_, name, emoji, color, desc, icon=None):
    return {"id": id_, "name": name, "category": "energy", "emoji": emoji, "icon": icon or f"r-{id_}", "color": color,
            "unit": "MW", "description": desc, "source": SRC}


TYPES = [
    _t("nuclear", "Central nuclear", "☢️", "#e8d44d",
       "Todas las centrales nucleares en funcionamiento. El valor es la potencia de la central (todos sus reactores). "
       "Las cerradas (Garoña, Zorita) y Lemóniz, que nunca funcionó, no aparecen."),
    _t("hydro", "Central hidroeléctrica", "💧", "#3fa7d6",
       f"Centrales hidroeléctricas de al menos {PLANT_MIN['hydro']} MW (sin contar las de bombeo). {OSM_NOTE}"),
    _t("pumped_storage", "Central de bombeo", "🔄", "#2f7fb8",
       f"Centrales hidroeléctricas de bombeo de al menos {PLANT_MIN['pumped_storage']} MW: suben agua a un embalse "
       f"cuando sobra electricidad y la turbinan cuando falta, como una gran batería. {OSM_NOTE}"),
    _t("gas_plant", "Central térmica (gas o fuel)", "⚡", "#f08a24",
       f"Centrales de ciclo combinado de gas y centrales de fuel o gasóleo (estas, sobre todo en las islas) de al "
       f"menos {PLANT_MIN['thermal']} MW. Las de carbón no se incluyen: España ha cerrado casi todas desde 2019. "
       f"{OSM_NOTE}"),
    _t("wind", "Parques eólicos", "🌬️", "#9fd8cb",
       f"Potencia eólica, dibujada donde un hexágono suma al menos {CLUSTER_MIN['wind']} MW. {CLUSTER}. {OSM_NOTE}"),
    _t("solar", "Plantas fotovoltaicas", "☀️", "#ffc93c",
       f"Potencia solar fotovoltaica en suelo, dibujada donde un hexágono suma al menos {CLUSTER_MIN['solar']} MW "
       f"(no incluye los tejados). {CLUSTER}. {OSM_NOTE}"),
    _t("solar_thermal", "Centrales termosolares", "🔆", "#e0703a",
       f"Centrales solares de concentración (espejos que calientan un fluido y mueven una turbina), dibujadas donde "
       f"un hexágono suma al menos {CLUSTER_MIN['solar_thermal']} MW. España es uno de los países con más potencia "
       f"de este tipo. {CLUSTER}. {OSM_NOTE}", icon="r-solar"),
]
RANK = {t["id"]: i for i, t in enumerate(TYPES)}
SUMMARY_NOTE = ("Solo las centrales del mapa: cada tipo tiene un tamaño mínimo (ver su descripción) y las plantas sin "
                "potencia anotada en OpenStreetMap no cuentan, así que no es toda la potencia instalada de una "
                "comunidad ni de España.")


def classify(p: dict) -> str | None:
    t = p["tags"]
    if t.get("disused") or t.get("disused:power") or t.get("abandoned") or t.get("end_date") \
            or CLOSED.search(t.get("name", "")):
        return None
    fuels = set((t.get("plant:source") or "").split(";"))
    method = t.get("plant:method", "")
    if "nuclear" in fuels:
        return "nuclear"
    if "hydro" in fuels:
        return "pumped_storage" if "pumped" in method else "hydro"
    if "solar" in fuels:
        return "solar_thermal" if method == "thermal" else "solar"
    if "wind" in fuels:
        return "wind"
    if fuels & THERMAL_FUELS:
        return "gas_plant"
    return None


def _detail(t: dict) -> str:
    bits = [t.get("operator")]
    if t.get("start_date"):
        bits.append(f"desde {t['start_date'][:4]}")
    return " · ".join(b for b in bits if b)


def build() -> None:
    world = load_interim("_world")
    grid, proj = HexGrid(**world["grid"]), MapProjection(**world["projection"])
    payload = load_interim_payload(SRC)
    bounds = load_interim(REGION.boundaries)
    cities = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
    loc = Locator(world, grid, proj, {s["fips"]: s["abbr"] for s in bounds["states"]}, cities)

    items, clusters, off_map = [], defaultdict(list), 0
    for p in payload["data"]["plants"]:
        kind = classify(p)
        if not kind or not p["mw"]:
            continue
        at = loc.place(p["lon"], p["lat"])
        if not at:
            off_map += 1
            continue
        if kind in CLUSTER_MIN:
            clusters[(kind, at["cell"])].append((p, at))
            continue
        need = {"nuclear": 0, "hydro": PLANT_MIN["hydro"], "pumped_storage": PLANT_MIN["pumped_storage"],
                "gas_plant": PLANT_MIN["thermal"]}[kind]
        if p["mw"] < need or (kind == "nuclear" and p["mw"] < 100):
            continue
        t = p["tags"]
        items.append({"type": kind, "name": t.get("name") or "Central sin nombre", "x": at["x"], "y": at["y"],
                      "cell": at["cell"], "value": round(p["mw"]), "detail": _detail(t), "state": at["state"],
                      "cbsa": at["cbsa"], "osm": p["osm"]})

    for (kind, cell), group in clusters.items():
        total = sum(p["mw"] for p, _ in group)
        if total < CLUSTER_MIN[kind]:
            continue
        group.sort(key=lambda g: -g[0]["mw"])
        top, at = group[0]
        name = top["tags"].get("name") or TYPES[RANK[kind]]["name"]
        x, y = (round(v, 1) for v in grid.center(*grid.col_row(cell)))
        items.append({"type": kind, "name": name + (f" y {len(group) - 1} más" if len(group) > 1 else ""),
                      "x": x, "y": y, "cell": cell, "value": round(total),
                      "detail": f"{len(group)} planta{'s' if len(group) > 1 else ''} en el hexágono",
                      "state": at["state"], "cbsa": at["cbsa"]})

    items.sort(key=lambda it: (RANK[it["type"]], -(it["value"] or 0)))
    present = {it["type"] for it in items}
    types = [t for t in TYPES if t["id"] in present]
    write_web("resources.json", {"types": types, "items": items, "summary": summarize(items, types),
                                 "vintage": payload["vintage"]})
    by = defaultdict(lambda: [0, 0])
    for it in items:
        by[it["type"]][0] += 1
        by[it["type"]][1] += it["value"]
    print("    " + ", ".join(f"{k} {n} ({v / 1000:.1f} GW)" for k, (n, v) in by.items()) + f"; {off_map} off the map")


def summarize(items: list[dict], types: list[dict]) -> dict:
    national = {t["id"]: {"count": 0, "value": 0, "unit": t["unit"]} for t in types}
    states: dict[str, dict] = {}
    for it in items:
        for row in (national[it["type"]],
                    *([states.setdefault(it["state"], {}).setdefault(it["type"], {"count": 0, "value": 0, "unit": "MW"})]
                      if it["state"] else [])):
            row["count"] += 1
            row["value"] += it["value"]
    return {"note": SUMMARY_NOTE, "national": national, "states": dict(sorted(states.items()))}


def check(web_dir) -> list[tuple[str, str]]:
    from pathlib import Path
    path = Path(web_dir) / "resources.json"
    if not path.exists():
        return [("NOTE", "resources.json not built")]
    doc = json.loads(path.read_text(encoding="utf-8"))
    ids = {t["id"] for t in doc["types"]}
    bad = [it for it in doc["items"] if it["type"] not in ids or not isinstance(it.get("cell"), int)]
    if bad:
        return [("FAIL", f"resources.json: {len(bad)} items with an unknown type or no cell")]
    return [("PASS", f"resources.json: {len(doc['items'])} sites of {len(ids)} types")]
