"""Who lives in each municipality, from INE's annual population census (Censo anual de población, Tempus API).

The census tables are too large to ask for whole (the API answers "restricciones de volumen"), so each category is
one request: the municipality dimension left open and every other dimension fixed to one value (usually "Total").
INE gives the municipality's 5-digit code in the series metadata (variable 19); provinces and the national row are
other variables and are skipped, so national figures are the sum of the municipalities in each table (the
"Municipios de 500 habitantes o más" tables leave out about 1.5% of Spain's people).

Tables (one per City View row, plus the industry mix for the districts):
  69991 ocupados de 16+ por ocupación (CNO-11, 1 dígito)                    → oficios
  69992 ocupados de 16+ por actividad (CNAE-2009, secciones A–U)             → distritos (dos años: variación)
  70381 población por edad (menores de 16 / total)                           → edad
  76306 población de 16+ por grupo de edad (16–34, 35–54, 55–74, 75+)         → edad
  66621 población de 15+ por nivel de estudios completados                   → estudios
  68540 población por relación entre lugar de nacimiento y de residencia      → origen (todos los municipios)
  69986 ocupados de 16+ por lugar de trabajo (capitales y principales ciudades) → dónde trabajan
  69967 ocupados de 16+ por lugar de trabajo (comunidades y provincias)     → dónde trabajan, total de España
"""

import json

from ..core.source import Source, SourceInfo

API = "https://servicios.ine.es/wstempus/js/ES"
SEX_TOTAL = "18:451"

# row → (table, fixed dimensions, category variable, {key: value id}, periods)
TABLES = {
    "occupation": (69991, [SEX_TOTAL], 456, {
        "total": 283982, "1": 22324, "2": 22374, "3": 22541, "4": 22672, "5": 22716, "6": 22807, "7": 22834,
        "8": 22948, "9": 23016, "nc": 370093}, 1),
    "activity": (69992, [SEX_TOTAL], 369, {
        "total": 23092, "A": 17296, "B": 17297, "C": 17298, "D": 17299, "E": 17300, "F": 17301, "G": 17302,
        "H": 17303, "I": 21896, "J": 17305, "K": 17306, "L": 17307, "M": 17308, "N": 17309, "O": 17310, "P": 17311,
        "Q": 17312, "R": 17313, "S": 17314, "T": 17315, "U": 21897, "nc": 417593}, 2),
    "age_all": (70381, [SEX_TOTAL, "845:322977"], None, {"total": "356:15668", "lt16": "357:10582"}, 1),
    "age_16": (76306, [SEX_TOTAL, "140:16476"], None, {
        "ge16": "357:10559", "16_34": "360:383002", "35_54": "360:383003", "55_74": "360:416486",
        "ge75": "357:298860"}, 1),
    "education": (66621, [SEX_TOTAL, "432:16420"], 137, {
        "total": 21331, "AA": 291080, "10": 291085, "2": 291086, "BE": 291095, "BP": 298750, "CI": 291106,
        "CJ": 291110, "CK": 291115, "CL": 291118, "CM": 291123}, 1),
    "birthplace": (68540, [SEX_TOTAL, "356:15668"], 771, {
        "total": 304582, "same_muni": 405099, "same_prov": 304584, "same_region": 370028, "other_region": 370029,
        "abroad": 304587}, 1),
    "workplace": (69986, [SEX_TOTAL, "456:283982"], 691, {
        "total": 298963, "same_muni": 417594, "same_prov": 417595, "same_region": 298965, "other_region": 298966,
        "unknown": 417596}, 1),
    # Spain's own row for the same question (the city table has no national total)
    "workplace_es": (69967, [SEX_TOTAL, "456:283982", "552:283976"], 691, {
        "total": 298963, "same_muni": 417594, "same_prov": 417595, "same_region": 298965, "other_region": 298966,
        "unknown": 417596}, 1),
}
NATIONAL = "ES"  # key of the national row (INE variable 349, "Total Nacional") where a table has one


def _file(row: str, key: str) -> str:
    return f"{row}_{key}.json"


class IneCenso(Source):
    info = SourceInfo(
        id="ine_censo",
        title="Censo anual de población: ocupación, actividad, edad, estudios y origen por municipio",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage="https://www.ine.es/dyngs/INEbase/operacion.htm?c=Estadistica_C&cid=1254736177092",
        license="Reutilización libre citando la fuente (© INE)",
        description="Tablas municipales del Censo anual de población del INE: ocupados por ocupación (CNO-11) y por "
        "rama de actividad (CNAE-2009), población por edad, por nivel de estudios y por lugar de nacimiento, y "
        "ocupados por lugar de trabajo. Cada categoría se pide aparte a la API Tempus del INE.",
        used_for=["Ciudadanos de la ficha de ciudad", "Distritos de la ficha de ciudad"],
    )

    def _url(self, row: str, key: str) -> str:
        table, fixed, var, values, periods = TABLES[row]
        val = values[key]
        tv = list(fixed) + [f"{var}:{val}" if var is not None else val]
        return f"{API}/DATOS_TABLA/{table}?nult={periods}&tip=M&" + "&".join(f"tv={t}" for t in tv)

    def fetch(self, force=False):
        for row, (_, _, _, values, _) in TABLES.items():
            for key in values:
                path = self.download(self._url(row, key), _file(row, key), force=force)
                doc = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(doc, list) or not doc:
                    self.discard(_file(row, key))
                    raise ValueError(f"INE census {row}/{key}: unexpected answer {str(doc)[:200]}")

    def process(self):
        out: dict[str, dict] = {}
        years: dict[str, list[int]] = {}
        files = []
        for row, (table, _, _, values, periods) in TABLES.items():
            data: dict[str, dict] = {}
            prev: dict[str, dict] = {}
            row_years = set()
            for key in values:
                name = _file(row, key)
                files.append(name)
                for s in json.loads((self.raw_dir / name).read_text(encoding="utf-8")):
                    meta = s.get("MetaData") or []
                    code = next((m.get("Codigo") for m in meta if m.get("FK_Variable") == 19), None)
                    if any(m.get("FK_Variable") == 349 for m in meta):
                        code = NATIONAL
                    elif not code or len(code) != 5:
                        continue  # provinces, communities
                    pts = sorted((d for d in s.get("Data") or [] if d.get("Valor") is not None), key=lambda d: d["Anyo"])
                    if not pts:
                        continue
                    data.setdefault(code, {})[key] = round(pts[-1]["Valor"])
                    row_years.add(pts[-1]["Anyo"])
                    if periods > 1 and len(pts) > 1:
                        prev.setdefault(code, {})[key] = round(pts[-2]["Valor"])
                        row_years.add(pts[-2]["Anyo"])
            if len(data) < (1 if row.endswith("_es") else 140):
                raise ValueError(f"INE census {row} (table {table}): only {len(data)} municipalities")
            out[row] = {"table": table, "municipalities": data}
            if prev:
                out[row]["previous"] = prev
            years[row] = sorted(row_years)
            print(f"    {row}: table {table}, {len(data)} municipalities, years {years[row]}")
        latest = max(max(y) for y in years.values())
        return {
            "vintage": f"INE, Censo anual de población (datos de {min(y[-1] for y in years.values())}–{latest})",
            "_files": files,
            "years": years,  # row → years present (the last is the one kept; "activity" keeps the one before too)
            "tables": out,   # row → {table, municipalities: {INE code or "ES": {category: people}}, previous?}
        }
