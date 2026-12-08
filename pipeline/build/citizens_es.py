"""Citizens for Spain: each city's mix of people for the City View's person figures, from INE's annual census
(ine_censo).

Five rows per city (one municipality): employed people by occupation (CNO-11 major groups), residents by age,
where employed residents work (their own municipality, elsewhere in the province, in another province), people 15+
by completed education and residents by place of birth. Categories INE could not assign ("No consta", "no hay
información sobre el lugar de trabajo") are left out of a row's total, so shares are of the people with a known
answer. The rows come from different census years (see `years`); INE publishes each table on its own calendar.

The national row is Spain's own total where INE gives one (place of birth, place of work) and otherwise the sum of
the municipalities in the table (those of 500 inhabitants or more: about 98.5% of the population).

Icon counts (`figures`) use largest-remainder rounding, as in the US builder; `specialists` uses the same rule.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.paths import WEB_DATA
from ..core.store import load_interim_payload, write_web
from .citizens import MAX_HIGH, MAX_LOW, MIN_SHARE, SPECIALIST_HIGH, SPECIALIST_LOW, largest_remainder

REQUIRES = ["ine_censo", "cities.json"]
PRODUCES = ["citizens.json"]
REGIONS = ("spain",)

FIGURES = {"workforce": 20, "age": 10, "commute": 10}
NATIONAL = "ES"


def _g(key, label, icon, parts, source):
    return {"key": key, "label": label, "icon": icon, "lines": source, "_parts": parts}


# row → (interim tables, categories); a category adds up the interim keys in `_parts` ("table:key").
GROUPS = {
    "workforce": [
        _g("executive", "Directores y gerentes", "c-executive", ["occupation:1"], "CNO-11 gran grupo 1"),
        _g("scholar", "Profesionales científicos e intelectuales", "c-scholar", ["occupation:2"], "CNO-11 gran grupo 2"),
        _g("engineer", "Técnicos y profesionales de apoyo", "c-engineer", ["occupation:3"], "CNO-11 gran grupo 3"),
        _g("clerk", "Empleados de oficina", "c-clerk", ["occupation:4"], "CNO-11 gran grupo 4"),
        _g("service", "Restauración, servicios personales, protección y ventas", "c-service", ["occupation:5"],
           "CNO-11 gran grupo 5"),
        _g("farmer", "Agricultura, ganadería, silvicultura y pesca", "c-farmer", ["occupation:6"], "CNO-11 gran grupo 6"),
        _g("builder", "Artesanos y oficios de la industria y la construcción", "c-builder", ["occupation:7"],
           "CNO-11 gran grupo 7"),
        _g("maker", "Operadores de instalaciones y maquinaria, y montadores", "c-maker", ["occupation:8"],
           "CNO-11 gran grupo 8"),
        _g("laborer", "Ocupaciones elementales", "c-laborer", ["occupation:9"], "CNO-11 gran grupo 9"),
    ],
    "age": [
        _g("child", "Menores de 16 años", "c-child", ["age_all:lt16"], "tabla 70381"),
        _g("young", "De 16 a 34 años", "c-young", ["age_16:16_34"], "tabla 76306"),
        _g("midlife", "De 35 a 54 años", "c-midlife", ["age_16:35_54"], "tabla 76306"),
        _g("senior", "De 55 a 74 años", "c-senior", ["age_16:55_74"], "tabla 76306"),
        _g("elder", "75 años y más", "c-elder", ["age_16:ge75"], "tabla 76306"),
    ],
    "commute": [
        _g("local", "Trabajan en su propio municipio", "c-local", ["workplace:same_muni"], "tabla 69986"),
        _g("province", "En otro municipio de su provincia", "c-province", ["workplace:same_prov"], "tabla 69986"),
        _g("region", "En otra provincia de su comunidad", "c-region", ["workplace:same_region"], "tabla 69986"),
        _g("far", "En otra comunidad autónoma", "c-far", ["workplace:other_region"], "tabla 69986"),
    ],
    "education": [
        _g("primary", "Sin estudios o con primaria", "c-primary", ["education:AA", "education:10"], "tabla 66621"),
        _g("lower_secondary", "ESO o equivalente", "c-lower-secondary", ["education:2"], "tabla 66621"),
        _g("upper_secondary", "Bachillerato o FP de grado medio", "c-upper-secondary",
           ["education:BE", "education:BP"], "tabla 66621"),
        _g("vocational", "FP de grado superior", "c-vocational", ["education:CI"], "tabla 66621"),
        _g("university", "Grado, diplomatura o licenciatura", "c-university", ["education:CJ", "education:CK"],
           "tabla 66621"),
        _g("postgraduate", "Máster o doctorado", "c-postgraduate", ["education:CL", "education:CM"], "tabla 66621"),
    ],
    "nativity": [
        _g("muni", "En el mismo municipio", "c-muni", ["birthplace:same_muni"], "tabla 68540"),
        _g("province", "En otro municipio de la provincia", "c-province", ["birthplace:same_prov"], "tabla 68540"),
        _g("region", "En otra provincia de la comunidad", "c-region", ["birthplace:same_region"], "tabla 68540"),
        _g("other_region", "En otra comunidad autónoma", "c-other-region", ["birthplace:other_region"], "tabla 68540"),
        _g("abroad", "En el extranjero", "c-abroad", ["birthplace:abroad"], "tabla 68540"),
    ],
}
ROW_LABELS = {
    "workforce": "Ocupados de 16 y más años por ocupación",
    "age": "Residentes por edad",
    "commute": "Ocupados por lugar de trabajo",
    "education": "Población de 15 y más años por estudios terminados",
    "nativity": "Residentes por lugar de nacimiento",
}
# row → the interim table that gives each category's year
ROW_TABLE = {"workforce": "occupation", "age": "age_16", "commute": "workplace", "education": "education",
             "nativity": "birthplace"}


def row(get, name: str) -> dict | None:
    """One row from `get(table, key)` (people or None)."""
    counts = {}
    for g in GROUPS[name]:
        vals = [get(*p.split(":")) for p in g["_parts"]]
        if any(v is None for v in vals):
            return None
        counts[g["key"]] = round(sum(vals))
    total = sum(counts.values())
    if total <= 0:
        return None
    out = {"total": total, "counts": counts, "shares": {k: round(v / total, 3) for k, v in counts.items()}}
    if name in FIGURES:
        out["figures"] = largest_remainder(counts, FIGURES[name])
    if name == "education":
        out["university_plus"] = round((counts["university"] + counts["postgraduate"]) / total, 4)
    if name == "nativity":
        out["foreign_born"] = round(counts["abroad"] / total, 4)
    if name == "commute":
        out["local"] = round(counts["local"] / total, 4)
    return out


def build() -> None:
    payload = load_interim_payload("ine_censo")
    tables = payload["data"]["tables"]
    years = payload["data"]["years"]
    cities = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))

    def city_get(code):
        def get(table, key):
            return (tables[table]["municipalities"].get(code) or {}).get(key)
        return get

    sums: dict[str, dict] = {}
    for t, v in tables.items():
        acc: dict[str, float] = {}
        for code, cats in v["municipalities"].items():
            if code == NATIONAL:
                continue
            for k, n in cats.items():
                acc[k] = acc.get(k, 0) + n
        sums[t] = acc

    def nat_get(table, key):
        if table == "workplace":
            table = "workplace_es"
        own = tables[table]["municipalities"].get(NATIONAL)
        return (own or sums[table]).get(key)

    national = {name: row(nat_get, name) for name in GROUPS}
    national["specialists"] = []
    out = {}
    for c in cities:
        get = city_get(c["id"])
        parts = {name: row(get, name) for name in GROUPS}
        if all(v is None for v in parts.values()):
            out[c["id"]] = None
            continue
        parts["specialists"] = specialists_es(parts, national)
        parts["reliable"] = True
        out[c["id"]] = parts
    groups = {name: [{k: v for k, v in g.items() if k != "_parts"} for g in gs] for name, gs in GROUPS.items()}
    row_years = {name: years[ROW_TABLE[name]][-1] for name in GROUPS}
    doc = {
        "version": 1,
        "vintage": payload.get("vintage") or "INE, Censo anual de población",
        "year": max(row_years.values()),
        "years": row_years,
        "sources": ["ine_censo"],
        "figures": dict(FIGURES),
        "rows": dict(ROW_LABELS),
        "groups": groups,
        "rule": {
            "specialist_high": SPECIALIST_HIGH, "specialist_low": SPECIALIST_LOW, "min_share": MIN_SHARE,
            "max_high": MAX_HIGH, "max_low": MAX_LOW,
            "text": f"Las figuras se redondean por el método del mayor resto, así que cada fila suma exacto. Un "
                    f"grupo destaca cuando su peso es al menos {str(SPECIALIST_HIGH).replace(".", ",")} veces o como mucho "
                    f"{str(SPECIALIST_LOW).replace(".", ",")} veces el de España (se ignoran los grupos de menos del {MIN_SHARE:.0%} aquí "
                    f"y en España); se listan hasta {MAX_HIGH} por arriba y {MAX_LOW} por abajo. Los casos que el "
                    f"INE no pudo clasificar («No consta») quedan fuera de los totales.",
        },
        "national": national,
        "cities": out,
    }
    write_web("citizens.json", doc)


def specialists_es(r: dict, nat: dict) -> list[dict]:
    """The US rule (citizens.specialists) over this file's rows."""
    hi, lo = [], []
    for name in GROUPS:
        a, b = r.get(name), nat.get(name)
        if not a or not b:
            continue
        for k, n in a["counts"].items():
            s, ns = n / a["total"], b["counts"][k] / b["total"]
            if not ns or not n or (s < MIN_SHARE and ns < MIN_SHARE):
                continue  # a zero is structural here: one-province communities have no "other province" in them
            ratio = s / ns
            item = {"row": name, "key": k, "share": round(s, 3), "national": round(ns, 3), "ratio": round(ratio, 2)}
            if ratio >= SPECIALIST_HIGH:
                hi.append(item)
            elif ratio <= SPECIALIST_LOW:
                lo.append(item)
    hi.sort(key=lambda x: -x["ratio"])
    lo.sort(key=lambda x: x["ratio"])
    return hi[:MAX_HIGH] + lo[:MAX_LOW]


# ---------------------------------------------------------------------------------------------- check


def check(web_dir: Path) -> list[tuple[str, str]]:
    p = Path(web_dir) / "citizens.json"
    if not p.exists():
        return [("NOTE", "citizens.json: missing (optional, skipped)")]
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except ValueError as exc:
        return [("FAIL", f"citizens.json: invalid JSON ({exc})")]
    if "ine_censo" not in (doc.get("sources") or []):
        return [("NOTE", "citizens.json: not built from the Spanish census (skipped)")]
    out: list[tuple[str, str]] = []
    bad = lambda m: out.append(("FAIL", f"citizens.json: {m}"))  # noqa: E731
    n_rows = {name: 0 for name in GROUPS}
    for cid, r in {"national": doc.get("national"), **(doc.get("cities") or {})}.items():
        if r is None:
            continue
        for name in GROUPS:
            v = r.get(name)
            if v is None:
                continue
            n_rows[name] += 1
            keys = [g["key"] for g in GROUPS[name]]
            if list(v.get("counts", {})) != keys:
                bad(f"{cid}: {name} categories differ from groups")
            elif sum(v["counts"].values()) != v["total"]:
                bad(f"{cid}: {name} counts do not add up to the total")
            if name in FIGURES and sum((v.get("figures") or {}).values()) != FIGURES[name]:
                bad(f"{cid}: {name} figures do not add up to {FIGURES[name]}")
    if any(lv == "FAIL" for lv, _ in out):
        return out
    return [("PASS", "citizens.json: rows per kind (with the national row): "
                     + ", ".join(f"{k} {v}" for k, v in n_rows.items()))]
