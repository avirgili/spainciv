"""Road freight between Spain's autonomous communities, from the Encuesta Permanente de Transporte de Mercancías por
Carretera (EPTMC) of the Ministry of Transport.

The yearly results book (a PDF of tables) has table 6.7, "Toneladas transportadas según Comunidades Autónomas de
origen y de destino": thousand tonnes carried by Spanish heavy lorries in the year, from each community (rows) to
each community (columns). It is the only origin-destination matrix of goods between communities that is published
openly. The table is printed over two pages; this source reads the text drawing commands of those two pages (the PDF
is plain text compressed with zlib, so the standard library is enough) and puts the cells back by their position.

Cell codes: "." means zero, ".." not significant (flows with the islands and with Ceuta and Melilla, which go by sea
and so are not road transport), "-" not applicable.
"""

import re
import unicodedata
import zlib

from ..core.source import Source, SourceInfo

YEAR = 2025
URL = f"https://www.transportes.gob.es/recursos_mfom/comodin/recursos/eptmc{YEAR}_tablas.pdf"
FILE = f"eptmc{YEAR}_tablas.pdf"
# The ministry's web server refuses clients that do not look like a browser.
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) SpainCIV-pipeline/0.1"}
TABLE = "Tabla 6.7"

# Row labels of the table → NUTS-2 code of the community (the world's state ids).
REGIONS = [
    ("andaluc", "ES61"), ("aragon", "ES24"), ("asturias", "ES12"), ("balears", "ES53"), ("canarias", "ES70"),
    ("cantabria", "ES13"), ("castilla-la mancha", "ES42"), ("castilla y leon", "ES41"), ("cataluna", "ES51"),
    ("valenciana", "ES52"), ("extremadura", "ES43"), ("galicia", "ES11"), ("madrid", "ES30"), ("murcia", "ES62"),
    ("navarra", "ES22"), ("pais vasco", "ES21"), ("rioja", "ES23"), ("ceuta y melilla", "ES6X"),
]
VALUE = re.compile(r"^(\d{1,3}(?:\.\d{3})*|\.\.?|-)$")


# ------------------------------------------------------------------ PDF text


def _unescape(s: bytes) -> str:
    out, i = bytearray(), 0
    while i < len(s):
        c = s[i]
        if c == 0x5C and i + 1 < len(s):  # backslash
            n = s[i + 1]
            if n in b"nrtbf":
                out += {110: b"\n", 114: b"\r", 116: b"\t", 98: b"\b", 102: b"\f"}[n]
                i += 2
            elif 0x30 <= n <= 0x37:  # octal code
                j, v = i + 1, 0
                while j < len(s) and j < i + 4 and 0x30 <= s[j] <= 0x37:
                    v = v * 8 + s[j] - 0x30
                    j += 1
                out.append(v & 255)
                i = j
            else:
                out.append(n)
                i += 2
        else:
            out.append(c)
            i += 1
    return out.decode("cp1252", errors="replace")


_NUM = rb"(-?[\d.]+)"
_TOKEN = re.compile(
    rb"\[((?:[^\]\\]|\\.)*)\]\s*TJ"
    rb"|\(((?:[^)\\]|\\.)*)\)\s*Tj"
    rb"|" + rb" ".join([_NUM] * 6) + rb" Tm"
    rb"|" + _NUM + rb" " + _NUM + rb" Td",
    re.S,
)
_STR = re.compile(rb"\(((?:[^)\\]|\\.)*)\)", re.S)


def _texts(d: bytes):
    """(x, y, text) of each string drawn by a page content stream."""
    x = y = 0.0
    for m in _TOKEN.finditer(d):
        if m.group(3) is not None:
            x, y = float(m.group(7)), float(m.group(8))
        elif m.group(9) is not None:
            x += float(m.group(9))
            y += float(m.group(10))
        elif m.group(1) is not None:
            yield x, y, "".join(_unescape(s) for s in _STR.findall(m.group(1)))
        elif m.group(2) is not None:
            yield x, y, _unescape(m.group(2))


def _pages(blob: bytes):
    """Decompressed content streams that draw text, in file order."""
    for body in re.findall(rb"\d+ 0 obj(.*?)endobj", blob, re.S):
        m = re.search(rb"stream\r?\n(.*?)\r?\nendstream", body, re.S)
        if not m:
            continue
        try:
            d = zlib.decompress(m.group(1)) if b"FlateDecode" in body[:400] else m.group(1)
        except zlib.error:
            continue
        if b"TJ" in d or b"Tj" in d:
            yield d


def _fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return " ".join("".join(c for c in s if not unicodedata.combining(c)).split())


def _rows(d: bytes) -> list[tuple[str, list[str]]]:
    """The page's lines, top to bottom: (label, value cells left to right)."""
    lines: dict[float, list] = {}
    for x, y, t in _texts(d):
        key = next((k for k in lines if abs(k - y) <= 2), y)
        lines.setdefault(key, []).append((x, t.strip()))
    out = []
    for y in sorted(lines, reverse=True):
        cells = sorted(c for c in lines[y] if c[1])
        label = " ".join(t for _, t in cells if not VALUE.match(t))
        out.append((_fold(label), [t for _, t in cells if VALUE.match(t)]))
    return out


def _region(label: str) -> str | None:
    label = label.replace("com. ", "comunidad ").replace("c. valenciana", "valenciana")
    return next((code for key, code in REGIONS if label.startswith(key) or key in label), None)


def _cell(t: str) -> float | None:
    if t == "..":
        return None
    if t in (".", "-"):
        return 0.0
    return float(t.replace(".", ""))


def parse(blob: bytes) -> dict:
    title = re.compile(re.escape(TABLE) + r"\s+Toneladas")
    pages = [d for d in _pages(blob) if any(title.match(t.strip()) for _, _, t in _texts(d))]
    if len(pages) != 2:
        raise ValueError(f"{TABLE}: expected 2 pages, found {len(pages)}")
    codes = [code for _, code in REGIONS]
    od: dict[str, list] = {c: [] for c in codes}
    origin_total, shipped_out, dest_total, received = {}, {}, [], []
    for half, d in enumerate(pages):
        for label, vals in _rows(d):
            code = _region(label)
            if code and vals:
                vals = [_cell(v) for v in vals]
                if half == 0:
                    od[code] += vals
                else:  # the second page ends with the row totals
                    od[code] += vals[:-2]
                    origin_total[code], shipped_out[code] = vals[-2], vals[-1]
            elif label.endswith("destino") and vals:
                dest_total += [_cell(v) for v in vals]
            elif label.endswith("otras cc.aa.") and vals:
                received += [_cell(v) for v in vals]
    bad = [c for c, v in od.items() if len(v) != len(codes)]
    if bad or len(dest_total) != len(codes) + 2 or len(received) != len(codes) + 1:
        raise ValueError(f"{TABLE}: unexpected layout (rows {bad}, totals {len(dest_total)}/{len(received)})")
    # Check the matrix against its printed totals (rows with suppressed cells can only be checked from below).
    for c in codes:
        row = od[c]
        if None not in row and abs(sum(row) - origin_total[c]) > len(codes):
            raise ValueError(f"{TABLE}: row {c} sums to {sum(row)}, printed {origin_total[c]}")
    return {
        "regions": codes,
        "od": {c: dict(zip(codes, od[c])) for c in codes},
        "origin_total": origin_total,
        "shipped_out": shipped_out,
        "dest_total": dict(zip(codes, dest_total[:len(codes)])),
        "received_in": dict(zip(codes, received[:len(codes)])),
        "national_total": dest_total[len(codes)],
    }


class Eptmc(Source):
    info = SourceInfo(
        id="eptmc",
        title="Mercancías por carretera entre comunidades (Ministerio de Transportes)",
        publisher="Ministerio de Transportes y Movilidad Sostenible",
        homepage="https://www.transportes.gob.es/informacion-para-el-ciudadano/informacion-estadistica/transporte/"
        "transporte-de-mercancias-por-carretera",
        license="Reutilización libre citando la fuente (Ley 37/2007)",
        description="Encuesta Permanente de Transporte de Mercancías por Carretera: miles de toneladas transportadas "
        "en el año por los camiones pesados españoles desde cada comunidad autónoma a cada otra (tabla 6.7 de los "
        "resultados anuales).",
        used_for=["Rutas comerciales", "Asesor de Comercio"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, headers=HEADERS)

    def process(self):
        data = parse((self.raw_dir / FILE).read_bytes())
        inter = sum(v or 0 for a, row in data["od"].items() for b, v in row.items() if a != b)
        print(f"    {TABLE} {YEAR}: {len(data['regions'])} communities, "
              f"{data['national_total'] / 1e3:.0f} Mt in all, {inter / 1e3:.0f} Mt between communities")
        return {
            "vintage": f"EPTMC {YEAR} (Ministerio de Transportes)",
            "_files": [FILE],
            "year": YEAR,
            "unit": "miles de toneladas",
            **data,
        }
