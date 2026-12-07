"""Spain's ports and airports: Eurostat traffic statistics, placed with GeoNames (ports) and OurAirports (airports).

Ports: gross weight of goods handled in each main port (mar_go_am_es), all directions, cargo types and flags.
Airports: passengers carried, arrivals plus departures (avia_paoa), by ICAO code; OurAirports gives each code's
position.
"""

import csv
import json

from ..core.source import Source, SourceInfo
from .eurostat_regional import API, jsonstat_series

PORTS_FILE = "mar_go_am_es.json"
PORTS_URL = (f"{API}/mar_go_am_es?format=JSON&lang=EN&direct=TOTAL&cargo=TOTAL&natvessr=TOTAL&par_mar=TOTAL"
             "&unit=THS_T&sinceTimePeriod=2021")
AIRPORTS_FILE = "avia_paoa_total.json"
AIRPORTS_URL = (f"{API}/avia_paoa?format=JSON&lang=EN&freq=A&unit=PAS&tra_meas=PAS_CRD&tra_cov=TOTAL"
                "&schedule=TOTAL&sinceTimePeriod=2021")
OURAIRPORTS_URL = "https://davidmegginson.github.io/ourairports-data/airports.csv"
OURAIRPORTS_FILE = "ourairports_airports.csv"


def _value(s: dict, year: str) -> tuple[str, float] | None:
    """(year, value) for the common year, or the year before for a place that has not reported it yet."""
    for y in (year, str(int(year) - 1)):
        if s.get(y):
            return y, s[y]
    return None


def _latest_common_year(series: dict) -> str:
    """The latest year that at least 80% of the places report (a new year fills in gradually)."""
    counts: dict[str, int] = {}
    for s in series.values():
        for y in s:
            counts[y] = counts.get(y, 0) + 1
    most = max(counts.values())
    return max(y for y, n in counts.items() if n >= 0.8 * most)


class EurostatPorts(Source):
    info = SourceInfo(
        id="eurostat_ports",
        title="Mercancías en los principales puertos de España",
        publisher="Eurostat (datos de Puertos del Estado)",
        homepage="https://ec.europa.eu/eurostat/web/transport/database",
        license="Reutilización libre citando la fuente (© Unión Europea, Eurostat)",
        description="Peso bruto de las mercancías cargadas y descargadas en cada puerto principal de España, en miles "
        "de toneladas (mar_go_am_es). Cada puerto se dibuja en la localidad que le da nombre.",
        used_for=["Puertos del mapa"],
    )

    def fetch(self, force=False):
        self.download(PORTS_URL, PORTS_FILE, force=force)

    def process(self):
        doc = json.loads((self.raw_dir / PORTS_FILE).read_text(encoding="utf-8"))
        labels = doc["dimension"]["rep_mar"]["category"]["label"]
        # Port codes look like ES_2ESALG (coastal region digit + UN/LOCODE); ES, ES_1... are totals.
        series = jsonstat_series({**doc, "dimension": {**doc["dimension"], "geo": doc["dimension"]["rep_mar"]},
                                  "id": ["geo" if k == "rep_mar" else k for k in doc["id"]]},
                                 lambda g: len(g) == 9)
        year = _latest_common_year(series)
        ports = [{"id": code[4:], "name": labels[code], "tonnes": round(v * 1000), "year": int(y)}
                 for code, s in series.items() if (yv := _value(s, year)) for y, v in [yv]]
        ports.sort(key=lambda p: -p["tonnes"])
        print(f"    {len(ports)} ports ({sum(p['year'] != int(year) for p in ports)} with {int(year) - 1} data); largest: {', '.join(p['name'] for p in ports[:5])}")
        return {"vintage": f"Eurostat mar_go_am_es, {year}", "_files": [PORTS_FILE], "year": int(year), "ports": ports}


class EurostatAirports(Source):
    info = SourceInfo(
        id="eurostat_airports",
        title="Pasajeros en los aeropuertos de España",
        publisher="Eurostat (datos de AENA); posiciones de OurAirports",
        homepage="https://ec.europa.eu/eurostat/web/transport/database",
        license="Reutilización libre citando la fuente (© Unión Europea, Eurostat); OurAirports: dominio público",
        description="Pasajeros transportados (llegadas más salidas) en cada aeropuerto de España con tráfico regular "
        "(avia_paoa), colocados con las coordenadas de OurAirports según su código OACI.",
        used_for=["Aeropuertos del mapa"],
    )

    def fetch(self, force=False):
        self.download(AIRPORTS_URL, AIRPORTS_FILE, force=force)
        self.download(OURAIRPORTS_URL, OURAIRPORTS_FILE, force=force)

    def process(self):
        doc = json.loads((self.raw_dir / AIRPORTS_FILE).read_text(encoding="utf-8"))
        labels = doc["dimension"]["rep_airp"]["category"]["label"]
        series = jsonstat_series({**doc, "dimension": {**doc["dimension"], "geo": doc["dimension"]["rep_airp"]},
                                  "id": ["geo" if k == "rep_airp" else k for k in doc["id"]]},
                                 lambda g: g.startswith("ES_"))
        year = _latest_common_year(series)
        where = {}
        with open(self.raw_dir / OURAIRPORTS_FILE, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row["iso_country"] == "ES" and row["ident"]:
                    where[row["ident"]] = row
        airports, missing = [], []
        for code, s in series.items():
            icao = code[3:]
            yv = _value(s, year)
            if not yv:
                continue
            y, v = yv
            row = where.get(icao)
            if not row:
                missing.append(icao)
                continue
            airports.append({"id": icao, "iata": row["iata_code"] or None, "name": row["name"],
                             "city": row["municipality"] or None, "passengers": round(v), "year": int(y),
                             "passengers_prev": round(s[str(int(y) - 1)]) if s.get(str(int(y) - 1)) else None,
                             "lon": round(float(row["longitude_deg"]), 5), "lat": round(float(row["latitude_deg"]), 5),
                             "label": labels[code]})
        airports.sort(key=lambda a: -a["passengers"])
        late = sum(a["year"] != int(year) for a in airports)
        print(f"    {len(airports)} airports ({late} with {int(year) - 1} data); not in OurAirports: {missing}")
        return {"vintage": f"Eurostat avia_paoa, {year}; OurAirports", "_files": [AIRPORTS_FILE, OURAIRPORTS_FILE],
                "year": int(year), "airports": airports}
