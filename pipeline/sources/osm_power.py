"""Spain's power plants from OpenStreetMap, through the Overpass API.

Every power plant (power=plant) in Spain, as a point (the centre of its outline), with what it runs on
(plant:source), how (plant:method) and its capacity (plant:output:electricity). Spain publishes the official register
of generating plants (RAIPRE) only as a search form, so OpenStreetMap is the open source with positions; its
capacities match the national totals of Red Eléctrica well for the large plants, wind and solar.
"""

import hashlib
import json
import re
import time
import urllib.parse
import urllib.request

from ..core import fetch as fetch_core
from ..core.source import Source, SourceInfo
from .osm_military import HEADERS, OVERPASS

QUERY = """[out:json][timeout:300];
area["ISO3166-1"="ES"][admin_level=2]->.es;
nwr["power"="plant"](area.es);
out center tags;"""
RAW_FILE = "overpass_power.json"
KEEP_TAGS = ("name", "operator", "plant:source", "plant:method", "plant:output:electricity", "start_date",
             "disused", "disused:power", "abandoned", "end_date", "wikidata")
_MW = re.compile(r"^\s*([\d.,]+)\s*(GW|MW|kW|W)?\s*$", re.I)


def capacity_mw(text: str | None) -> float | None:
    """'1 957 MW', '49,9 MW', '9.600kw' → MW; a bare number is MW, or kW from 1000 up; None for 'yes'."""
    if not text:
        return None
    m = _MW.match(text.replace(" ", ""))
    if not m:
        return None
    num = m.group(1)
    if "," in num and "." in num:  # 1.234,5
        num = num.replace(".", "").replace(",", ".")
    else:
        num = num.replace(",", ".")
    try:
        v = float(num)
    except ValueError:
        return None
    if not m.group(2) and v >= 1000:
        return v / 1000  # a bare number this big is kW written without its unit ('5000' for a 5 MW solar farm)
    return v * {"GW": 1000, "MW": 1, "KW": 1e-3, "W": 1e-6}[(m.group(2) or "MW").upper()]


class OsmPower(Source):
    info = SourceInfo(
        id="osm_power",
        title="OpenStreetMap: centrales eléctricas de España",
        publisher="Colaboradores de OpenStreetMap (vía la API Overpass)",
        homepage="https://www.openstreetmap.org/",
        license="ODbL 1.0 (© colaboradores de OpenStreetMap)",
        description="Las centrales eléctricas (power=plant) de España con su posición, su fuente de energía y su "
        "potencia. Se usa para dibujar las centrales nucleares, hidroeléctricas, de bombeo y térmicas, y los "
        "parques eólicos y solares.",
        used_for=["Recursos del mapa", "Asesor de Energía y recursos"],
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
        plants = []
        for e in doc["elements"]:
            p = e.get("center") or ({"lat": e["lat"], "lon": e["lon"]} if "lat" in e else None)
            if not p:
                continue
            tags = {k: v for k, v in e.get("tags", {}).items() if k in KEEP_TAGS}
            plants.append({
                "osm": f"{e['type']}/{e['id']}", "lon": round(p["lon"], 5), "lat": round(p["lat"], 5),
                "mw": capacity_mw(tags.get("plant:output:electricity")), "tags": tags,
            })
        with_mw = sum(1 for p in plants if p["mw"])
        print(f"    {len(plants)} power plants, {with_mw} with a capacity")
        return {
            "vintage": f"OpenStreetMap, consultado en {time.strftime('%Y-%m')}",
            "_files": [RAW_FILE],
            "plants": plants,
        }
