"""Household income by municipality from INE's household income distribution atlas (ADRH, Atlas de Distribución de
Renta de los Hogares), built from tax records.

INE publishes one table per province ("Indicadores de renta media y mediana"), each with the province's municipalities,
districts and census sections; only the municipalities (5-digit INE codes) are kept.
"""

import csv
import json

from ..core.source import Source, SourceInfo

API = "https://servicios.ine.es/wstempus/js/ES"
CSV = "https://www.ine.es/jaxiT3/files/t/es/csv_bdsc"
TABLES_FILE = "tablas_adrh.json"
TABLE_NAME = "Indicadores de renta media y mediana"
METRICS = {
    "Renta neta media por hogar": "per_household",
    "Renta neta media por persona": "per_person",
    "Mediana de la renta por unidad de consumo": "median_per_unit",
}


class IneAdrh(Source):
    info = SourceInfo(
        id="ine_adrh",
        title="Atlas de Distribución de Renta de los Hogares: renta por municipio",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage="https://www.ine.es/dyngs/INEbase/operacion.htm?c=Estadistica_C&cid=1254736177088",
        license="Reutilización libre citando la fuente (© INE)",
        description="Renta neta media por hogar y por persona de cada municipio, a partir de datos tributarios "
        "(tablas «Indicadores de renta media y mediana», una por provincia). La ficha de cada ciudad muestra la "
        "renta media por hogar de su municipio.",
        used_for=["Renta de cada ciudad", "Lente de renta por provincia"],
    )

    def _table_ids(self) -> list[int]:
        tables = json.loads((self.raw_dir / TABLES_FILE).read_text(encoding="utf-8"))
        return sorted(t["Id"] for t in tables if t["Nombre"].strip() == TABLE_NAME)

    def fetch(self, force=False):
        self.download(f"{API}/TABLAS_OPERACION/ADRH", TABLES_FILE, force=force)
        for tid in self._table_ids():
            path = self.download(f"{API}/DATOS_TABLA/{tid}?nult=1&tip=AM", f"adrh_{tid}.json", force=force)
            if self._too_big(path):
                # The API refuses tables over its size limit; the CSV export has the whole table (every year).
                self.download(f"{CSV}/{tid}.csv", f"adrh_{tid}.csv", force=force)

    @staticmethod
    def _too_big(path) -> bool:
        doc = json.loads(path.read_text(encoding="utf-8"))
        return isinstance(doc, dict) and "volumen" in str(doc.get("status", ""))

    def _from_csv(self, tid: int, municipalities: dict, years: set) -> None:
        """Latest year of each municipality's metrics, from INE's CSV export (; separated, Spanish number format)."""
        best: dict[tuple, tuple] = {}
        with open(self.raw_dir / f"adrh_{tid}.csv", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f, delimiter=";"):
                if row.get("Distritos") or row.get("Secciones"):
                    continue
                code = (row.get("Municipios") or "")[:5]
                key = METRICS.get((row.get("Indicadores de renta media") or "").strip())
                value = (row.get("Total") or "").replace(".", "").replace(",", ".")
                if not key or not code.isdigit() or not value:
                    continue
                year = int(row["Periodo"])
                if (code, key) not in best or year > best[(code, key)][0]:
                    best[(code, key)] = (year, float(value))
        for (code, key), (year, value) in best.items():
            years.add(year)
            municipalities.setdefault(code, {})[key] = value

    def process(self):
        municipalities: dict[str, dict] = {}
        years = set()
        ids = self._table_ids()
        files = [TABLES_FILE]
        for tid in ids:
            files.append(f"adrh_{tid}.json")
            if self._too_big(self.raw_dir / f"adrh_{tid}.json"):
                files.append(f"adrh_{tid}.csv")
                self._from_csv(tid, municipalities, years)
                continue
            for s in json.loads((self.raw_dir / f"adrh_{tid}.json").read_text(encoding="utf-8")):
                meta = s.get("MetaData") or []
                code = meta[0].get("Codigo", "") if meta else ""
                if len(code) != 5 or not code.isdigit():
                    continue  # districts and census sections
                parts = [p.strip() for p in s["Nombre"].split(". ")]
                key = METRICS.get(parts[2].rstrip(".")) if len(parts) > 2 else None
                data = [d for d in s["Data"] if d.get("Valor") is not None]
                if not key or not data:
                    continue
                years.add(data[-1]["Anyo"])
                municipalities.setdefault(code, {})[key] = data[-1]["Valor"]
        if len(municipalities) < 7000:
            raise ValueError(f"ADRH: only {len(municipalities)} municipalities with income data")
        year = max(years)
        print(f"    income for {len(municipalities)} municipalities from {len(ids)} tables, year {year}")
        return {
            "vintage": f"renta: INE ADRH {year}",
            "_files": files,
            "year": year,
            "municipalities": municipalities,  # INE code → {per_household, per_person, median_per_unit} (euros)
        }
