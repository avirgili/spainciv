"""Spain's military installations from OpenStreetMap, through the Overpass API.

Every named area (way or relation) in Spain tagged as military land (landuse=military) or as a military base, airfield,
naval base, barracks, range or training area, with its outline. Spain publishes no machine-readable list of its
bases, so OpenStreetMap is the open source with outlines; the builder (build/military_es.py) leaves out what is not a
base (Guardia Civil posts, offices, historic forts) and works out each site's branch from its tags and name.

Relations come with the ways they are made of: process() chains a relation's outer ways into closed rings.
"""

import hashlib
import json
import time
import urllib.parse
import urllib.request

from ..core import fetch as fetch_core
from ..core.source import Source, SourceInfo

# The main Overpass server, then public mirrors (the main one often answers 502 when busy).
OVERPASS = ("https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter",
            "https://overpass.kumi.systems/api/interpreter")
HEADERS = {"User-Agent": "SpainCIV-pipeline/0.1 (open-data map)"}
KINDS = "base|airfield|naval_base|barracks|range|training_area|danger_area|academy|ammunition|ammunition_dump"
QUERY = f"""[out:json][timeout:300];
area["ISO3166-1"="ES"][admin_level=2]->.es;
(
  way["landuse"="military"]["name"](area.es);
  relation["landuse"="military"]["name"](area.es);
  way["military"~"^({KINDS})$"]["name"](area.es);
  relation["military"~"^({KINDS})$"]["name"](area.es);
);
out geom;"""
RAW_FILE = "overpass_military.json"
KEEP_TAGS = ("name", "landuse", "military", "military_service", "operator", "historic", "disused", "abandoned",
             "abandoned:military", "disused:military", "website", "wikidata")


def _pt(p: dict) -> tuple[float, float]:
    return round(p["lon"], 5), round(p["lat"], 5)


def _chain(ways: list[list[tuple]]) -> list[list[tuple]]:
    """Join open ways end to end into closed rings (OSM multipolygons split long outlines into several ways)."""
    rings, open_ = [], [list(w) for w in ways if len(w) >= 2]
    while open_:
        ring = open_.pop()
        while ring[0] != ring[-1]:
            for k, w in enumerate(open_):
                if w[0] == ring[-1]:
                    ring += w[1:]
                elif w[-1] == ring[-1]:
                    ring += w[-2::-1]
                elif w[-1] == ring[0]:
                    ring = w[:-1] + ring
                elif w[0] == ring[0]:
                    ring = w[:0:-1] + ring
                else:
                    continue
                open_.pop(k)
                break
            else:
                break  # an unclosed outline: dropped
        if ring[0] == ring[-1] and len(ring) >= 4:
            rings.append(ring)
    return rings


class OsmMilitary(Source):
    info = SourceInfo(
        id="osm_military",
        title="OpenStreetMap: instalaciones militares de España",
        publisher="Colaboradores de OpenStreetMap (vía la API Overpass)",
        homepage="https://www.openstreetmap.org/",
        license="ODbL 1.0 (© colaboradores de OpenStreetMap)",
        description="Las zonas con nombre marcadas como terreno militar, base, base aérea o naval, acuartelamiento, "
        "campo de tiro o de maniobras, con su contorno. Se usa para dibujar las instalaciones y medir su superficie.",
        used_for=["Capa Militar del mapa", "Asesor de Defensa"],
    )

    def fetch(self, force=False):
        # POST, not GET: the servers' proxies answer 502 to a query this long in the URL.
        body = urllib.parse.urlencode({"data": QUERY}).encode()

        def attempt(server):
            def go(tmp):
                req = urllib.request.Request(server, data=body, headers=HEADERS)
                with urllib.request.urlopen(req, timeout=600) as resp:
                    data = resp.read()
                json.loads(data)["elements"]  # a busy server answers with an HTML error page
                tmp.write_bytes(data)
                return hashlib.sha256(data).hexdigest(), len(data)
            return go

        for k, server in enumerate(OVERPASS):
            try:
                fetch_core._download_with(self.id, server, RAW_FILE, attempt(server), force=force)
                return
            except Exception as err:  # noqa: BLE001 - any failure: try the next server
                if k == len(OVERPASS) - 1:
                    raise
                print(f"    {server} failed ({str(err)[:80]}); trying a mirror")

    def process(self):
        doc = json.loads((self.raw_dir / RAW_FILE).read_text(encoding="utf-8"))
        sites, unclosed = [], 0
        for e in doc["elements"]:
            if e["type"] == "way":
                ring = [_pt(p) for p in e.get("geometry", [])]
                rings = [ring] if len(ring) >= 4 and ring[0] == ring[-1] else []
                inner = []
            else:
                members = [m for m in e.get("members", []) if m.get("type") == "way" and m.get("geometry")]
                rings = _chain([[_pt(p) for p in m["geometry"]] for m in members if m.get("role") in ("outer", "")])
                inner = _chain([[_pt(p) for p in m["geometry"]] for m in members if m.get("role") == "inner"])
            if not rings:
                unclosed += 1
                continue
            sites.append({
                "osm": f"{e['type']}/{e['id']}",
                "tags": {k: v for k, v in e.get("tags", {}).items() if k in KEEP_TAGS},
                "rings": rings, "holes": inner,
            })
        print(f"    {len(sites)} named military areas ({unclosed} without a closed outline left out)")
        return {
            "vintage": f"OpenStreetMap, consultado en {time.strftime('%Y-%m')}",
            "_files": [RAW_FILE],
            "sites": sites,
        }
