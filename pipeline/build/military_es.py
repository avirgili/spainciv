"""military.json for Spain: the armed forces' installations and training grounds, from OpenStreetMap.

* Which areas count: every named military area in osm_military, except what is not a base of the armed forces
  (Guardia Civil and police posts, Defence offices, shipyards, research centres, sports and social clubs, hospitals,
  prisons) and what is historic or disused (old forts, coastal batteries, bunkers).
* Branch (component): from the OSM tags (military=airfield / naval_base, military_service) and the name ("Base
  Aérea", "Arsenal", "Infantería de Marina", "Legión" …); anything else is the Army, by far the largest landholder.
* Several outlines with the same name are one installation (their areas add up); an area drawn inside a bigger one
  is one of its `parts`.
* Tier: by the land inside the outline (Spain publishes no headcount per base), plus a short list of flagship bases
  that hold little land for their weight (the naval arsenals, the air bases of Torrejón and Gando, the Army's
  headquarters bases).
* Ranges: the training and firing grounds of 40 km² or more, drawn as restricted ground on the hexes they cover.
* Garrison cities: a city whose hexes (or the ring around them) hold a major installation (4 points) or bases (1 point each): garrison from 4
  points, fortress from 8. Spain publishes no troops by place of residence, so there is no headcount test.
"""

from __future__ import annotations

import json
import math
import re

from ..core.geo import MapProjection, ring_contains
from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.region import REGION
from ..core.store import load_interim, load_interim_payload, write_web
from .cities import ring_search
from .infrastructure_es import Locator

REQUIRES = ["_world", "osm_military", REGION.boundaries, "cities.json"]
PRODUCES = ["military.json"]
REGIONS = ("spain",)

COMPONENTS = [
    {"id": "army", "name": "Ejército de Tierra"},
    {"id": "navy", "name": "Armada"},
    {"id": "air_force", "name": "Ejército del Aire y del Espacio"},
    {"id": "marines", "name": "Infantería de Marina"},
    {"id": "other", "name": "Defensa (órganos conjuntos y UME)"},
]
# Not a base of the armed forces (by OSM military=* value, then by name).
SKIP_KINDS = {"office", "sports_centre", "bunker", "checkpoint", "hospital", "obstacle_course", "trench", "nuclear_explosion_site"}
SKIP_NAME = re.compile(
    r"guardia civil|casa[- ]cuartel|polic|ertzaintza|polizia|mossos|delegaci|navantia|centro europeo|aeroespacial|"
    r"inteligencia|museo|antig|ruina|castillo|castell|^bater|bater[ií]as? (de costa|do|militar|j\d)|^fuerte\b|"
    r"fortí|^fortaleza|búnker|bunker|nido|airsof|paintball|"
    r"deportiv|social|residencia|club\b|hospital|prisi[oó]n|cementerio|vivienda|colegio|farmacia|economato|"
    r"yeguada|cría caballar|finca|cortijo|refugio|abandonad|^cuartel de la guardia",
    re.I)
MARINES = re.compile(r"infanter[ií]a de marina|infantaría de mariña|tercio de armada|tercio (del )?(norte|sur|levante)", re.I)
NAVY = re.compile(r"naval|arsenal|armada|\bmarina\b|mariña|itsas|carraca|rota\b|submarin|hidrogr|comandancia de marina", re.I)
AIR = re.compile(r"a[ée]re[ao]|aèria|\baire\b|aer[oó]dromo|escuadr[oó]n|\bala\s?\d|radar|bardenas|torrej[oó]n|gando|getafe", re.I)
ARMY_AIR = re.compile(r"famet|helic[oó]pter|coronel mat[eé]|almagro|agoncillo|b[ée]tera", re.I)  # Army aviation
OTHER = re.compile(r"estado mayor de la defensa|retamares|\bume\b|emergencias|guardia real|ceseden|cesedem", re.I)
ARMY = re.compile(r"ej[ée]rcito de tierra|legi[oó]n|brigada|regimiento|acuartelamiento|campo|maniobra|tiro", re.I)
RANGE_NAME = re.compile(r"campo|pol[ií]gono|adiestramiento|maniobra|\btiro\b|manobras|camp de", re.I)
# Flagships: bases with little land for their weight (exact OSM names, as fetched).
FLAGSHIPS = [
    "Arsenal de Cartagena", "Arsenal de la Carraca", "Base Aérea de Torrejón", "Base Militar de Gando",
    "Base Militar de Getafe", "Base Aérea de Los Llanos",
    "Arsenal Militar de Ferrol, Estación Naval da Graña, propiedades militares colindantes e espazos marítimos de recalada",
    "Base Príncipe", "Base El Goloso",
    "Estado Mayor de la Defensa - Base Retamares",
]
JOINT = {"Base Naval de Rota", "Base Aérea de Morón"}  # used jointly with the United States (Convenio de 1988)
MAJOR_KM2, BASE_KM2, RANGE_KM2 = 10.0, 0.5, 40.0


def ring_area(ring) -> float:
    return abs(sum(ring[i][0] * ring[i + 1][1] - ring[i + 1][0] * ring[i][1] for i in range(len(ring) - 1))) / 2


def component_of(tags: dict) -> str:
    name, svc, kind = tags.get("name", ""), (tags.get("military_service") or "").lower(), tags.get("military")
    text = f"{name} {tags.get('operator') or ''}"
    if OTHER.search(name):
        return "other"
    if MARINES.search(text):
        return "marines"
    if "legi" in text.lower():
        return "army"
    if kind == "naval_base" or "navy" in svc or NAVY.search(name):
        return "navy"
    if ARMY_AIR.search(name):
        return "army"
    if kind == "airfield" or "air_force" in svc or AIR.search(name):
        return "air_force"
    return "army"


def km2(area: float) -> float | None:
    """Area to three significant figures (small sites stay above 0), or None when OSM gives no outline area."""
    return float(f"{area:.3g}") if area > 0 else None


def slug(text: str) -> str:
    t = text.lower()
    for a, b in zip("áéíóúüñàèòç", "aeiouunaeoc"):
        t = t.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:60]


def build() -> None:
    world = load_interim("_world")
    grid, proj, owner = HexGrid(**world["grid"]), MapProjection(**world["projection"]), world["owner"]
    payload = load_interim_payload("osm_military")
    bounds = load_interim(REGION.boundaries)
    cities = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
    loc = Locator(world, grid, proj, {s["fips"]: s["abbr"] for s in bounds["states"]}, cities)

    # --- keep, project and merge by name ---
    groups: dict[str, dict] = {}
    skipped = 0
    for s in payload["data"]["sites"]:
        t = s["tags"]
        name = t["name"].strip()
        if (t.get("military") in SKIP_KINDS or SKIP_NAME.search(name) or t.get("historic") or t.get("disused")
                or t.get("abandoned") or t.get("abandoned:military") or t.get("disused:military")):
            skipped += 1
            continue
        rings = [[proj(lon, lat) for lon, lat in r] for r in s["rings"]]
        holes = [[proj(lon, lat) for lon, lat in r] for r in s["holes"]]
        area = max(0.0, sum(ring_area(r) for r in rings) - sum(ring_area(r) for r in holes))
        g = groups.setdefault(name.lower(), {"name": name, "rings": [], "holes": [], "area": 0.0, "tags": t, "osm": []})
        g["rings"] += rings
        g["holes"] += holes
        g["area"] += area
        g["osm"].append(s["osm"])
        if t.get("military") and not g["tags"].get("military"):
            g["tags"] = t

    installations, ranges, missing = [], [], []
    seen_ids = set()
    # An area drawn inside a bigger one (a firing range inside San Gregorio, a depot inside an arsenal) is a part of
    # it, not an installation of its own.
    kept, folded = [], 0
    for g in sorted(groups.values(), key=lambda g: -g["area"]):
        big = max(g["rings"], key=ring_area)
        n = len(big) - 1
        g["c"] = (sum(p[0] for p in big[:n]) / n, sum(p[1] for p in big[:n]) / n)
        g["bbox"] = (min(p[0] for r in g["rings"] for p in r), min(p[1] for r in g["rings"] for p in r),
                     max(p[0] for r in g["rings"] for p in r), max(p[1] for r in g["rings"] for p in r))
        x, y = g["c"]
        host = None if g["name"] in FLAGSHIPS else next((h for h in kept if h["bbox"][0] <= x <= h["bbox"][2] and h["bbox"][1] <= y <= h["bbox"][3]
                     and any(ring_contains(r, x, y) for r in h["rings"])), None)
        if host is not None:
            host.setdefault("parts", []).append(g["name"])
            host.setdefault("part_comps", []).append(component_of(g["tags"]))
            folded += 1
        else:
            kept.append(g)
    for g in kept:
        cx, cy = g["c"]
        lon, lat = proj.inverse(cx, cy)
        at = loc.place(lon, lat)
        if at is None:
            missing.append(g["name"])
            continue
        comp = component_of(g["tags"])
        if comp == "army" and not ARMY.search(g["name"]):
            # a generic name ("Población Militar de San Carlos"): the branch most of its named parts belong to
            sea_air = [c for c in g.get("part_comps", []) if c != "army"]
            if sea_air and len(sea_air) * 2 > len(g["part_comps"]):
                comp = max(set(sea_air), key=sea_air.count)
        area = g["area"]
        curated = g["name"] in FLAGSHIPS
        tier = "major" if area >= MAJOR_KM2 or curated else "base" if area >= BASE_KM2 else "site"
        cells = None
        if area >= RANGE_KM2:  # the hexes whose centre lies inside the outline (at least the one under its centre)
            reach = int(math.sqrt(area) / grid.radius) + 2
            cells = sorted(c for _, c in ring_search(grid, at["cell"], reach) if owner[c] >= 0
                           and any(ring_contains(r, *grid.center(*grid.col_row(c))) for r in g["rings"])
                           and not any(ring_contains(h, *grid.center(*grid.col_row(c))) for h in g["holes"]))
            cells = cells or [at["cell"]]
        iid = slug(g["name"])
        while iid in seen_ids:
            iid += "-2"
        seen_ids.add(iid)
        inst = {"id": iid, "name": g["name"].split(",")[0] if len(g["name"]) > 60 else g["name"], "component": comp, "joint": g["name"] in JOINT, "status": "act",
                "tier": tier, "curated": curated, "area_km2": km2(area), "cells": cells, "osm": g["osm"][0], **at,
                "state_filed": at["state"]}
        if g.get("parts"):
            inst["parts"] = sorted(g["parts"])
        installations.append(inst)
        if area >= RANGE_KM2 and RANGE_NAME.search(g["name"]):
            ranges.append({"id": iid, "name": inst["name"], "component": comp, "area_km2": km2(area), "cells": cells,
                           "state": at["state"], "hex_state": at["state"], "installation": iid})
    missing += [f for f in FLAGSHIPS if f.lower() not in groups]
    order = {"major": 0, "base": 1, "site": 2}
    installations.sort(key=lambda i: (order[i["tier"]], -(i["area_km2"] or 0)))
    ranges.sort(key=lambda r: -r["area_km2"])

    # --- garrison cities ---
    city_by_id = {c["id"]: c for c in cities}
    by_city: dict[str, list] = {}
    for i in installations:
        if i["tier"] not in ("major", "base"):
            continue
        # the city whose hexes hold it, else the nearest city with a hex next to it (one city per installation)
        near = {i["cell"], *grid.neighbours(i["cell"]), *(i["cells"] or [])}
        cands = {loc.city_of[c] for c in near if c in loc.city_of}
        if i["cbsa"]:
            cands = {i["cbsa"]}
        if cands:
            cid = min(cands, key=lambda c: math.dist((city_by_id[c]["x"], city_by_id[c]["y"]), (i["x"], i["y"])))
            by_city.setdefault(cid, []).append(i)
    garrisons = {}
    for cid, lst in by_city.items():
        pts = sum(4 if i["tier"] == "major" else 1 for i in lst)
        if pts < 4:
            continue
        sea = sum(4 if i["tier"] == "major" else 1 for i in lst if i["component"] in ("navy", "marines"))
        lst.sort(key=lambda i: (order[i["tier"]], -(i["area_km2"] or 0)))
        garrisons[cid] = {"tier": "fortress" if pts >= 8 else "garrison", "armed_forces": None, "share": None,
                          "naval": sea * 2 > pts, "points": pts,
                          "installations": [i["id"] for i in lst[:8]], "installation_count": len(lst)}

    rules = {
        "installations": "Todas las zonas con nombre que OpenStreetMap marca como terreno militar, base, base aérea o "
                         "naval, acuartelamiento o campo de tiro y maniobras, salvo lo que no es una base de las "
                         "Fuerzas Armadas (Guardia Civil, policía, oficinas de Defensa, astilleros, centros de "
                         "investigación, clubes, hospitales, prisiones) y lo histórico o en desuso. Varias zonas con "
                         "el mismo nombre son una instalación, y una zona dentro de otra mayor es parte de ella.",
        "tier": f"Por la superficie dentro de su contorno, porque no se publican efectivos por base: principal desde "
                f"{int(MAJOR_KM2)} km² (o en una lista corta de bases de mucho peso y poco terreno: los arsenales, "
                f"Torrejón, Gando, El Goloso, Retamares…), base desde {str(BASE_KM2).replace(".", ",")} km², si no, emplazamiento.",
        "components": "El ejército se deduce de las etiquetas de OpenStreetMap y del nombre (Base Aérea, Arsenal, "
                      "Infantería de Marina, Legión…); lo demás se cuenta como Ejército de Tierra.",
        "ranges": f"Los campos de tiro y maniobras de {int(RANGE_KM2)} km² o más, dibujados como terreno restringido "
                  f"en los hexágonos que cubren.",
        "encampment": "Una ciudad es plaza militar cuando en sus hexágonos (o en los de al lado) hay instalaciones que suman 4 puntos (una "
                      "principal vale 4 y una base 1): guarnición desde 4 puntos, fortaleza desde 8. Naval cuando la "
                      "Armada y la Infantería de Marina pesan más que el resto.",
        "joint": "Rota y Morón son bases españolas de uso conjunto con Estados Unidos (Convenio de 1988).",
    }
    write_web("military.json", {
        "version": 1,
        "vintage": {"installations": payload["vintage"]},
        "sources": ["osm_military"],
        "rule": rules["encampment"],
        "rules": rules,
        "flagships": FLAGSHIPS,
        "caveats": "OpenStreetMap lo mantienen voluntarios: puede faltar alguna instalación o sobrar alguna que ya "
                   "no se usa, y el ejército de cada una se deduce de su nombre.",
        "components": COMPONENTS,
        "installations": installations,
        "ranges": ranges,
        "states": {},
        "national": {},
        "cities": garrisons,
    })
    tiers = {t: sum(i["tier"] == t for i in installations) for t in order}
    comps = {c["id"]: sum(i["component"] == c["id"] for i in installations) for c in COMPONENTS}
    print(f"    {len(installations)} installations {tiers} {comps}; {len(ranges)} ranges; {len(garrisons)} garrison "
          f"cities; {skipped} areas left out, {folded} folded into a bigger one; not placed / missing: {missing}")
