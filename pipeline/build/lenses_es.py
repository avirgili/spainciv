"""Spain's lenses: the map coloured by one measure per hex.

Social and economic lenses are by province (NUTS 3; the islands of Baleares and Canarias each get their province's
INE figures), since that is the finest level Eurostat and the EPA publish for all of Spain. Land-cover lenses are by
hex, from CORINE (world builder).
"""

from __future__ import annotations

import math

from ..core.spain import PROVINCE_NUTS3
from ..core.store import load_interim, load_interim_payload, write_web
from .economy_es import provinces
from .padron_es import SOURCES as PADRON_SOURCES, municipalities
from .lenses import percentile_domain

REQUIRES = ["_world", "eurostat_regional", "ine_epa_paro", "ine_adrh", *PADRON_SOURCES, "mivau_vivienda"]
PRODUCES = ["lenses.json"]
REGIONS = ("spain",)

GROUPS = [
    {"id": "people", "name": "Población"},
    {"id": "prosperity", "name": "Prosperidad"},
    {"id": "land", "name": "Territorio"},
]
DOMAIN_NOTE = " Los colores abarcan del percentil 2 al 98 de los hexágonos; los valores más allá se pintan con los colores de los extremos."
HEX_AREA_FACTOR = 1.5 * math.sqrt(3)  # × radius² = a pointy-top hex's area


def lens(id, group, name, icon, emoji, unit, fmt, scale, higher_is, ramp, source, description, values, note=None):
    out = {"id": id, "group": group, "name": name, "icon": icon, "emoji": emoji, "unit": unit, "format": fmt,
           "scale": scale, "higher_is": higher_is, "ramp": ramp, "source": source,
           "description": description + DOMAIN_NOTE, "values": values,
           "domain": percentile_domain(values, scale == "log") or [0, 1]}
    if note:
        out["note"] = note
    return out


def build() -> None:
    world = load_interim("_world")
    eurostat = load_interim_payload("eurostat_regional")["data"]
    paro_payload = load_interim_payload("ine_epa_paro")
    adrh_payload = load_interim_payload("ine_adrh")
    lau = municipalities()["municipalities"]
    prov_econ, emp_year, gdp_year = provinces(eurostat)
    owner, county, counties = world["owner"], world["county"], world["counties"]
    hex_area = HEX_AREA_FACTOR * world["grid"]["radius"] ** 2
    n = len(owner)

    def nuts3(i):
        return counties[county[i]] if owner[i] >= 0 and county[i] >= 0 else None

    def per_hex(by_nuts3: dict, digits: int) -> list:
        out = []
        for i in range(n):
            v = by_nuts3.get(nuts3(i))
            out.append(None if v is None else round(v, digits))
        return out

    # Province (NUTS 3) values.
    pop = {g: s for g, s in eurostat["pop_nuts3"].items()}
    latest = max(y for s in pop.values() for y in s)
    hexes = {}
    for i in range(n):
        g = nuts3(i)
        if g:
            hexes[g] = hexes.get(g, 0) + 1
    density = {g: pop[g][latest] / (k * hex_area) for g, k in hexes.items() if g in pop and latest in pop[g]}
    growth = {g: s[latest] / s["2021"] - 1 for g, s in pop.items() if s.get("2021") and s.get(latest)}
    gdp_pc = {g: e["gdp"] / e["population"] for g, e in prov_econ.items() if e["gdp"] and e["population"]}
    paro = {g: r for code, r in paro_payload["data"]["rates"].items() for g in PROVINCE_NUTS3.get(code, ())}
    # Income per person: the province's municipalities weighted by population (ADRH has no province totals).
    acc: dict[str, list] = {}
    for code, inc in adrh_payload["data"]["municipalities"].items():
        m = lau.get(code)
        if m and inc.get("per_person"):
            a = acc.setdefault(code[:2], [0.0, 0])
            a[0] += inc["per_person"] * m["population"]
            a[1] += m["population"]
    income = {g: s / w for code, (s, w) in acc.items() if w for g in PROVINCE_NUTS3.get(code, ())}
    # Housing (MIVAU): rent = the province's municipal medians weighted by dwellings let; home value = a 90 m² home
    # at the province's appraised price per m².
    housing = load_interim_payload("mivau_vivienda")["data"]
    racc: dict[str, list] = {}
    for code, r in housing["rent"].items():
        if r["count"]:
            a = racc.setdefault(code[:2], [0.0, 0])
            a[0] += r["rent"] * r["count"]
            a[1] += r["count"]
    rent = {g: s / w for code, (s, w) in racc.items() if w for g in PROVINCE_NUTS3.get(code, ())}
    home = {g: v * 90 for code, v in housing["appraisal_eur_m2"].items() for g in PROVINCE_NUTS3.get(code, ())}

    pct = world["pct"]

    def land(key):
        return [round(pct[key][i] / 100, 2) if owner[i] >= 0 else None for i in range(n)]

    lenses = [
        lens("density", "people", "Densidad", "l-density", "👥", "habitantes / km²", "int", "log", "neutral",
             ["#1b1035", "#4b2377", "#9a3b8a", "#e0645e", "#f9b24a", "#fff3a8"], "eurostat_regional",
             f"Habitantes por km² de cada provincia a 1 de enero de {latest} (Eurostat demo_r_pjanaggr3); la "
             "superficie es la de sus hexágonos.", per_hex(density, 1)),
        # In percent points as a plain number: "pct" lenses must be 0..1 fractions and growth can be negative.
        lens("growth", "people", "Crecimiento", "l-people", "📈", f"% de cambio de población 2021-{latest}", "float",
             "linear", "neutral", ["#3b0f2e", "#7a2a55", "#b9677a", "#e8d9c0", "#7fb8a4", "#2f7a6e"],
             "eurostat_regional",
             f"Cambio de la población de cada provincia entre el 1 de enero de 2021 y el de {latest}, en % (Eurostat).",
             per_hex({g: v * 100 for g, v in growth.items()}, 2)),
        lens("income", "prosperity", "Renta", "l-income", "💵", "renta neta media por persona, €", "usd", "linear",
             "good", ["#3a1c0b", "#7a4413", "#b8781f", "#e3b23c", "#f6e27f", "#fffbe0"], "ine_adrh",
             f"Renta neta media por persona de cada provincia ({adrh_payload['data']['year']}): la media de sus "
             "municipios ponderada por población (INE, Atlas de Distribución de Renta de los Hogares).",
             per_hex(income, 0)),
        lens("unemployment", "prosperity", "Paro", "unemployment", "😐", "tasa de paro", "pct", "linear", "bad",
             ["#03051a", "#4c1d4b", "#a11a5b", "#e83f3f", "#f69c73", "#faebdd"], "ine_epa_paro",
             f"Parados ÷ población activa de cada provincia, media de {paro_payload['data']['period'][0]} a "
             f"{paro_payload['data']['period'][1]} (INE, Encuesta de Población Activa).", per_hex(paro, 4),
             note="Encuesta trimestral: en las provincias pequeñas tiene bastante margen de error."),
        lens("gdp_per_capita", "prosperity", "PIB por persona", "y-gold", "💰", "PIB por habitante, €", "usd", "log",
             "good", ["#2a1a05", "#5c3a0c", "#94631a", "#c99432", "#ecc865", "#fff3c4"], "eurostat_regional",
             f"Producto interior bruto de cada provincia en {gdp_year} ÷ su población (Eurostat). Se cuenta donde se "
             "produce: las provincias con mucha industria o turismo y poca población salen altas.", per_hex(gdp_pc, 0)),
        lens("rent", "prosperity", "Alquiler", "l-homeownership", "🔑", "alquiler mensual mediano, €", "usd",
             "linear", "bad", ["#0f1a2a", "#1f3b5c", "#3a6a8f", "#6aa1b8", "#b0d4d6", "#f1f7ef"], "mivau_vivienda",
             f"Alquiler mensual de las viviendas alquiladas de cada provincia ({housing['rent_year']}): las medianas "
             "de sus municipios ponderadas por viviendas alquiladas (Ministerio de Vivienda, SERPAVI, a partir de "
             "las declaraciones de la renta).", per_hex(rent, 0)),
        lens("home", "prosperity", "Valor de la vivienda", "l-home", "🏠", "€ por una vivienda de 90 m²", "usd",
             "linear", "neutral", ["#1d0f12", "#4a1f2a", "#7d3a45", "#b36a5e", "#e0a77e", "#fbe8c8"],
             "mivau_vivienda",
             f"Valor de una vivienda tipo de 90 m² al valor tasado medio de la vivienda libre de cada provincia "
             f"({housing['appraisal_period']}, Ministerio de Vivienda).", per_hex(home, -2)),
        lens("forest", "land", "Bosque", "l-forest", "🌲", "parte del suelo", "pct", "linear", "neutral",
             ["#0b1f0f", "#14401c", "#1f6b2b", "#3a9443", "#7fc07a", "#d5efcd"], "corine",
             "Parte del suelo de cada hexágono cubierta de bosque (CORINE Land Cover 2018).", land("forest")),
        lens("farmland", "land", "Cultivos", "l-farmland", "🚜", "parte del suelo", "pct", "linear", "neutral",
             ["#141d05", "#2f4510", "#557019", "#84a02a", "#b8cf55", "#eef7b8"], "corine",
             "Parte del suelo de cada hexágono dedicada a cultivos, olivares, viñedos y frutales (CORINE).",
             land("crop")),
        lens("developed", "land", "Suelo urbano", "l-developed", "🏙️", "parte del suelo", "pct", "linear",
             "neutral", ["#121218", "#2c2c3c", "#4b4b66", "#727294", "#a3a3c2", "#e2e2f0"], "corine",
             "Parte del suelo de cada hexágono construida: ciudades, industria, infraestructuras (CORINE).",
             land("developed")),
    ]
    for l in lenses:
        have = sum(v is not None for v in l["values"])
        print(f"    {l['id']:15s} {have} hexes, domain {l['domain']}")
    write_web("lenses.json", {"vintage": f"Eurostat {latest}, INE", "groups": GROUPS, "lenses": lenses})
