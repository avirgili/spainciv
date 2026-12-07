"""Housing in Spain from the Ministry of Housing (MIVAU) open data files.

* Rent: the Sistema Estatal de Referencia del Precio del Alquiler de Vivienda (SERPAVI), built from the income tax
  returns of landlords: the median monthly rent of the dwellings let in each municipality, per year, for flats
  (vivienda colectiva) and houses (unifamiliar), with the number of dwellings let. Kept: flats, else houses when a
  municipality has no figure for flats.
* Home value: the Estadística de Valor Tasado de Vivienda, the average appraised value of free-market housing in
  euros per m², per province and quarter (appraisals for mortgages). There is no municipal figure in the open files.
"""

import csv
import io

from ..core.source import Source, SourceInfo

BASE = "https://cdn.mivau.gob.es/portal-web-mivau/Datos_MIVAU/CSV"
RENT_FILE = "VDP001_01.csv"      # SERPAVI, municipalities
APPRAISAL_FILE = "VDP006_01.csv"  # valor tasado, provinces
# One-province communities appear only as community totals ("Total CCAA"): their province code.
ONE_PROVINCE = {"madrid": "28", "asturias": "33", "murcia": "30", "navarra": "31"}
HEADERS = {"User-Agent": "SpainCIV-pipeline/0.1 (open-data map)"}


def _num(text: str) -> float | None:
    text = (text or "").strip().replace(",", ".")
    try:
        return float(text) if text and text.lower() != "null" else None
    except ValueError:
        return None


class MivauVivienda(Source):
    info = SourceInfo(
        id="mivau_vivienda",
        title="Alquiler y valor de la vivienda (Ministerio de Vivienda)",
        publisher="Ministerio de Vivienda y Agenda Urbana",
        homepage="https://www.mivau.gob.es/",
        license="Reutilización libre citando la fuente (Ley 37/2007)",
        description="El alquiler mensual mediano de cada municipio (Sistema Estatal de Referencia del Precio del "
        "Alquiler de Vivienda, a partir de las declaraciones de la renta) y el valor tasado medio de la vivienda "
        "libre en €/m² de cada provincia (Estadística de Valor Tasado de Vivienda).",
        used_for=["Alquiler y esfuerzo del alquiler de las ciudades", "Valor de la vivienda", "Asesor de Prosperidad"],
    )

    def fetch(self, force=False):
        for name in (RENT_FILE, APPRAISAL_FILE):
            self.download(f"{BASE}/{name}", name, force=force, headers=HEADERS)

    def _rows(self, name: str):
        text = (self.raw_dir / name).read_text(encoding="utf-8-sig")
        return csv.DictReader(io.StringIO(text), delimiter=";")

    def process(self):
        # --- rent, per municipality and year ---
        rent: dict[str, dict] = {}
        for r in self._rows(RENT_FILE):
            code, kind, what, year = r["COD_POSTAL"].strip().zfill(5), r["TIPO_VIVIENDA"], r["ELEMENTO"], r["AÑO"]
            v = _num(r["VALOR"])
            if v is None:
                continue
            m = rent.setdefault(code, {"name": r["NOMBRE_MUNICIPIO"], "flats": {}, "houses": {}})
            series = m["flats" if kind == "COLECTIVA" else "houses"].setdefault(year, {})
            if what == "PRECIO" and r["TIPO_MEDIDA"] == "MEDIANA":
                series["rent"] = v
            elif what == "SUPERFICIE" and r["TIPO_MEDIDA"] == "MEDIANA":
                series["m2"] = v
            elif what == "VIVIENDA" and r["TIPO_MEDIDA"] == "RECUENTO":
                series["count"] = int(v)
        year = max(y for m in rent.values() for s in (m["flats"], m["houses"]) for y, v in s.items() if "rent" in v)
        municipalities = {}
        for code, m in rent.items():
            kind = "flats" if m["flats"].get(year, {}).get("rent") else "houses"
            s = m[kind]
            now = s.get(year, {})
            if not now.get("rent"):
                continue
            municipalities[code] = {
                "rent": now["rent"], "m2": now.get("m2"), "kind": kind,
                "count": (m["flats"].get(year, {}).get("count") or 0) + (m["houses"].get(year, {}).get("count") or 0),
                "series": {y: v["rent"] for y, v in sorted(s.items()) if v.get("rent")},
            }

        # --- appraised value, per province: the mean of the last four quarters ---
        quarters: dict[str, dict] = {}
        for r in self._rows(APPRAISAL_FILE):
            v = _num(r["Valor"])
            if r["Régimen"] != "Libre" or v is None:
                continue
            prov, ccaa = r["CPRO"].strip(), r["Comunidad_Autónoma"].lower()
            if prov and prov.lower() != "null":
                key = prov.zfill(2)
            elif r["Provincia"] == "Total CCAA":  # a community's total: Spain's, or a one-province community's
                key = "00" if "nacional" in ccaa else next((k for name, k in ONE_PROVINCE.items() if name in ccaa), None)
            else:
                key = None
            if key:
                quarters.setdefault(key, {})[(int(r["Año"]), int(r["Trimestre"]))] = v
        last = max(q for s in quarters.values() for q in s)
        window = sorted({q for s in quarters.values() for q in s if q <= last})[-4:]
        appraisal = {}
        for prov, s in quarters.items():
            vals = [s[q] for q in window if q in s]
            if len(vals) == 4:
                appraisal[prov] = round(sum(vals) / 4, 1)
        period = f"{window[0][0]}T{window[0][1]}–{window[-1][0]}T{window[-1][1]}"
        print(f"    rent {year}: {len(municipalities)} municipalities; appraised value {period}: "
              f"{len(appraisal)} provinces (Spain: {appraisal.get('00')} €/m²)")
        return {
            "vintage": f"Ministerio de Vivienda: SERPAVI {year}; valor tasado {period}",
            "_files": [RENT_FILE, APPRAISAL_FILE],
            "rent_year": int(year),
            "appraisal_period": period,
            "rent": municipalities,
            "appraisal_eur_m2": appraisal,
        }
