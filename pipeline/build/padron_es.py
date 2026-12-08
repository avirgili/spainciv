"""Spain's municipalities with their official population. A helper, not a builder.

Population and growth come from INE's official municipal figures (source `ine_padron`, the latest year declared
official); names and areas from Eurostat GISCO's LAU table (source `gisco_lau`). Both use INE's 5-digit codes. A
municipality created after the LAU edition keeps INE's name and has no area.
"""

from __future__ import annotations

from ..core.store import load_interim, load_interim_payload

SOURCES = ["gisco_lau", "ine_padron"]  # add to a builder's REQUIRES


def municipalities() -> dict:
    """{vintage, year, growth_from, municipalities: {code: {name, population, population_<growth_from>, area_km2}}}"""
    lau = load_interim("gisco_lau")["municipalities"]
    padron_payload = load_interim_payload("ine_padron")
    padron = padron_payload["data"]
    before_key = f"population_{padron['growth_from']}"
    out = {}
    for code, p in padron["municipalities"].items():
        g = lau.get(code) or {}
        out[code] = {
            "name": g.get("name") or p["name"],
            "population": p["population"],
            before_key: p.get(before_key),
            "area_km2": g.get("area_km2"),
        }
    return {
        "vintage": padron_payload["vintage"],
        "year": padron["year"],
        "growth_from": padron["growth_from"],
        "municipalities": out,
    }
