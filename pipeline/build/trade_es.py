"""trade.json for Spain: the largest flows of goods by road between the autonomous communities.

* Zones: the communities. Each is anchored on its largest city (where its routes start and end on the map).
* Routes: the TOP_N largest flows in tonnes between two communities of the mainland, both directions summed, from
  the Ministry of Transport's road freight survey (EPTMC, table 6.7). Spain publishes no origin-destination value of
  goods between communities, nor flows by rail or sea between them, so every route is in tonnes and by lorry. Road
  carries about 95 % of Spain's inland freight.
* The islands, Ceuta and Melilla trade with the mainland by sea: the survey leaves those flows out, so they have
  their totals but no routes.

The fields keep the shape of the US file (trade.json in DATA_CONTRACTS.md); where it has money (value_musd,
national_musd, totals_musd) this one has tonnes (tons_k, national_kt, totals_kt).
"""

from __future__ import annotations

import json
import math

from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.store import load_interim, load_interim_payload, write_web
from .trade import road_graph, shortest_path

REQUIRES = ["_world", "eptmc", "cities.json", "infrastructure.json"]
PRODUCES = ["trade.json"]
REGIONS = ("spain",)

TOP_N = 30
PARTNERS = 5
SHORT = {"ES12": "Asturias", "ES53": "Baleares", "ES42": "Castilla-La Mancha", "ES41": "Castilla y León",
         "ES52": "C. Valenciana", "ES30": "Madrid", "ES62": "Murcia", "ES22": "Navarra", "ES23": "La Rioja", "ES63": "Ceuta", "ES64": "Melilla"}
MODES = [("truck", "Camión")]

RULE = (f"Los {TOP_N} mayores flujos de mercancías por carretera entre dos comunidades autónomas de la Península, "
        "en toneladas, sumando los dos sentidos. Datos de la Encuesta Permanente de Transporte de Mercancías por "
        "Carretera (camiones pesados españoles). España no publica el valor en euros de las mercancías entre "
        "comunidades, ni sus flujos por tren o barco; la carretera mueve cerca del 95 % de las mercancías por tierra.")
PATH_NOTE = ("La encuesta da la comunidad de carga y la de descarga, no el camino: la línea entre las dos ciudades "
             "más pobladas sigue las autovías del mapa solo como ayuda para dibujar.")


def build() -> None:
    world = load_interim("_world")
    payload = load_interim_payload("eptmc")
    eptmc = payload["data"]
    states = {s["fips"]: s for s in json.loads((WEB_DATA / "world.json").read_text(encoding="utf-8"))["states"]}
    cities = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
    by_abbr = {s["abbr"]: code for code, s in states.items()}
    grid, owner = HexGrid(**world["grid"]), world["owner"]
    links = road_graph(json.loads((WEB_DATA / "infrastructure.json").read_text(encoding="utf-8")))

    # --- zones: the communities, anchored on their largest city ---
    members: dict[str, list] = {}
    for c in cities:
        for ab in c.get("states") or []:
            if ab in by_abbr:
                members.setdefault(by_abbr[ab], []).append(c)
    od = eptmc["od"]
    zones = {}
    for code in world["states"]:
        s = states.get(code)
        if not s:
            continue
        cs = sorted(members.get(code, []), key=lambda c: -c["population"])
        top = cs[0] if cs else None
        src = "ES6X" if code in ("ES63", "ES64") else code  # Ceuta and Melilla share a row in the survey
        zones[code] = {
            "id": code, "name": s["name"], "short": SHORT.get(code, s["name"]), "kind": "community",
            "states": [s["abbr"]], "cities": [c["id"] for c in cs],
            "anchor": {"cell": top["cell"], "x": top["x"], "y": top["y"], "city": top["id"]} if top else None,
            "eptmc": src,
        }

    # --- flows between two communities, both directions summed ---
    pair = {}
    codes = eptmc["regions"]
    for i, a in enumerate(codes):
        for b in codes[i + 1:]:
            ab, ba = od[a].get(b), od[b].get(a)
            if ab is None or ba is None:
                continue  # not significant by road: the islands, Ceuta and Melilla
            pair[(a, b)] = ab + ba
    zone_of = {z["eptmc"]: z["id"] for z in zones.values() if z["eptmc"] != "ES6X"}
    cands = sorted(((t, a, b) for (a, b), t in pair.items() if t > 0 and a in zone_of and b in zone_of),
                   key=lambda r: (-r[0], r[1], r[2]))
    routes = []
    for rank, (tons, a, b) in enumerate(cands[:TOP_N], 1):
        za, zb = zones[zone_of[a]], zones[zone_of[b]]
        if not za["anchor"] or not zb["anchor"]:
            continue
        routes.append({
            "a": za["id"], "b": zb["id"], "rank": rank,
            "value_musd": None,
            "tons_k": round(tons, 1),
            "tons_ab_k": od[a][b], "tons_ba_k": od[b][a],
            "modes": {"truck": 1.0}, "top_mode": "truck", "top_commodity": None,
            "dist_km": round(math.dist((za["anchor"]["x"], za["anchor"]["y"]), (zb["anchor"]["x"], zb["anchor"]["y"]))),
            "path": shortest_path(grid, owner, links, za["anchor"]["cell"], zb["anchor"]["cell"]),
        })

    # --- each community's partners and totals ---
    for z in zones.values():
        src = z.pop("eptmc")
        ps = [[zone_of[o], round(t, 1), "truck"] for (a, b), t in pair.items() for me, o in ((a, b), (b, a))
              if me == src and o in zone_of and t > 0]
        ps.sort(key=lambda p: (-p[1], p[0]))
        z["partners"] = ps[:PARTNERS]
        shared = src == "ES6X"  # Ceuta and Melilla: one row for both, kept on each with a note
        z["totals_kt"] = {
            "within": od[src][src],                       # loaded and unloaded inside the community
            "shipped": eptmc["shipped_out"][src],         # to other communities
            "received": eptmc["received_in"][src],        # from other communities
            "loaded": eptmc["origin_total"][src],         # all loaded in the community
            "unloaded": eptmc["dest_total"][src],         # all unloaded in the community
        }
        if shared:
            z["totals_note"] = "Ceuta y Melilla juntas"

    inter = sum(pair.values())
    doc = {
        "version": 1,
        "vintage": payload["vintage"],
        "year": eptmc["year"],
        "sources": ["eptmc"],
        "rule": RULE,
        "path_note": PATH_NOTE,
        "units": {"tons_k": "miles de toneladas"},
        "modes": [{"id": m, "name": n} for m, n in MODES],
        "commodities": {},
        "national_musd": None,
        "national_kt": {"all": eptmc["national_total"], "between": round(inter, 1),
                        "within": round(sum(od[c][c] or 0 for c in codes), 1)},
        "zones": sorted(zones.values(), key=lambda z: z["id"]),
        "routes": routes,
    }
    write_web("trade.json", doc)
    top = routes[0] if routes else None
    print(f"    {len(zones)} communities, {len(pair)} pairs by road, {len(routes)} routes; "
          + (f"top: {zones[top['a']]['short']} – {zones[top['b']]['short']} {top['tons_k'] / 1e3:.1f} Mt" if top else "none"))


def check(web_dir) -> list[tuple[str, str]]:
    from pathlib import Path
    path = Path(web_dir) / "trade.json"
    if not path.exists():
        return [("NOTE", "trade.json not built (optional; run: build trade_es --deps)")]
    doc = json.loads(path.read_text(encoding="utf-8"))
    zones = {z["id"]: z for z in doc.get("zones", [])}
    bad = [r for r in doc.get("routes", []) if r["a"] not in zones or r["b"] not in zones or not r.get("tons_k")]
    if bad:
        return [("FAIL", f"trade.json: {len(bad)} routes with unknown zones or no tonnes")]
    return [("PASS", f"trade.json: {len(zones)} communities, {len(doc['routes'])} routes")]
