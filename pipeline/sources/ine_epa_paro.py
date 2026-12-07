"""Unemployment rate by province from INE's Labour Force Survey (EPA, Encuesta de Población Activa).

The EPA is quarterly and small provinces swing a lot from one quarter to the next (the Balearic Islands go from about
5% in summer to 14% in winter), so the map uses the mean of the latest four quarters: a year's average.
"""

import json

from ..core.source import Source, SourceInfo

TABLE = 65349  # Tasas de actividad, paro y empleo por provincia y sexo
QUARTERS = 4
URL = f"https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/{TABLE}?nult={QUARTERS}&tip=AM"
FILE = f"epa_{TABLE}_last{QUARTERS}.json"


class IneEpaParo(Source):
    info = SourceInfo(
        id="ine_epa_paro",
        title="Encuesta de Población Activa: tasa de paro por provincia",
        publisher="Instituto Nacional de Estadística (INE)",
        homepage="https://www.ine.es/dyngs/INEbase/operacion.htm?c=Estadistica_C&cid=1254736176918",
        license="Reutilización libre citando la fuente (© INE)",
        description=f"Tasa de paro (parados ÷ población activa), ambos sexos, por provincia (tabla {TABLE}). El mapa usa "
        f"la media de los últimos {QUARTERS} trimestres, porque la tasa de un solo trimestre varía mucho con las "
        "temporadas en las provincias pequeñas. Una ciudad muestra la tasa de su provincia.",
        used_for=["Paro de cada provincia, ciudad y de España"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        series = json.loads((self.raw_dir / FILE).read_text(encoding="utf-8"))
        rates, periods = {}, set()
        for s in series:
            name = s["Nombre"].strip()
            if not (name.startswith("Tasa de paro de la población.") and "Ambos sexos" in name and name.endswith("Total.")):
                continue
            code = next((m["Codigo"] for m in s.get("MetaData", []) if m.get("Codigo")), None)
            vals = [(d["Anyo"], d["T3_Periodo"], d["Valor"]) for d in s["Data"] if d.get("Valor") is not None]
            if not code or len(vals) < QUARTERS:
                continue
            vals.sort()
            periods.update(f"{y}{q}" for y, q, _ in vals)
            rates[code] = round(sum(v for _, _, v in vals[-QUARTERS:]) / QUARTERS / 100, 4)
        span = sorted(periods)
        if "00" not in rates or len(rates) < 53:
            raise ValueError(f"EPA table {TABLE}: expected Spain and 52 provinces, got {len(rates)} rates")
        print(f"    unemployment for {len(rates) - 1} provinces, {span[0]}-{span[-1]}; Spain {rates['00']:.1%}")
        return {
            "vintage": f"EPA, media {span[0]}-{span[-1]}",
            "_files": [FILE],
            "period": [span[0], span[-1]],
            "rates": rates,  # INE province code ("00" = Spain) → fraction
        }
