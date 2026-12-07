"""Spain's wonders from Wikidata: World Heritage sites and national parks.

UNESCO's own list refuses automated downloads, so the sites come from Wikidata, which carries UNESCO's id for each
(P757). The query service (SPARQL) is often rate-limited, so this source uses Wikidata's regular API instead: a search
for the items (every item in Spain with a UNESCO id; every national park in Spain), then their data, 50 items a call.

A serial or transnational site has one item per part: process() keeps every part, and the builder picks a point on
Spanish land (the main entry's, else a Spanish part's). The national parks bring their area and, where Wikidata has
it, their yearly visitors.
"""

import json
import re
import time
import urllib.error
import urllib.parse

from ..core.source import Source, SourceInfo

API = "https://www.wikidata.org/w/api.php"
HEADERS = {"User-Agent": "SpainCIV-pipeline/0.1 (open-data map)"}
SEARCHES = {
    "whs": "haswbstatement:P757 haswbstatement:P17=Q29",  # a UNESCO World Heritage id, in Spain
    "parks": "haswbstatement:P31=Q46169 haswbstatement:P17=Q29",  # instance of national park, in Spain
}
# Wikidata's "national park in Spain" search misses two parks (typed differently) and returns the Cíes islands, which
# are a part of the Islas Atlánticas park: fixed by hand.
EXTRA_PARKS = {"Q1324805", "Q1628126"}  # Sierra de Guadarrama; Islas Atlánticas de Galicia
NOT_PARKS = {"Q1658753"}  # Illas Cíes
PAGE = 500
BATCH = 50
PAUSE_S = 3  # between calls to Wikidata's API (about 30 calls in all)
MAIN_ID = re.compile(r"\d+(bis|ter|quater|quinquies|sexies)?")


def _url(**params) -> str:
    return f"{API}?{urllib.parse.urlencode({**params, 'format': 'json'})}"


def _claims(entity: dict, prop: str) -> list[dict]:
    return [c for c in entity.get("claims", {}).get(prop, []) if c.get("mainsnak", {}).get("snaktype") == "value"]


def _value(claim: dict):
    return claim["mainsnak"]["datavalue"]["value"]


def _year(time_value: dict | None) -> int | None:
    m = re.match(r"[+-](\d{4})", (time_value or {}).get("time", ""))
    return int(m.group(1)) if m else None


def _label(entity: dict) -> str | None:
    labels = entity.get("labels", {})
    return (labels.get("es") or labels.get("en") or {}).get("value")


class WikidataEs(Source):
    info = SourceInfo(
        id="wikidata_es",
        title="Wikidata: Patrimonio de la Humanidad y Parques Nacionales de España",
        publisher="Wikidata (Fundación Wikimedia)",
        homepage="https://www.wikidata.org/",
        license="CC0 (dominio público)",
        description="Los sitios de Patrimonio de la Humanidad de España (con su identificador de la UNESCO, su "
        "posición y su año de inscripción) y los Parques Nacionales (posición, superficie y visitantes anuales).",
        used_for=["Maravillas del mapa", "Asesor de Cultura"],
    )

    def _ids(self, kind: str) -> list[str]:
        ids, page = [], 0
        while (self.raw_dir / f"search_{kind}_{page}.json").exists():
            ids += [h["title"] for h in json.loads((self.raw_dir / f"search_{kind}_{page}.json").read_text(encoding="utf-8"))["query"]["search"]]
            page += 1
        if kind == "parks":
            ids = (set(ids) | EXTRA_PARKS) - NOT_PARKS
        return sorted(set(ids))

    def _get(self, url: str, name: str, force: bool):
        """Download politely: a pause before each call that goes to Wikidata, and a wait and retry when it answers
        429 (too many requests)."""
        if not force and (self.raw_dir / name).exists():
            return self.raw_dir / name
        for attempt in range(6):
            time.sleep(PAUSE_S)
            try:
                return self.download(url, name, force=force, headers=HEADERS)
            except urllib.error.HTTPError as err:
                if err.code != 429 or attempt == 5:
                    raise
                wait = int(err.headers.get("Retry-After") or 0) or 30 * (attempt + 1)
                print(f"    Wikidata asks to slow down: waiting {wait} s")
                time.sleep(wait)

    def fetch(self, force=False):
        for kind, query in SEARCHES.items():
            page = 0
            while True:
                path = self._get(_url(action="query", list="search", srsearch=query, srlimit=PAGE, sroffset=page * PAGE,
                                      srnamespace=0), f"search_{kind}_{page}.json", force)
                doc = json.loads(path.read_text(encoding="utf-8"))
                page += 1
                if "continue" not in doc:
                    break
            ids = self._ids(kind)
            for k in range(0, len(ids), BATCH):
                self._get(_url(action="wbgetentities", ids="|".join(ids[k:k + BATCH]), props="claims|labels",
                               languages="es|en"), f"entities_{kind}_{k // BATCH:03d}.json", force)

    def _entities(self, kind: str) -> list[dict]:
        out = []
        for path in sorted(self.raw_dir.glob(f"entities_{kind}_*.json")):
            out += json.loads(path.read_text(encoding="utf-8"))["entities"].values()
        return out

    def process(self):
        sites: dict[str, dict] = {}
        for e in self._entities("whs"):
            for claim in _claims(e, "P757"):
                wid = str(_value(claim))
                base = re.match(r"\d+", wid)
                if not base:
                    continue
                s = sites.setdefault(base.group(), {"id": base.group(), "name": None, "year": None, "points": [], "parts": []})
                coord = next((_value(c) for c in _claims(e, "P625")), None)
                pt = (round(coord["longitude"], 5), round(coord["latitude"], 5)) if coord else None
                if MAIN_ID.fullmatch(wid):
                    s["name"] = s["name"] or _label(e)
                    # Inscription: the start time (P580) of the "World Heritage Site" (Q9259) heritage designation.
                    for c in _claims(e, "P1435"):
                        if _value(c).get("id") == "Q9259":
                            for q in c.get("qualifiers", {}).get("P580", []):
                                y = _year(q.get("datavalue", {}).get("value"))
                                s["year"] = min(filter(None, [s["year"], y]), default=None)
                    if pt and pt not in s["points"]:
                        s["points"].append(pt)
                elif pt:
                    s["parts"].append(pt)  # the parts of a serial site: fallback positions
        sites = {k: v for k, v in sites.items() if v["name"]}
        parks = []
        for e in self._entities("parks"):
            coord = next((_value(c) for c in _claims(e, "P625")), None)
            area = next((_value(c) for c in _claims(e, "P2046")), None)
            visits = {}
            for c in _claims(e, "P1174"):  # visitors per year, with the year as a "point in time" (P585) qualifier
                y = next((_year(q.get("datavalue", {}).get("value")) for q in c.get("qualifiers", {}).get("P585", [])), None)
                if y:
                    visits[str(y)] = int(float(_value(c)["amount"]))
            km2 = None
            if area:  # area in km² (Q712226) or hectares (Q35852)
                unit = area.get("unit", "").rsplit("/", 1)[-1]
                amount = float(area["amount"])
                km2 = round(amount / 100 if unit == "Q35852" else amount, 1)
            parks.append({
                "id": e["id"], "name": _label(e),
                "point": (round(coord["longitude"], 5), round(coord["latitude"], 5)) if coord else None,
                "area_km2": km2, "founded": next((_year(_value(c)) for c in _claims(e, "P571")), None), "visits": visits,
            })
        print(f"    {len(sites)} World Heritage sites, {len(parks)} national parks "
              f"({sum(bool(p['visits']) for p in parks)} with visitors)")
        files = sorted(p.name for p in self.raw_dir.glob("*.json") if p.name.startswith(("search_", "entities_")))
        return {
            "vintage": f"Wikidata, consultado en {time.strftime('%Y-%m')}",
            "_files": files,
            "world_heritage": sorted(sites.values(), key=lambda s: int(s["id"])),
            "national_parks": sorted(parks, key=lambda p: p["name"] or ""),
        }
