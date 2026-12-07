"""The map itself: hex grid, land/water, relief, land cover, states, counties, rivers.

Also saves interim "_world" (grid + projection + per-cell state/county/water/cover)
so the other builders can drop their data onto the same hexes.
"""

from __future__ import annotations

import math
from collections import Counter

from ..core.geo import AlbersEllipsoid, MapProjection, Shape, ShapeIndex
from ..core.hexgrid import SQRT3, HexGrid
from ..core.region import REGION
from ..core.store import load_interim, save_interim, write_web

# Land cover: NLCD in the US, CORINE (translated to NLCD classes) in Spain.
REQUIRES = [REGION.boundaries, "natural_earth", "etopo", REGION.cover]
PRODUCES = ["_world", "world.json"]

HEX_RADIUS_KM = REGION.hex_radius_km
MARGIN_KM = REGION.margin_km
# Parts of the country left off the map: AK, HI and the territories; Canarias (outside the Spanish window).
EXCLUDE = {"02", "15", "60", "66", "69", "72", "78"}

# Cell owner codes (besides state index >= 0)
WATER, FOREIGN = -1, -2

# --- tables (written to world.json so the frontend and Almanac read one definition) ---------

LAND, OCEAN, COAST, LAKE = range(4)
TIDAL_SEA_SHARE = 0.5  # share of ETOPO samples below 0 m that keeps a sea-centred hex as water
COAST_DEPTH_M = -200
WATER_TABLE = [
    {"id": LAND, "name": "Tierra", "rule": "Al menos 4 de los 7 puntos de muestra del hexágono (el centro y 6 más) caen dentro de una comunidad autónoma o de un país vecino, salvo que el centro sea mar y la altitud media de ETOPO1 esté a nivel del mar o por debajo, o lo estén al menos la mitad de sus puntos (las bahías y rías anchas siguen siendo agua)."},
    {"id": OCEAN, "name": "Océano", "color": "#1b4266", "rule": "Mar de más de 200 m de profundidad y sin tierra al lado."},
    {"id": COAST, "name": "Costa", "color": "#2d6d97", "rule": "Mar junto a un hexágono de tierra, o de menos de 200 m de profundidad (media de ETOPO1)."},
    {"id": LAKE, "name": "Lago", "color": "#3a80b0", "rule": "Hexágono de agua (la mayoría de sus 7 puntos fuera de tierra) con más puntos de lago de Natural Earth que de mar, o por encima del nivel del mar."},
]

WATER_NOTE = (
    "Census 1:20M state outlines and Natural Earth 1:50m country and lake outlines don't meet exactly. A sea hex whose "
    "ETOPO1 mean is above sea level (and under half of its samples below it) becomes land when at least 4 of its 6 neighbours are land, or when it touches both "
    "US and foreign land; it takes the neighbours' majority owner. Narrow reservoirs that cover less than half a hex "
    "are land, and their river is drawn through them. Tidal bays stay water when the hex centre is sea and its "
    "ETOPO1 mean is at or below sea level or at least half of its ETOPO1 samples are. A sea hex's "
    "elevation is the mean of its ETOPO1 samples below sea level (its water depth)."
)

FLAT, HILLS, MOUNTAINS, PEAKS = range(4)
LAND_MIN_ALT_M = -100  # ETOPO samples below this inside a land hex are treated as sea floor
RELIEF_TABLE = [
    {"id": FLAT, "name": "Llano", "rule": "Desviación típica de la altitud dentro del hexágono menor de 85 m."},
    {"id": HILLS, "name": "Colinas", "rule": "Desviación típica de la altitud de 85 m o más."},
    {"id": MOUNTAINS, "name": "Montañas", "rule": "Desviación típica de la altitud de 260 m o más, o altitud media de 2.300 m o más."},
    {"id": PEAKS, "name": "Cumbres", "rule": "Altitud media de 2.700 m o más (alta montaña)."},
]
RELIEF_NOTE = (
    "From ETOPO1 samples (~9 km apart, about 20 per hex) with altitude ≥ -100 m, so bays and sea floor don't "
    "count; all samples are used if none qualify. Water hexes are always flat."
)

URBAN_MIN_PCT = 30
# id, key, name, colour, NLCD codes, rule. Ids are fixed by docs/DATA_CONTRACTS.md.
COVER = [
    (1, "forest_deciduous", "Bosque de frondosas", "#4f7a35", [41], "El bosque es el grupo más extenso del hexágono y las frondosas (CORINE 311) su tipo principal."),
    (2, "forest_evergreen", "Bosque de coníferas", "#2f5a3a", [42], "El bosque es el grupo más extenso y las coníferas (CORINE 312) su tipo principal."),
    (3, "forest_mixed", "Bosque mixto", "#43703f", [43], "El bosque es el grupo más extenso y el bosque mixto (CORINE 313) su tipo principal."),
    (4, "scrub", "Matorral y desierto", "#c9b07a", [52], "El matorral es el grupo más extenso: matorral mediterráneo, landas, vegetación escasa (CORINE 322-324, 333)."),
    (5, "grassland", "Pastizal", "#a9b35a", [71, 21], "Los pastizales naturales (CORINE 321) y las zonas verdes urbanas (141-142) son el grupo más extenso."),
    (6, "pasture", "Prados y dehesas", "#8fb04e", [81], "Los prados, las dehesas y los mosaicos con vegetación natural (CORINE 231, 243, 244) son el grupo más extenso."),
    (7, "cropland", "Cultivos", "#c2b84e", [82], "Los cultivos (secano, regadío, arrozales, viñedos, frutales, olivares; CORINE 211-242) son el grupo más extenso."),
    (8, "wetland", "Humedal", "#4f8a6e", [90, 95], "Los humedales (marismas, turberas, zonas intermareales; CORINE 411-423) son el grupo más extenso."),
    (9, "urban", "Urbano", "#8a8378", [22, 23, 24], f"El suelo construido (CORINE 111-133: tejido urbano, industria, infraestructuras) es el {URBAN_MIN_PCT}% o más de la tierra del hexágono, haya lo que haya además."),
    (10, "barren", "Improductivo", "#bfae95", [31], "Los espacios sin vegetación (playas, roquedos, salinas, minas; CORINE 331-332, 422, 131-132) son el grupo más extenso."),
    (11, "ice", "Hielo y nieve", "#e8eef2", [12], "Los glaciares y nieves perpetuas (CORINE 335) son el grupo más extenso."),
]
COVER_NOTE = (
    "From NLCD 2021 (~2 km pixels), sampled on a 2 km lattice inside each US hex (about 400 points). Open water (11) "
    "and no-data pixels are ignored; shares are of the remaining land points, rounded to whole percent, and the urban "
    "threshold is applied to the rounded developed share. NLCD covers only the lower 48, so foreign hexes (Canada, "
    "Mexico, the Caribbean) have cover 0 (none)."
)
if REGION.cover == "corine":
    COVER_NOTE = (
        "From CORINE Land Cover 2018 (~0.8 km pixels, read from the IGN's map service), sampled on a 1 km lattice "
        "inside each Spanish hex (about 150 points). Each CORINE class counts as its closest NLCD class (olive groves, "
        "vineyards and orchards as cropland; dehesa and pastures as pasture; matorral as scrub); the codes in this "
        "table are those NLCD classes. Water and no-data pixels are ignored; shares are of the remaining land points, "
        "rounded to whole percent. Foreign hexes (Portugal, France, Morocco...) have cover 0 (none)."
    )
# Groups competing for the dominant cover (urban is decided by its threshold first).
GROUPS = {
    "forest": (41, 42, 43), "scrub": (52,), "grassland": (71, 21), "pasture": (81,), "cropland": (82,),
    "wetland": (90, 95), "barren": (31,), "ice": (12,),
}
FOREST_ID = {41: 1, 42: 2, 43: 3}
GROUP_ID = {"scrub": 4, "grassland": 5, "pasture": 6, "cropland": 7, "wetland": 8, "barren": 10, "ice": 11}
URBAN_ID = 9
PCT = {
    "forest": (41, 42, 43), "crop": (82,), "pasture": (81,), "grass": (71, 21), "shrub": (52,),
    "wetland": (90, 95), "developed": (22, 23, 24),
}
# Spacing of the land-cover sample lattice inside a hex: ~400 points per 25 km US hex, ~150 per 7 km Spanish hex.
COVER_STEP_KM = 2.0 if REGION.cover == "nlcd" else 1.0

# Rivers: Natural Earth scalerank 1 (largest) to 10+. The 1:10m set ranks Spain's main rivers 5-9.
RIVER_MAX_RANK = 8 if REGION.ne_scale == "50m" else 9
# Natural Earth 1:10m lost the accented letters of some names.
RIVER_NAME_FIXES = {"Mio": "Miño", "Zncara": "Záncara", "Sane": "Saône"}


def classify_relief(mean: float, std: float) -> int:
    if mean >= 2700:
        return PEAKS
    if std >= 260 or mean >= 2300:
        return MOUNTAINS
    if std >= 85:
        return HILLS
    return FLAT


def is_valley_floor(samples: list) -> bool:
    """True when the lower 60% of a hex's land samples is flat lowland (within 60 m, under 400 m): the hex is mostly
    valley floor even if a range at its edge makes the whole hex's spread look hilly or mountainous."""
    if len(samples) < 6:
        return False
    v = sorted(samples)
    lo = v[: max(3, int(len(v) * 0.6))]
    return lo[-1] < 400 and lo[-1] - lo[0] < 60


def dominant_cover(counts: Counter, land: int) -> int:
    """Cover id for a hex from its NLCD class counts (land = points that are not water or no-data)."""
    if not land:
        return 0
    if round(100 * sum(counts[c] for c in (22, 23, 24)) / land) >= URBAN_MIN_PCT:  # same rounding as pct.developed
        return URBAN_ID
    best, best_n = None, 0
    for g, codes in GROUPS.items():  # dict order breaks ties
        n = sum(counts[c] for c in codes)
        if n > best_n:
            best, best_n = g, n
    if best is None:
        return 0  # only developed land below the urban threshold
    if best == "forest":
        return FOREST_ID[max((41, 42, 43), key=lambda c: counts[c])]
    return GROUP_ID[best]


def simplify(points: list[tuple[float, float]], min_km: float) -> list[tuple[float, float]]:
    out = [points[0]]
    for p in points[1:-1]:
        if math.dist(p, out[-1]) >= min_km:
            out.append(p)
    out.append(points[-1])
    return out


def clip_segment(p, q, w, h):
    """Liang–Barsky: the part of segment p→q inside [0,w]×[0,h], or None."""
    (x0, y0), (x1, y1) = p, q
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for pk, qk in ((-dx, x0), (dx, w - x0), (-dy, y0), (dy, h - y0)):
        if pk == 0:
            if qk < 0:
                return None
            continue
        t = qk / pk
        if pk < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return None
    return (x0 + t0 * dx, y0 + t0 * dy), (x0 + t1 * dx, y0 + t1 * dy)


def clip_polyline(pts, w, h) -> list[list[tuple[float, float]]]:
    """Split a polyline into the pieces that lie inside the map rectangle."""
    pieces, cur = [], []
    for p, q in zip(pts, pts[1:]):
        seg = clip_segment(p, q, w, h)
        if seg is None:
            if len(cur) >= 2:
                pieces.append(cur)
            cur = []
            continue
        a, b = seg
        if cur and math.dist(cur[-1], a) < 1e-9:
            cur.append(b)
        else:
            if len(cur) >= 2:
                pieces.append(cur)
            cur = [a, b]
        if b != q:  # left the map inside this segment
            pieces.append(cur)
            cur = []
    if len(cur) >= 2:
        pieces.append(cur)
    return pieces


def land_runs(pts, is_land, step: float = 2.0) -> list[list[tuple[float, float]]]:
    """Split a projected polyline (densified every `step` km) into the runs whose points satisfy is_land."""
    runs, cur = [], []
    for k, (p, q) in enumerate(zip(pts, pts[1:])):
        n = max(1, math.ceil(math.dist(p, q) / step))
        for j in range(0 if k == 0 else 1, n + 1):
            t = j / n
            pt = (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]))
            if is_land(pt):
                cur.append(pt)
            else:
                if len(cur) >= 2:
                    runs.append(cur)
                cur = []
    if len(cur) >= 2:
        runs.append(cur)
    return runs


def join_lines(lines: list[list[tuple[float, float]]], tol: float = 0.5) -> list[list[tuple[float, float]]]:
    """Greedily join polylines whose ends meet (within `tol` km), reversing pieces as needed."""
    lines = [list(l) for l in lines]
    joined = True
    while joined:
        joined = False
        for a in range(len(lines)):
            for b in range(len(lines)):
                if a == b or not lines[a] or not lines[b]:
                    continue
                la, lb = lines[a], lines[b]
                for la2, lb2 in ((la, lb), (la, lb[::-1]), (la[::-1], lb), (la[::-1], lb[::-1])):
                    if math.dist(la2[-1], lb2[0]) <= tol:
                        lines[a] = la2 + lb2[1:]
                        lines[b] = []
                        joined = True
                        break
        lines = [l for l in lines if l]
    return lines


def hex_lattice(radius: float, step: float) -> list[tuple[float, float]]:
    """Offsets of a square lattice (spacing `step`) that fall inside a pointy-top hex."""
    half_w = SQRT3 / 2 * radius
    n = int(radius // step) + 1
    out = []
    for iy in range(-n, n + 1):
        for ix in range(-n, n + 1):
            x, y = (ix + 0.5) * step, (iy + 0.5) * step
            if abs(x) <= half_w and abs(y) <= radius - abs(x) / SQRT3:
                out.append((x, y))
    return out


def majority(values: list, centre) -> object:
    """Most common value; ties go to `centre` if it is among the tied, else to the first seen."""
    counts = Counter(values)
    top = max(counts.values())
    tied = [v for v in counts if counts[v] == top]
    return centre if centre in tied else tied[0]


def land_cover_from_nlcd(nlcd, grid, proj, owner, cover, pct) -> None:
    """Fill cover[] and pct{} of the country's hexes from a land-cover grid in NLCD classes: NLCD itself (EPSG:5070,
    metres) or CORINE (EPSG:4326, degrees)."""
    if nlcd.get("crs") == "EPSG:4326":
        to_grid = proj.inverse  # map km → lon/lat
    else:
        albers = AlbersEllipsoid()  # NLCD is in EPSG:5070

        def to_grid(x, y):
            return albers(*proj.inverse(x, y))
    legend = nlcd["legend"]
    # The main grid, then any extra grids (an inset's own window, e.g. Canarias) for points outside it.
    grids = [(g["rows"], g["x0"], g["dx"], g["y0"], g["dy"], g["cols"], len(g["rows"]))
             for g in [nlcd, *nlcd.get("extra", [])]]

    def sample(ex, ey):
        for rows, x0, dx, y0, dy, ncols, nrows in grids:
            c, r = round((ex - x0) / dx), round((ey - y0) / dy)
            if 0 <= c < ncols and 0 <= r < nrows:
                return rows[r][c]
        return None

    lattice = hex_lattice(HEX_RADIUS_KM, COVER_STEP_KM)
    no_cover = 0
    for i in range(grid.size):
        if owner[i] < 0:
            continue
        cx, cy = grid.center(*grid.col_row(i))
        counts: Counter = Counter()
        for ox, oy in lattice:
            ch = sample(*to_grid(cx + ox, cy + oy))
            if ch is not None:
                counts[ch] += 1
        counts = Counter({legend[ch]: n for ch, n in counts.items()})
        land = sum(n for code, n in counts.items() if code not in (0, 11))
        cover[i] = dominant_cover(counts, land)
        if not land:
            no_cover += 1
            continue
        for k, codes in PCT.items():
            pct[k][i] = round(100 * sum(counts[c] for c in codes) / land)
    print(f"    {len(lattice)} land-cover points per hex; {no_cover} hexes of the country without land-cover samples")


def build() -> None:
    bounds = load_interim(REGION.boundaries)
    ne = load_interim("natural_earth")
    etopo = load_interim("etopo")
    nlcd = load_interim(REGION.cover)

    states = [s for s in bounds["states"] if s["fips"] not in EXCLUDE]
    states.sort(key=lambda s: s["name"])
    counties = [c for c in bounds["counties"] if c["state_fips"] not in EXCLUDE]
    counties.sort(key=lambda c: c["geoid"])

    # Projection: fit the country's outline (its insets in their boxes) with a margin.
    probe = MapProjection(0, 0, 0)  # map km = (Albers x, -Albers y)
    xs, ys = [], []
    for s in states:
        for ring in s["rings"]:
            for lon, lat in ring:
                x, y = probe(lon, lat)
                xs.append(x)
                ys.append(-y)
    for b in probe.inset_boxes():  # the whole box, frame included, is on the map
        xs += [b["x0"], b["x1"]]
        ys += [-b["y0"], -b["y1"]]
    proj = MapProjection(min(xs), max(ys), MARGIN_KM)
    width = max(xs) - min(xs) + 2 * MARGIN_KM
    height = max(ys) - min(ys) + 2 * MARGIN_KM
    grid = HexGrid.covering(width, height, HEX_RADIUS_KM)
    print(f"    grid {grid.cols}×{grid.rows} = {grid.size} hexes of {HEX_RADIUS_KM:g} km")

    def shape(rings):
        return Shape([[proj(lon, lat) for lon, lat in r] for r in rings])

    state_idx = ShapeIndex([shape(s["rings"]) for s in states])
    county_idx = ShapeIndex([shape(c["rings"]) for c in counties], cell_km=60)
    foreign_idx = ShapeIndex([shape(c["rings"]) for c in ne["countries"]], cell_km=200)
    lake_idx = ShapeIndex([shape(l["rings"]) for l in ne["lakes"]])

    # --- elevation statistics per hex (land samples and all samples) -----------------------------
    stats_all = [[0, 0.0, 0.0] for _ in range(grid.size)]
    stats_land = [[0, 0.0, 0.0] for _ in range(grid.size)]
    samples_land = [[] for _ in range(grid.size)]  # land altitudes, for the peak height and the valley-floor test
    below_sea = [0] * grid.size  # ETOPO samples below 0 m ...
    below_sum = [0.0] * grid.size  # ... and their altitude sum
    skipped_in_box = 0
    for lat, lon, alt in zip(etopo["lat"], etopo["lon"], etopo["alt"]):
        x, y = proj(lon, lat)
        i = grid.cell_at(x, y)
        if i < 0:
            continue
        if proj.window_of(lon, lat) < 0 and proj.inset_at(x, y) >= 0:
            skipped_in_box += 1  # real sea under an inset's box: the box shows the inset instead
            continue
        if alt < 0:
            below_sea[i] += 1
            below_sum[i] += alt
        for st in (stats_all[i], stats_land[i]) if alt >= LAND_MIN_ALT_M else (stats_all[i],):
            st[0] += 1
            st[1] += alt
            st[2] += alt * alt
        if alt >= LAND_MIN_ALT_M:
            samples_land[i].append(alt)

    def sea_share(i):
        return below_sea[i] / stats_all[i][0] if stats_all[i][0] else 0.0

    def mean_std(st):
        n, s1, s2 = st
        if not n:
            return None, None
        m = s1 / n
        return m, math.sqrt(max(0.0, s2 / n - m * m))

    # --- ownership: majority of 7 sample points --------------------------------------------------
    # The centre plus six points 60% of the way to each corner. Each point is lake, a state, foreign
    # land or other water; the majority decides (the centre breaks ties). All seven also give an
    # area-weighted county mix for lenses.
    offsets = [(0.0, 0.0)] + [
        (0.6 * HEX_RADIUS_KM * math.cos(math.radians(60 * k - 30)), 0.6 * HEX_RADIUS_KM * math.sin(math.radians(60 * k - 30)))
        for k in range(6)
    ]
    owner = [WATER] * grid.size
    water = [OCEAN] * grid.size
    for i in range(grid.size):
        cx, cy = grid.center(*grid.col_row(i))
        kinds = []
        for dx, dy in offsets:
            x, y = cx + dx, cy + dy
            if lake_idx.locate(x, y) >= 0:
                kinds.append("lake")
            elif (s := state_idx.locate(x, y)) >= 0:
                kinds.append(s)
            elif foreign_idx.locate(x, y) >= 0 and proj.inset_at(x, y) < 0:
                kinds.append(FOREIGN)
            else:
                kinds.append("sea")
        land = [k for k in kinds if not isinstance(k, str)]
        m_all, _ = mean_std(stats_all[i])
        # Tidal bays (Chesapeake, Mobile, Biscayne, Puget Sound) are narrower than half a hex; keep them
        # water when the centre is sea and the hex is mostly at or below sea level in ETOPO1.
        tidal = kinds[0] == "sea" and m_all is not None and (m_all <= 0 or sea_share(i) >= TIDAL_SEA_SHARE)
        if len(land) * 2 > len(kinds) and not tidal:
            us = [k for k in land if k >= 0]
            n_foreign = len(land) - len(us)
            if len(us) > n_foreign or (len(us) == n_foreign and kinds[0] != FOREIGN):
                owner[i] = majority(us, kinds[0])
            else:
                owner[i] = FOREIGN
            water[i] = LAND
        else:
            wet = [k for k in kinds if isinstance(k, str)]
            # Points in neither the lake nor the land outlines are usually sea, but next to a lake they are
            # mostly gaps between the two datasets' shorelines, so a lake hex needs only to be above sea level.
            above_sea = m_all is not None and m_all > 0
            lakeish = "lake" in wet and (above_sea or majority(wet, kinds[0] if kinds[0] in wet else "lake") == "lake")
            water[i] = LAKE if lakeish else OCEAN

    # Sliver fix: Census (1:20M) and Natural Earth (1:50m) outlines don't meet exactly, leaving water hexes
    # on land along the 49th parallel and the Rio Grande. A non-lake water hex whose ETOPO mean is above sea
    # level becomes land if at least 4 of its neighbours are land, or if it touches both US and foreign land.
    # It takes its land neighbours' majority owner.
    slivers = []
    for i in range(grid.size):
        if water[i] != OCEAN:
            continue
        m, _ = mean_std(stats_all[i])
        land_nb = [owner[j] for j in grid.neighbours(i) if water[j] == LAND]
        border = FOREIGN in land_nb and any(o >= 0 for o in land_nb)
        if m is not None and m > 0 and sea_share(i) < TIDAL_SEA_SHARE and (len(land_nb) >= 4 or border):
            slivers.append((i, Counter(land_nb).most_common(1)[0][0]))
    for i, o in slivers:
        owner[i], water[i] = o, LAND
    print(f"    {len(slivers)} sliver water hexes turned into land: {[i for i, _ in slivers]}")

    # Territories smaller than a hex (Ceuta and Melilla, under 20 km² each) lose every hex to the majority rule.
    # Each gets the hex at the centre of its largest outline, so every state has at least one hex.
    has_hex = set(owner)
    tiny = []
    for k, s in enumerate(states):
        if k in has_hex:
            continue
        ring = max(s["rings"], key=len)
        lon = sum(p[0] for p in ring) / len(ring)
        lat = sum(p[1] for p in ring) / len(ring)
        i = grid.cell_at(*proj(lon, lat))
        if i >= 0:
            owner[i], water[i] = k, LAND
            tiny.append(s["name"])
    if tiny:
        print(f"    {len(tiny)} states smaller than a hex given their centre hex: {', '.join(tiny)}")

    # --- counties for US cells -------------------------------------------------------------------
    county = [-1] * grid.size
    county_samples: list[list[int]] = [[] for _ in range(grid.size)]
    for i in range(grid.size):
        if owner[i] >= 0:
            cx, cy = grid.center(*grid.col_row(i))
            county_samples[i] = [county_idx.locate(cx + dx, cy + dy) for dx, dy in offsets]
    # Hexes whose seven points all miss the county polygons (e.g. reclaimed slivers) borrow the most
    # common county of their same-state neighbours for the centre sample.
    borrowed = 0
    for i in range(grid.size):
        smp = county_samples[i]
        if smp and max(smp) < 0:
            nb = [k for j in grid.neighbours(i) if owner[j] == owner[i] for k in county_samples[j] if k >= 0]
            if nb:
                smp[0] = Counter(nb).most_common(1)[0][0]
                borrowed += 1
    # The hex's county must lie in its owner state (majority ownership can differ from the centre point):
    # the centre if it does, else the most common in-state sample, else any sample. county_samples keep
    # every point, so lenses still area-weight across state lines.
    county_state = [c["state_fips"] for c in counties]
    off_state = 0
    for i, smp in enumerate(county_samples):
        valid = [k for k in smp if k >= 0]
        if not valid:
            continue
        same = [k for k in valid if county_state[k] == states[owner[i]]["fips"]]
        pool = same or valid
        county[i] = smp[0] if smp[0] in pool else Counter(pool).most_common(1)[0][0]
        off_state += not same
    # A state with a single county (Ceuta, Melilla, Madrid…) fills any hex still without one.
    only_county = {}
    for k, c in enumerate(counties):
        only_county.setdefault(c["state_fips"], []).append(k)
    filled = 0
    for i in range(grid.size):
        if owner[i] >= 0 and county[i] < 0:
            ks = only_county.get(states[owner[i]]["fips"], [])
            if len(ks) == 1:
                county[i] = ks[0]
                county_samples[i] = [ks[0]] * len(offsets)
                filled += 1
    print(f"    {borrowed} hexes borrowed a neighbour's county; {off_state} have no county in their own state; "
          f"{filled} took their state's only county")

    # --- elevation, water depth classes and relief -------------------------------------------------
    elev = [0] * grid.size
    relief = [FLAT] * grid.size
    elev_max = [0] * grid.size  # highest land sample (m): snow on high ranges whose mean is held down by valleys
    valley_floor = 0
    no_elev = 0
    for i in range(grid.size):
        if water[i] == LAND:
            m, sd = mean_std(stats_land[i])
            if m is None:
                m, sd = mean_std(stats_all[i])
                m = None if m is None else max(m, 0.0)
            if m is None:
                no_elev += 1
                continue  # elev 0, flat
            elev[i] = round(m)
            relief[i] = classify_relief(max(m, 0.0), sd)
            if relief[i] in (HILLS, MOUNTAINS) and is_valley_floor(samples_land[i]):
                relief[i] -= 1  # mostly flat lowland with a range at one edge (the Central Valley's rim)
                valley_floor += 1
            if samples_land[i]:
                elev_max[i] = max(0, round(max(samples_land[i])))
        else:
            m, _ = mean_std(stats_all[i])
            if m is None:
                no_elev += 1
                elev[i] = -4000  # outside the elevation window: assume deep ocean
            elif water[i] != LAKE and below_sea[i]:
                elev[i] = round(below_sum[i] / below_sea[i])  # sea: mean depth of the samples under water
            else:
                elev[i] = min(round(m), 0)
            if water[i] == OCEAN:
                near_land = any(water[j] == LAND for j in grid.neighbours(i))
                water[i] = COAST if near_land or elev[i] > COAST_DEPTH_M else OCEAN
    print(f"    {no_elev} hexes without elevation samples; {valley_floor} valley-floor hexes eased one relief class; "
          f"{skipped_in_box} main-map samples under an inset box left out")

    # --- land cover from NLCD (or CORINE in NLCD classes) -------------------------------------------
    cover = [0] * grid.size
    pct = {k: [0] * grid.size for k in PCT}
    land_cover_from_nlcd(nlcd, grid, proj, owner, cover, pct)

    # --- rivers ----------------------------------------------------------------------------------
    # Lake centerlines are kept only where they cross land hexes (reservoirs narrower than half a hex,
    # e.g. Lake Sakakawea or Lake Mead), so rivers don't stop in the middle of land; over water hexes they go.
    def on_land(pt):
        c = grid.cell_at(*pt)
        return c >= 0 and water[c] == LAND

    by_river: dict[tuple, list] = {}
    for r in ne["rivers"]:
        if r["rank"] > RIVER_MAX_RANK:
            continue
        line = [proj(lon, lat) for lon, lat in r["line"]]
        if (r.get("featurecla") or "").startswith("Lake Centerline"):
            parts = [run for p in clip_polyline(line, width, height) for run in land_runs(p, on_land)]
        else:
            parts = clip_polyline(line, width, height)
        name = RIVER_NAME_FIXES.get(r["name"], r["name"])
        by_river.setdefault((name, r["rank"]), []).extend(parts)
    rivers = []
    for (name, rank), parts in by_river.items():
        for piece in join_lines(parts):
            if sum(math.dist(a, b) for a, b in zip(piece, piece[1:])) < 1.0:
                continue  # a corner clipped down to nothing
            pts = simplify(piece, 0.16 * HEX_RADIUS_KM)  # 4 km for 25 km hexes
            if len(pts) >= 2:
                rivers.append({"name": name, "rank": int(rank), "pts": [round(v, 1) for p in pts for v in p]})

    cover_table = [{"id": 0, "key": "none", "name": "Ninguno", "rule": "Agua, país extranjero o sin datos de usos del suelo."}] + [
        {"id": cid, "key": key, "name": name, "color": color, "nlcd": codes, "rule": rule}
        for cid, key, name, color, codes, rule in COVER
    ]
    tables = {
        "water": WATER_TABLE,
        "relief": RELIEF_TABLE,
        "cover": cover_table,
        "notes": {"water": WATER_NOTE, "relief": RELIEF_NOTE, "cover": COVER_NOTE},
    }
    states_out = [{"fips": s["fips"], "abbr": s["abbr"], "name": s["name"]} for s in states]
    write_web(
        "world.json",
        {
            "version": 2,
            "grid": grid.to_dict(),
            "width": round(width, 1),
            "height": round(height, 1),
            "margin": MARGIN_KM,
            "projection": proj.to_dict(),
            "owner": owner,
            "county": county,
            "elev": elev,
            "elev_max": elev_max,
            "water": water,
            "relief": relief,
            "cover": cover,
            "pct": pct,
            "tables": tables,
            "states": states_out,
            "counties": [{"geoid": c["geoid"], "name": c["name"]} for c in counties],
            "rivers": rivers,
            "insets": proj.inset_boxes(),
        },
    )
    save_interim(
        "_world",
        {
            "grid": grid.to_dict(),
            "projection": proj.to_dict(),
            "owner": owner,
            "county": county,
            "county_samples": county_samples,
            "states": [s["fips"] for s in states],
            "counties": [c["geoid"] for c in counties],
            "water": water,
            "cover": cover,
            "pct": pct,
        },
    )
