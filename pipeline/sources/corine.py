"""CORINE Land Cover 2018 for Spain, read from the IGN's INSPIRE land-cover map service (WMS).

The service draws CORINE with the standard CORINE colours, one colour per class, so a PNG of the map (no
antialiasing) can be turned back into classes pixel by pixel. At ~0.8 km pixels the service shows all 44 CORINE
classes; at smaller scales it shows a 15-class generalisation, and at much larger scales it switches to SIOSE, so
the image size below is part of the contract (process() checks the colours it finds).

To reuse the `world` builder's land-cover rules, each CORINE class is translated to its closest NLCD class
(`TO_NLCD`), and the interim has the same shape as the `nlcd` interim.
"""

from collections import Counter

from ..core.png import read_png
from ..core.region import REGION
from ..core.source import Source, SourceInfo
from .nlcd import LEGEND

YEAR = 2018
LAYER = "LC.LandCoverSurfaces"
PX_DEG = 1 / 120  # 0.5 arc-minute: ~0.7 km east-west, ~0.9 km north-south
# One image per part of the map: the main window, kept to 34-44.8°N and 11°W-6.5°E (the Peninsula, Baleares, Ceuta
# and Melilla: beyond that is only sea, transparent pixels), then each inset's window (Canarias).
WINDOWS = [((max(REGION.lat_min, 34.0), min(REGION.lat_max, 44.8)), (max(REGION.lon_min, -11.0), REGION.lon_max))] + [
    ((i.lat_min, i.lat_max), (i.lon_min, i.lon_max)) for i in REGION.insets
]


def _size(lat, lon) -> tuple[int, int]:
    return round((lon[1] - lon[0]) / PX_DEG), round((lat[1] - lat[0]) / PX_DEG)


def _url(lat, lon) -> str:
    w, h = _size(lat, lon)
    return (
        "https://servicios.idee.es/wms-inspire/ocupacion-suelo?service=WMS&version=1.3.0&request=GetMap"
        f"&layers={LAYER}&styles=&crs=EPSG:4326&bbox={lat[0]:g},{lon[0]:g},{lat[1]:g},{lon[1]:g}"  # 1.3.0: lat,lon
        f"&width={w}&height={h}&format=image/png&format_options=antialiasing:off&transparent=true"
    )


def _file(lat, lon) -> str:
    w, h = _size(lat, lon)
    return f"clc{YEAR}_lat{lat[0]:g}_{lat[1]:g}_lon{lon[0]:g}_{lon[1]:g}_{w}x{h}.png"

# CORINE class: (standard colour, name, closest NLCD class)
CLASSES = {
    111: ("#e6004d", "Continuous urban fabric", 24),
    112: ("#ff0000", "Discontinuous urban fabric", 22),
    121: ("#cc4df2", "Industrial or commercial units", 23),
    122: ("#cc0000", "Road and rail networks", 23),
    123: ("#e6cccc", "Port areas", 23),
    124: ("#e6cce6", "Airports", 23),
    131: ("#a600cc", "Mineral extraction sites", 31),
    132: ("#a64d00", "Dump sites", 31),
    133: ("#ff4dff", "Construction sites", 22),
    141: ("#ffa6ff", "Green urban areas", 21),
    142: ("#ffe6ff", "Sport and leisure facilities", 21),
    211: ("#ffffa8", "Non-irrigated arable land", 82),
    212: ("#ffff00", "Permanently irrigated land", 82),
    213: ("#e6e600", "Rice fields", 82),
    221: ("#e68000", "Vineyards", 82),
    222: ("#f2a64d", "Fruit trees and berry plantations", 82),
    223: ("#e6a600", "Olive groves", 82),
    231: ("#e6e64d", "Pastures", 81),
    241: ("#ffe6a6", "Annual crops with permanent crops", 82),
    242: ("#ffe64d", "Complex cultivation patterns", 82),
    243: ("#e6cc4d", "Agriculture with significant natural vegetation", 81),
    244: ("#f2cca6", "Agro-forestry areas (dehesa)", 81),
    311: ("#80ff00", "Broad-leaved forest", 41),
    312: ("#00a600", "Coniferous forest", 42),
    313: ("#4dff00", "Mixed forest", 43),
    321: ("#ccf24d", "Natural grasslands", 71),
    322: ("#a6ff80", "Moors and heathland", 52),
    323: ("#a6e64d", "Sclerophyllous vegetation", 52),
    324: ("#a6f200", "Transitional woodland-shrub", 52),
    331: ("#e6e6e6", "Beaches, dunes, sands", 31),
    332: ("#cccccc", "Bare rocks", 31),
    333: ("#ccffcc", "Sparsely vegetated areas", 52),
    334: ("#000000", "Burnt areas", 52),
    335: ("#a6e6cc", "Glaciers and perpetual snow", 12),
    411: ("#a6a6ff", "Inland marshes", 95),
    412: ("#4d4dff", "Peat bogs", 95),
    421: ("#ccccff", "Salt marshes", 95),
    422: ("#e6e6ff", "Salines", 31),
    423: ("#a6a6e6", "Intertidal flats", 95),
    511: ("#00ccf2", "Water courses", 11),
    512: ("#80f2e6", "Water bodies", 11),
    521: ("#00ffa6", "Coastal lagoons", 11),
    522: ("#a6ffe6", "Estuaries", 11),
    523: ("#e6f2ff", "Sea and ocean", 11),
}
BY_COLOUR = {tuple(int(c[k:k + 2], 16) for k in (1, 3, 5)): code for code, (c, _, _) in CLASSES.items()}


class Corine(Source):
    info = SourceInfo(
        id="corine",
        title=f"CORINE Land Cover {YEAR} (España)",
        publisher="Copernicus / Agencia Europea de Medio Ambiente; servido por el Instituto Geográfico Nacional (IDEE)",
        homepage="https://www.idee.es/",
        license="Reutilización libre citando la fuente (Copernicus Land Monitoring Service; © Instituto Geográfico Nacional)",
        description=f"Las 44 clases de ocupación del suelo de España ({YEAR}), del servicio INSPIRE del IGN, "
        f"recuperadas de sus colores estándar de CORINE en una rejilla de {PX_DEG * 60:g} minutos de arco (~0,8 km). "
        "Cada clase se agrupa en un tipo de terreno del mapa (olivares, viñedos y demás cultivos como cultivos; "
        "dehesas y prados como prados; matorral mediterráneo como matorral).",
        used_for=["Tipo de terreno de cada hexágono", "Proporción de bosque, cultivo y suelo urbano"],
    )

    def fetch(self, force=False):
        for lat, lon in WINDOWS:
            self.download(_url(lat, lon), _file(lat, lon), force=force)

    def process(self):
        found, unknown = Counter(), Counter()
        grids = [self._grid(lat, lon, found, unknown) for lat, lon in WINDOWS]
        total = sum(found.values())
        if not total or sum(unknown.values()) > 0.01 * total:
            raise ValueError(f"CORINE images have {sum(unknown.values())} pixels in unknown colours "
                             f"(the service may have changed its style or scale): {unknown.most_common(5)}")
        print(f"    {total} CORINE pixels in {len(found)} classes; {sum(unknown.values())} in unknown colours")
        main, extra = grids[0], grids[1:]
        return {
            "vintage": f"CORINE Land Cover {YEAR}, ~0.8 km",
            "_files": [_file(lat, lon) for lat, lon in WINDOWS],
            "crs": "EPSG:4326",
            **main,  # the main window's grid
            "extra": extra,  # the insets' grids, same fields
            "legend": {ch: code for code, ch in LEGEND.items()},
            "classes": {code: name for code, (_, name, _) in CLASSES.items()},
            "class_pixels": {code: found[code] for code in sorted(found)},
        }

    def _grid(self, lat, lon, found: Counter, unknown: Counter) -> dict:
        width, height, pixels = read_png((self.raw_dir / _file(lat, lon)).read_bytes())
        if (width, height) != _size(lat, lon):
            raise ValueError(f"CORINE image is {width}×{height}, expected {_size(lat, lon)}")
        char = {code: LEGEND[nlcd] for code, (_, _, nlcd) in CLASSES.items()}
        rows = []
        for line in pixels:
            out = []
            for r, g, b, a in line:
                if a == 0:
                    out.append(".")  # transparent: outside Spain or sea
                    continue
                code = BY_COLOUR.get((r, g, b))
                if code is None:
                    unknown[(r, g, b)] += 1
                    out.append(".")
                    continue
                found[code] += 1
                out.append(char[code])
            rows.append("".join(out))
        return {
            # Pixel CENTRE of column 0 / row 0 and pixel size, in degrees (y size is negative: rows go south).
            "x0": lon[0] + (lon[1] - lon[0]) / width / 2, "dx": (lon[1] - lon[0]) / width,
            "y0": lat[1] - (lat[1] - lat[0]) / height / 2, "dy": -(lat[1] - lat[0]) / height,
            "cols": width, "rows_n": height,
            "rows": rows,
        }
