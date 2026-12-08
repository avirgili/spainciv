"""Districts for Spain: each city's real industry specialisation as strategy-game districts, from INE's annual
census (ine_censo: employed residents by CNAE-2009 section, A–U).

The US builder uses jobs counted where the employer is (BLS QCEW, detailed industries). The Spanish census counts
employed people where they live and publishes municipalities only by section (one letter), so a district here is a
set of sections and its specialities are the sections themselves. "No consta" is left out of every total. Spain's
figures are the sum of the municipalities of 500 inhabitants or more (about 98.5% of the population).

The rule is the US one (published in the file as `rule`), with smaller thresholds for jobs because a Spanish city is
one municipality, not a metro area:
* A district appears when the location quotient (LQ) of its sections is at least MIN_LQ and it has at least
  MIN_JOBS employed residents or MIN_SHARE of the city's, or when one of its sections alone has an LQ of at least
  SPECIALTY_LQ with at least SPECIALTY_JOBS people or SPECIALTY_SHARE of the city's (never under MIN_JOBS).
* Districts are ranked by strength = people above the national norm (emp - emp / LQ); up to MAX_PER_CITY.
* Transport and storage (H) is a Harbor in a city with a hex on or next to the sea or a lake, and a Logistics hub
  inland.
* The city type `badge` follows the US rule; the Government plaza's badge is 'Capital de España' in Madrid and
  'Sede de gobierno autonómico' in the seats of the regional governments.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..core.hexgrid import HexGrid
from ..core.paths import WEB_DATA
from ..core.store import load_interim, load_interim_payload, write_web

REQUIRES = ["ine_censo", "_world", "cities.json"]
PRODUCES = ["districts.json"]
REGIONS = ("spain",)

MIN_LQ = 1.25
MIN_JOBS = 500
MIN_SHARE = 0.01
SPECIALTY_LQ = 3.0
SPECIALTY_JOBS = 2000
SPECIALTY_SHARE = 0.02
MAX_PER_CITY = 5
TOP_INDUSTRIES = 8
BADGE_LQ = 4.0
BADGE_SHARE = 0.05
BADGE_SUB_LQ = 1.5  # a section names the city type from this LQ (sections are broad: 3× is rare)

SECTIONS = {
    "A": "Agricultura, ganadería, silvicultura y pesca", "B": "Industrias extractivas",
    "C": "Industria manufacturera", "D": "Energía eléctrica, gas y vapor",
    "E": "Agua, saneamiento y residuos", "F": "Construcción", "G": "Comercio y reparación de vehículos",
    "H": "Transporte y almacenamiento", "I": "Hostelería", "J": "Información y comunicaciones",
    "K": "Finanzas y seguros", "L": "Actividades inmobiliarias", "M": "Actividades profesionales, científicas y técnicas",
    "N": "Actividades administrativas y servicios auxiliares", "O": "Administración pública y defensa",
    "P": "Educación", "Q": "Sanidad y servicios sociales", "R": "Actividades artísticas, recreativas y de entretenimiento",
    "S": "Otros servicios", "T": "Hogares que emplean personal doméstico", "U": "Organismos extraterritoriales",
}

# Seats of the regional governments (INE codes); Madrid is the national capital (cities.json `capital`).
REGIONAL_SEATS = {
    "15078": "Santiago de Compostela", "33044": "Oviedo", "39075": "Santander", "01059": "Vitoria-Gasteiz",
    "31201": "Pamplona", "26089": "Logroño", "50297": "Zaragoza", "08019": "Barcelona", "46250": "Valencia",
    "07040": "Palma", "30030": "Murcia", "41091": "Sevilla", "06083": "Mérida", "45168": "Toledo",
    "47186": "Valladolid", "35016": "Las Palmas de Gran Canaria", "38038": "Santa Cruz de Tenerife",
    "51001": "Ceuta", "52001": "Melilla", "28079": "Madrid",
}


def _d(id, name, color, sections, sub, badge, labels, description, caveat=None):
    return {
        "id": id, "name": name, "icon": "d-" + id.replace("_", "-"), "color": color, "naics": sections,
        "own": [], "sub": sub, "badge": {"id": badge[0], "label": badge[1], "labels": labels},
        "description": description, "caveat": caveat,
    }


CATALOG = [
    _d("campus", "Campus", "#4a7bd0", ["J", "M", "P"],
       {"J": "Informática y telecomunicaciones", "M": "Servicios profesionales y científicos", "P": "Enseñanza"},
       ("scientific", "Ciudad del conocimiento"),
       {"J": "Ciudad tecnológica", "M": "Ciudad del conocimiento", "P": "Ciudad universitaria"},
       "Ciencia, tecnología y enseñanza: informática y telecomunicaciones, servicios profesionales, científicos "
       "y técnicos, y educación (de las escuelas a las universidades)."),
    _d("commercial_hub", "Centro financiero", "#d0a23a", ["K", "L"],
       {"K": "Banca y seguros", "L": "Inmobiliarias"},
       ("commercial", "Ciudad de negocios"), {"K": "Plaza financiera", "L": "Ciudad inmobiliaria"},
       "Finanzas, seguros y actividades inmobiliarias."),
    _d("industrial_zone", "Zona industrial", "#c2643a", ["B", "C"],
       {"B": "Minas y canteras", "C": "Industria manufacturera"},
       ("industrial", "Ciudad industrial"), {"B": "Ciudad minera", "C": "Ciudad fabril"},
       "Industria manufacturera e industrias extractivas (minas y canteras)."),
    _d("harbor", "Puerto", "#2f8fb0", ["H"], {"H": "Transporte y almacenamiento"},
       ("maritime", "Ciudad portuaria"), {"H": "Ciudad portuaria"},
       "Transporte y almacenamiento en una ciudad costera: puertos, navieras, logística y transporte por "
       "carretera, ferrocarril o avión.",
       "El censo no separa el transporte marítimo: solo las ciudades junto al mar o a un lago tienen Puerto."),
    _d("logistics", "Nudo logístico", "#6a8fb8", ["H"], {"H": "Transporte y almacenamiento"},
       ("logistic", "Nudo de transportes"), {"H": "Nudo de transportes"},
       "Transporte y almacenamiento en una ciudad del interior: logística, transporte por carretera, "
       "ferrocarril y aeropuertos."),
    _d("theater_square", "Barrio de las artes", "#a15bc4", ["R"], {"R": "Artes, deporte y ocio"},
       ("cultural", "Ciudad de la cultura"), {"R": "Ciudad de la cultura"},
       "Actividades artísticas, recreativas y de entretenimiento: teatros, museos, deporte, juego y ocio."),
    _d("entertainment_complex", "Complejo turístico", "#d0508a", ["I"], {"I": "Hostelería"},
       ("entertainment", "Ciudad turística"), {"I": "Ciudad turística"},
       "Hostelería: hoteles, alojamientos turísticos, restaurantes y bares."),
    _d("government_plaza", "Plaza de gobierno", "#8a9a5b", ["O"], {"O": "Administración pública y defensa"},
       ("governmental", "Ciudad administrativa"), {"O": "Ciudad administrativa"},
       "Administración pública, defensa y Seguridad Social: ministerios, consejerías, ayuntamientos, "
       "juzgados, policía y Fuerzas Armadas.",
       "Incluye a los militares: el censo no los separa del resto de la administración."),
    _d("encampment", "Plaza militar", "#8a4a3a", [], {},
       ("militaristic", "Ciudad militar"), {},
       "Instalaciones militares de la ciudad (capa Militar, datos de OpenStreetMap).",
       "El censo no separa el empleo militar, así que este distrito sale solo de las instalaciones."),
    _d("aqueduct", "Acueducto y presa", "#3aa0a0", ["D", "E"],
       {"D": "Energía", "E": "Agua y residuos"},
       ("utility", "Ciudad de servicios públicos"), {"D": "Ciudad de la energía", "E": "Ciudad del agua"},
       "Suministro de electricidad, gas y vapor, y de agua, saneamiento y gestión de residuos."),
]
BY_ID = {d["id"]: d for d in CATALOG}
IDS = [d["id"] for d in CATALOG]

def _dec(x: float) -> str:
    return f"{x:g}".replace(".", ",")


def _n(x: int) -> str:
    return f"{x:,}".replace(",", ".")


RULE_TEXT = (
    f"Un distrito aparece cuando sus ramas de actividad tienen un cociente de localización (el peso de esas ramas "
    f"entre los ocupados de la ciudad dividido por su peso en España) de al menos {_dec(MIN_LQ)} y suman al menos "
    f"{_n(MIN_JOBS)} ocupados o el {MIN_SHARE:.0%} de los de la ciudad, o cuando una sola de sus ramas tiene un "
    f"cociente de al menos {_dec(SPECIALTY_LQ)} con al menos {_n(SPECIALTY_JOBS)} ocupados o el {SPECIALTY_SHARE:.0%} de "
    f"los de la ciudad. Se ordenan por los ocupados que superan la norma nacional (ocupados menos ocupados entre "
    f"el cociente); como mucho {MAX_PER_CITY} por ciudad. El transporte es Puerto en las ciudades junto al mar o a "
    f"un lago y Nudo logístico en el interior. El tipo de ciudad sale del distrito más fuerte, o de uno con un "
    f"cociente de al menos {_dec(BADGE_LQ)} y al menos el {BADGE_SHARE:.0%} de los ocupados si lo hay, y lleva el nombre de su rama más destacada cuando esta llega a {_dec(BADGE_SUB_LQ)} veces; 'Capital de "
    f"España' y 'Sede de gobierno autonómico' solo van a Madrid y a las sedes de los gobiernos autonómicos. "
    f"El censo cuenta a los ocupados donde viven, no donde trabajan, y solo por secciones de la CNAE (una letra)."
)


def _r(x, nd=3):
    return None if x is None else round(x, nd)


def lq(emp, total, nat_emp, nat_total):
    if emp is None or not total or not nat_emp or not nat_total:
        return None
    return (emp / total) / (nat_emp / nat_total)


def excess(emp, q) -> float:
    return emp * (1 - 1 / q) if emp and q and q > 1 else 0.0


def known_total(row: dict) -> int:
    return sum(v for k, v in row.items() if k in SECTIONS)


def evaluate(row: dict, nat: dict, coastal: bool) -> list[dict]:
    total, nat_total = known_total(row), known_total(nat)
    out = []
    if not total:
        return out
    for d in CATALOG:
        if not d["naics"] or (d["id"] == "harbor" and not coastal) or (d["id"] == "logistics" and coastal):
            continue
        emp = sum(row.get(s, 0) for s in d["naics"])
        dlq = lq(emp, total, sum(nat.get(s, 0) for s in d["naics"]), nat_total)
        share = emp / total
        broad = dlq is not None and dlq >= MIN_LQ and (emp >= MIN_JOBS or share >= MIN_SHARE)
        subs = []
        for s in d["sub"]:
            se = row.get(s, 0)
            if se < MIN_JOBS:
                continue
            slq = lq(se, total, nat.get(s, 0), nat_total)
            if slq is not None and slq > 1:
                subs.append((s, slq, se, excess(se, slq)))
        special = [x for x in subs if x[1] >= SPECIALTY_LQ and (x[2] >= SPECIALTY_JOBS or x[2] >= SPECIALTY_SHARE * total)]
        best_sub = max(special or subs, key=lambda x: x[3], default=None)
        if len(d["naics"]) == 1:
            best_sub = None  # the district is its only section: no speciality to name
            special = []
        if not (broad or special):
            continue
        strength = max(excess(emp, dlq) if broad else 0, best_sub[3] if special else 0)
        out.append({
            "id": d["id"], "lq": _r(dlq, 2), "emp": emp, "share": _r(share, 4), "avg_pay": None,
            "sub": best_sub[0] if best_sub else None, "sub_lq": _r(best_sub[1], 2) if best_sub else None,
            "sub_emp": best_sub[2] if best_sub else None, "sub_lower_bound": False if best_sub else None,
            "via": "broad" if broad else "specialty", "strength": round(strength),
            "suppressed": 0, "lower_bound": False,
        })
    out.sort(key=lambda r: -r["strength"])
    return out[:MAX_PER_CITY]


def badge_for(dists: list[dict], city_id: str, capital: bool) -> dict | None:
    if not dists:
        return None
    extreme = [d for d in dists if d["lq"] is not None and d["lq"] >= BADGE_LQ and (d["share"] or 0) >= BADGE_SHARE]
    best = max(extreme, key=lambda d: d["strength"]) if extreme else dists[0]
    d = BY_ID[best["id"]]
    sub = best["sub"]
    use_sub = sub is not None and best["sub_lq"] is not None and best["sub_lq"] >= BADGE_SUB_LQ
    label = d["badge"]["labels"].get(sub, d["badge"]["label"]) if use_sub else d["badge"]["label"]
    if d["id"] == "government_plaza":
        if capital:
            label = "Capital de España"
        elif city_id in REGIONAL_SEATS:
            label = "Sede de gobierno autonómico"
    if use_sub:
        text = f"{d['sub'][sub]}: {best['sub_lq']:.1f}× el peso que tiene en España".replace(".", ",")
    else:
        text = f"{d['name']}: {best['lq']:.1f}× el peso que tiene en España".replace(".", ",")
    return {"id": d["badge"]["id"], "label": label, "district": d["id"], "text": text, "basis": "censo"}


def coastal_cities(cities: list[dict], world_i: dict) -> set[str]:
    """Ids of cities with a footprint hex on or next to the sea or a lake (rivers do not count)."""
    grid = HexGrid(**world_i["grid"])
    water = world_i["water"]
    out = set()
    for c in cities:
        cells = c.get("footprint") or ([c["cell"]] if c.get("cell") is not None else [])
        if any(water[n] > 0 for cell in cells for n in [cell, *grid.neighbours(cell)] if 0 <= n < len(water)):
            out.add(c["id"])
    return out


def build() -> None:
    payload = load_interim_payload("ine_censo")
    data = payload["data"]
    act = data["tables"]["activity"]
    munis, prev = act["municipalities"], act.get("previous") or {}
    years = data["years"]["activity"]
    world_i = load_interim("_world")
    cities = json.loads((WEB_DATA / "cities.json").read_text(encoding="utf-8"))
    coastal = coastal_cities(cities, world_i)

    nat: dict[str, int] = {}
    for code, row in munis.items():
        for k, v in row.items():
            nat[k] = nat.get(k, 0) + v
    nat_total = known_total(nat)
    industries = {s: {"title": t, "es_emp": nat.get(s, 0)} for s, t in SECTIONS.items()}

    out_cities = {}
    for c in cities:
        row = munis.get(c["id"])
        if not row or not known_total(row):
            out_cities[c["id"]] = None
            continue
        total = known_total(row)
        before = prev.get(c["id"]) or {}
        top = []
        for s in SECTIONS:
            e = row.get(s, 0)
            if e < MIN_JOBS or s == "U":  # extraterritorial bodies: a few embassies, not an industry of the city
                continue
            ilq = lq(e, total, nat.get(s, 0), nat_total)
            p = before.get(s)
            top.append({"naics": s, "emp": e, "lq": _r(ilq, 2), "avg_pay": None,
                        "oty_pct": _r(e / p - 1, 4) if p else None, "suppressed": 0, "lower_bound": False})
        top.sort(key=lambda r: -(r["lq"] or 0))
        dists = evaluate(row, nat, c["id"] in coastal)
        out_cities[c["id"]] = {
            "emp": total, "avg_pay": None, "top": top[:TOP_INDUSTRIES], "districts": dists,
            "badge": badge_for(dists, c["id"], bool(c.get("capital"))),
        }

    doc = {
        "version": 1,
        "vintage": f"INE, Censo anual de población {years[-1]}: ocupados por rama de actividad (CNAE-2009)",
        "year": years[-1],
        "change_from": years[0] if len(years) > 1 else None,
        "sources": ["ine_censo"],
        "basis": "residence",
        "rule": {"min_lq": MIN_LQ, "min_jobs": MIN_JOBS, "min_share": MIN_SHARE, "specialty_lq": SPECIALTY_LQ,
                 "specialty_jobs": SPECIALTY_JOBS, "specialty_share": SPECIALTY_SHARE,
                 "max_per_city": MAX_PER_CITY, "harbor_needs_water": True, "badge_lq": BADGE_LQ,
                 "badge_share": BADGE_SHARE, "badge_sub_lq": BADGE_SUB_LQ, "text": RULE_TEXT},
        "catalog": CATALOG,
        "industries": industries,
        "national": {"emp": nat_total, "avg_pay": None},
        "cities": out_cities,
        "counties": {},
    }
    write_web("districts.json", doc)


# ---------------------------------------------------------------------------------------------- check


def check(web_dir: Path) -> list[tuple[str, str]]:
    p = Path(web_dir) / "districts.json"
    if not p.exists():
        return [("NOTE", "districts.json: missing (optional, skipped)")]
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except ValueError as exc:
        return [("FAIL", f"districts.json: invalid JSON ({exc})")]
    if "ine_censo" not in (doc.get("sources") or []):
        return [("NOTE", "districts.json: not built from the Spanish census (skipped)")]
    out: list[tuple[str, str]] = []
    bad = lambda m: out.append(("FAIL", f"districts.json: {m}"))  # noqa: E731
    if [d.get("id") for d in doc.get("catalog") or []] != IDS:
        bad("catalog ids differ")
    counts = {i: 0 for i in IDS}
    n_badge = 0
    for cid, row in (doc.get("cities") or {}).items():
        if row is None:
            continue
        dl = row.get("districts") or []
        if len(dl) > MAX_PER_CITY:
            bad(f"{cid}: more than {MAX_PER_CITY} districts")
        for d in dl:
            if d.get("id") not in counts:
                bad(f"{cid}: unknown district {d.get('id')!r}")
            else:
                counts[d["id"]] += 1
        b = row.get("badge")
        if b:
            n_badge += 1
            if b.get("district") not in {d.get("id") for d in dl}:
                bad(f"{cid}: badge does not name one of its districts")
        elif dl:
            bad(f"{cid}: districts but no badge")
    if any(lv == "FAIL" for lv, _ in out):
        return out
    return [("PASS", f"districts.json: {len(doc.get('cities') or {})} cities, {n_badge} with a city type"),
            ("NOTE", "districts.json: cities per district: " + ", ".join(f"{k} {v}" for k, v in counts.items()))]
