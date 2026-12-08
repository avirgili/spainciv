// Number formatting for the advisor kit, built on web/js/format.js.
// Formats follow lenses.json / counties.json: int | usd | pct (0..1 fraction) | float | minutes | years | km2 | text,
// plus a few of our own: money (compact $), signed (signed %), lq (×1.23), mw, count, ratio (×4.2).
import { compact, dec, dollars, int, money, pct, UNITS, withCurrency } from "../../../format.js";
import { fin } from "./util.js";

export { compact, dec, dollars, int, money, pct };
const NB = " ";

export const signedPct = (g, d = 1) => (fin(g) ? `${g >= 0 ? "+" : "−"}${dec(Math.abs(g * 100), d)}${NB}%` : "–");

// Counts to three significant figures (1,12 M vs 1,11 M rather than 1,1 M twice).
export function count3(n) {
  if (!fin(n)) return "–";
  const a = Math.abs(n);
  const sig = ([d, unit]) => dec(n / d, a / d >= 100 ? 0 : a / d >= 10 ? 1 : 2) + unit;
  if (a >= 1e12) return sig(UNITS[0]);
  if (a >= 1e9) return sig(UNITS[1]);
  if (a >= 1e6) return sig(UNITS[2]);
  if (a >= 1e4) return sig(UNITS[3]);
  return int(n);
}

export const mw = (v) => (fin(v) ? (Math.abs(v) >= 10000 ? `${dec(v / 1000, v >= 1e5 ? 0 : 1)} GW` : `${int(v)} MW`) : "–");

/** Full-ish text for a value in a given format (tables, tooltips). */
export function fmtValue(format, v, unit) {
  if (format === "text") return v == null || v === "" ? "–" : String(v);
  if (!fin(v)) return "–";
  switch (format) {
    case "int": case "count": return Math.abs(v) >= 1e6 ? count3(v) : int(v);
    case "usd": return Math.abs(v) >= 1e6 ? money(v) : dollars(v);
    case "money": return money(v);
    case "pct": return pct(v);
    case "signed": return signedPct(v);
    case "lq": return `×${dec(v, 2)}`;
    case "ratio": return `×${dec(v, 1)}`;
    case "minutes": return `${dec(v, 1)} min`;
    case "years": return `${dec(v, 1)} años`;
    case "km2": return `${int(v)} km²`;
    case "mw": return mw(v);
    case "float": return Math.abs(v) >= 100 ? int(v) : Math.abs(v) >= 10 ? dec(v, 1) : dec(v, 2);
    default:
      if (unit === "MW") return mw(v);
      return Math.abs(v) >= 1e4 ? count3(v) : Math.abs(v) >= 100 ? int(v) : dec(v, 2);
  }
}

/** Compact text for a table cell, so numbers fit narrow columns: 121 mil €, 9,4 M, +2,1 %, 12,3 %, 4210 km². */
export function fmtCell(format, v, unit) {
  if (format === "text") return v == null || v === "" ? "–" : String(v);
  if (!fin(v)) return "–";
  const a = Math.abs(v);
  switch (format) {
    case "int": case "count": return a >= 1e4 ? count3(v) : int(v);
    case "usd": return a >= 1e4 ? withCurrency(count3(v)) : dollars(v);
    case "money": return money(v);
    case "km2": return a >= 1e5 ? `${count3(v)} km²` : `${int(v)} km²`;
    case "float": return a >= 1e4 ? count3(v) : fmtValue(format, v, unit);
    default: return fmtValue(format, v, unit);
  }
}

// d decimals, trailing zeros dropped ("2", "2,5").
const short = (x, d) => String(+x.toFixed(d)).replace(".", ",");

/** Short text for axis ticks and chips. */
export function fmtShort(format, v) {
  if (!fin(v)) return "–";
  switch (format) {
    case "usd": case "money": return money(v);
    case "pct": return `${short(v * 100, Math.abs(v) < 0.1 && v !== 0 ? 1 : 0)}${NB}%`;
    case "signed": return `${v > 0 ? "+" : v < 0 ? "−" : ""}${short(Math.abs(v * 100), 1)}${NB}%`;
    case "lq": case "ratio": return `×${short(v, 1)}`;
    case "mw": return mw(v);
    case "minutes": case "years": return String(+v.toFixed(0));
    default: return Math.abs(v) >= 1000 ? compact(v) : String(+v.toPrecision(3)).replace(".", ",");
  }
}

/** Parse "1,5 M", "250 mil", "12 %", "80.000 €", "-3%" (or "1.5M", "250k") into a number in the field's units (pct → fraction). */
export function parseNum(text, format) {
  if (text == null) return null;
  let s = String(text).trim().toLowerCase().replace(/[$€\s ]/g, "").replace(/^−/, "-");
  if (!s) return null;
  let isPct = false;
  if (s.endsWith("%")) { isPct = true; s = s.slice(0, -1); }
  const m = /^(-?[\d.,]*\d)(k|mil|m|milm|mm|bill\.?|b|t)?$/.exec(s);
  if (!m) return null;
  let num = m[1];
  // Spanish: point between thousands, decimal comma. A lone point followed by 1-2 digits reads as a decimal point.
  if (num.includes(",")) num = num.replace(/\./g, "").replace(",", ".");
  else if (/^-?\d{1,3}(\.\d{3})+$/.test(num)) num = num.replace(/\./g, "");
  const mult = { k: 1e3, mil: 1e3, m: 1e6, milm: 1e9, mm: 1e9, b: 1e9, bill: 1e12, "bill.": 1e12, t: 1e12 }[m[2] || ""] || 1;
  let v = parseFloat(num) * mult;
  if (!Number.isFinite(v)) return null;
  if ((format === "pct" || format === "signed") && (isPct || Math.abs(v) > 1)) v /= 100;
  return v;
}
