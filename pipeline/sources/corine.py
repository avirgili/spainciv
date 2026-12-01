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
LAT, LON = (REGION.lat_min, REGION.lat_max), (REGION.lon_min, REGION.lon_max)
PX_DEG = 1 / 120  # 0.5 arc-minute: ~0.7 km east-west, ~0.9 km north-south
WIDTH, HEIGHT = round((LON[1] - LON[0]) / PX_DEG), round((LAT[1] - LAT[0]) / PX_DEG)
URL = (
    "https://servicios.idee.es/wms-inspire/ocupacion-suelo?service=WMS&version=1.3.0&request=GetMap"
    f"&layers={LAYER}&styles=&crs=EPSG:4326&bbox={LAT[0]:g},{LON[0]:g},{LAT[1]:g},{LON[1]:g}"  # 1.3.0: lat,lon order
    f"&width={WIDTH}&height={HEIGHT}&format=image/png&format_options=antialiasing:off&transparent=true"
)
FILE = f"clc{YEAR}_lat{LAT[0]:g}_{LAT[1]:g}_lon{LON[0]:g}_{LON[1]:g}_{WIDTH}x{HEIGHT}.png"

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
        title=f"CORINE Land Cover {YEAR} (Spain)",
        publisher="Copernicus / European Environment Agency; served by the Instituto Geográfico Nacional (IDEE)",
        homepage="https://www.idee.es/",
        license="Free reuse with attribution (Copernicus Land Monitoring Service; © Instituto Geográfico Nacional)",
        description=f"44 land-cover classes for Spain ({YEAR}), mapped by the IGN's INSPIRE land-cover service and "
        f"read back from its standard CORINE colours on a {PX_DEG * 60:g} arc-minute grid (~0.8 km). Each CORINE class "
        "is translated to its closest NLCD class (olive groves, vineyards and other crops count as cropland, dehesa "
        "and pastures as pasture, matorral as scrub) so the map uses the same land-cover rules as the US map.",
        used_for=["Hex land cover (biomes)", "Forest / cropland / developed shares"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        width, height, pixels = read_png((self.raw_dir / FILE).read_bytes())
        if (width, height) != (WIDTH, HEIGHT):
            raise ValueError(f"CORINE image is {width}×{height}, expected {WIDTH}×{HEIGHT}")
        char = {code: LEGEND[nlcd] for code, (_, _, nlcd) in CLASSES.items()}
        found, unknown = Counter(), Counter()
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
        total = sum(found.values())
        if not total or sum(unknown.values()) > 0.01 * total:
            raise ValueError(f"CORINE image has {sum(unknown.values())} pixels in unknown colours "
                             f"(the service may have changed its style or scale): {unknown.most_common(5)}")
        print(f"    {total} CORINE pixels in {len(found)} classes; {sum(unknown.values())} in unknown colours")
        return {
            "vintage": f"CORINE Land Cover {YEAR}, ~0.8 km",
            "_files": [FILE],
            "crs": "EPSG:4326",
            # Pixel CENTRE of column 0 / row 0 and pixel size, in degrees (y size is negative: rows go south).
            "x0": LON[0] + PX_DEG / 2, "dx": (LON[1] - LON[0]) / WIDTH,
            "y0": LAT[1] - PX_DEG / 2, "dy": -(LAT[1] - LAT[0]) / HEIGHT,
            "cols": WIDTH, "rows_n": HEIGHT,
            "legend": {ch: code for code, ch in LEGEND.items()},
            "classes": {code: name for code, (_, name, _) in CLASSES.items()},
            "class_pixels": {code: found[code] for code in sorted(found)},
            "rows": rows,
        }
