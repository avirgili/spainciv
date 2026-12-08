"""Spain's high-speed railway lines from OpenStreetMap, through the Overpass API.

Every railway track in Spain tagged as high speed (railway=rail + highspeed=yes), with its geometry. Natural Earth's
rail, the base of the map's railway network, does not tell the high-speed lines apart, and the IGN's INSPIRE transport
service keeps the track gauge in a table apart from the geometry (and often answers 503), so OpenStreetMap is the
open source that has both. Sidings, yards and crossovers (service=*) are left out.
"""

import hashlib
import json
import time
import urllib.parse
import urllib.request

from ..core import fetch as fetch_core
from ..core.source import Source, SourceInfo
from .osm_military import HEADERS, OVERPASS

QUERY = """[out:json][timeout:300];
area["ISO3166-1"="ES"][admin_level=2]->.es;
way["railway"="rail"]["highspeed"="yes"][!"service"](area.es);
out geom tags;"""
RAW_FILE = "overpass_rail_hs.json"
KEEP_TAGS = ("name", "ref", "maxspeed", "gauge", "usage", "operator")


class OsmRailHs(Source):
    info = SourceInfo(
        id="osm_rail_hs",
        title="OpenStreetMap: líneas de alta velocidad de España",
        publisher="Colaboradores de OpenStreetMap (vía la API Overpass)",
        homepage="https://www.openstreetmap.org/",
        license="ODbL 1.0 (© colaboradores de OpenStreetMap)",
        description="Las vías de tren marcadas como de alta velocidad (railway=rail, highspeed=yes), con su trazado. "
        "Natural Earth, la base de la red de ferrocarril del mapa, no distingue la alta velocidad.",
        used_for=["Ferrocarril de alta velocidad del mapa", "Asesor de Comercio"],
    )

    def fetch(self, force=False):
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
        lines = []
        for e in doc["elements"]:
            pts = [[round(p["lon"], 5), round(p["lat"], 5)] for p in e.get("geometry", [])]
            if len(pts) < 2:
                continue
            lines.append({"osm": f"way/{e['id']}", "tags": {k: v for k, v in e.get("tags", {}).items() if k in KEEP_TAGS},
                          "line": pts})
        print(f"    {len(lines)} high-speed track ways")
        return {
            "vintage": f"OpenStreetMap, consultado en {time.strftime('%Y-%m')}",
            "_files": [RAW_FILE],
            "lines": lines,
        }
