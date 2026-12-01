"""Spain's autonomous communities and provinces from Eurostat GISCO (NUTS 2024, 1:3 million).

NUTS 2 is the autonomous communities (plus the autonomous cities of Ceuta and Melilla) and NUTS 3 the provinces,
except that the Balearic and Canary Islands are split by island. The interim keeps the same shape as
`census_boundaries` (states / counties), so the `world` builder treats both alike:

    states:   [{"fips": "ES30", "abbr": "MD", "name": "Comunidad de Madrid", "rings": [...]}]
    counties: [{"geoid": "ES300", "name": "Madrid", "state_fips": "ES30", "rings": [...]}]

The NUTS codes are also the keys of Eurostat's regional statistics (GDP, employment...), which later steps use.
"""

from ..core.geo import geojson_rings, load_geojson
from ..core.source import Source, SourceInfo

YEAR = 2024
SCALE = "03M"  # 1:3 million: detail of ~1 km, plenty for 7 km hexes
BASE = "https://gisco-services.ec.europa.eu/distribution/v2/nuts/geojson"
COUNTRY = "ES"

# ISO 3166-2:ES codes of the autonomous communities, the short labels the map shows.
ABBR = {
    "ES11": "GA", "ES12": "AS", "ES13": "CB", "ES21": "PV", "ES22": "NC", "ES23": "RI", "ES24": "AR",
    "ES30": "MD", "ES41": "CL", "ES42": "CM", "ES43": "EX", "ES51": "CT", "ES52": "VC", "ES53": "IB",
    "ES61": "AN", "ES62": "MC", "ES63": "CE", "ES64": "ML", "ES70": "CN",
}


class GiscoNuts(Source):
    info = SourceInfo(
        id="gisco_nuts",
        title=f"NUTS {YEAR} boundaries, 1:3 million (autonomous communities & provinces)",
        publisher="Eurostat GISCO",
        homepage="https://ec.europa.eu/eurostat/web/gisco/geodata/statistical-units/territorial-units-statistics",
        license="© EuroGeographics for the administrative boundaries; free reuse with attribution",
        description="Generalized outlines of Spain's autonomous communities (NUTS 2) and provinces (NUTS 3; the "
        "Balearic and Canary Islands by island). Used to decide which community and province each hex belongs to.",
        used_for=["Map: land vs. water", "Autonomous community borders", "Province lookup for lenses"],
    )

    LEVELS = {"states": 2, "counties": 3}

    def _name(self, level: int) -> str:
        return f"NUTS_RG_{SCALE}_{YEAR}_4326_LEVL_{level}.geojson"

    def fetch(self, force=False):
        for level in self.LEVELS.values():
            self.download(f"{BASE}/{self._name(level)}", self._name(level), force=force)

    def _features(self, level: int):
        for f in load_geojson(self.raw_dir / self._name(level)):
            p = f["properties"]
            if p["CNTR_CODE"] == COUNTRY:
                yield p, geojson_rings(f["geometry"])

    def process(self):
        states = [
            {"fips": p["NUTS_ID"], "abbr": ABBR.get(p["NUTS_ID"], p["NUTS_ID"]), "name": p["NAME_LATN"].strip(), "rings": rings}
            for p, rings in self._features(self.LEVELS["states"])
        ]
        counties = [
            {"geoid": p["NUTS_ID"], "name": p["NAME_LATN"].strip(), "state_fips": p["NUTS_ID"][:4], "rings": rings}
            for p, rings in self._features(self.LEVELS["counties"])
        ]
        print(f"    {len(states)} autonomous communities, {len(counties)} provinces / islands")
        return {
            "vintage": f"NUTS {YEAR}, 1:3 million",
            "_files": [self._name(level) for level in self.LEVELS.values()],
            "states": states,
            "counties": counties,
        }
