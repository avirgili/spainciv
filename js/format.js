// Number formatting, Spanish style: decimal comma, a point between thousands (es-ES leaves four-digit numbers
// unsplit, as the RAE asks: 7127, 40.850), the euro after the amount ("40.850 €") and Spanish abbreviations
// (777 mil, 48,1 M, 296 mil M, 1,50 bill.). A no-break space keeps a number and its unit on one line.
const NB = " ";
const ES = new Intl.NumberFormat("es-ES", { maximumFractionDigits: 0 });

/** x with d decimals and a decimal comma ("10,2"). */
export const dec = (x, d = 1) => (x == null || Number.isNaN(x) ? "–" : x.toFixed(d).replace(".", ","));

// [size, suffix] from the largest; compact() and the advisors' count3() share them.
export const UNITS = [[1e12, `${NB}bill.`], [1e9, `${NB}mil${NB}M`], [1e6, `${NB}M`], [1e3, `${NB}mil`]];

export function compact(n) {
  if (n == null || Number.isNaN(n)) return "–";
  const a = Math.abs(n);
  if (a >= 1e12) return dec(n / 1e12, a >= 1e13 ? 1 : 2) + UNITS[0][1];
  if (a >= 1e9) return dec(n / 1e9, a >= 1e11 ? 0 : 1) + UNITS[1][1];
  if (a >= 1e6) return dec(n / 1e6, a >= 1e8 ? 0 : 1) + UNITS[2][1];
  if (a >= 1e3) return dec(n / 1e3, a >= 1e5 ? 0 : 1).replace(/,0$/, "") + UNITS[3][1];
  return String(Math.round(n));
}

// The money symbol: "$" for the US map; nation.json `currency` sets another ("€" for Spain) at startup.
export let CURRENCY = "$";
export function setCurrency(symbol) {
  if (symbol) CURRENCY = symbol;
}
/** An amount already formatted, with the currency symbol where it goes ("40.850 €", "$40,850"). */
export const withCurrency = (s) => (s === "–" ? s : CURRENCY === "$" ? CURRENCY + s : `${s}${NB}${CURRENCY}`);
export const int = (n) => (n == null || Number.isNaN(n) ? "–" : ES.format(Math.round(n)));
export const money = (n) => (n == null ? "–" : withCurrency(compact(n)));
export const dollars = (n) => (n == null ? "–" : withCurrency(int(n)));
export const pct = (x, d = 1) => (x == null ? "–" : `${dec(x * 100, d)}${NB}%`);

export function yieldValue(y, v) {
  return y.unit === "usd" ? money(v) : compact(v);
}

export function popShort(n) {
  if (n >= 1e7) return Math.round(n / 1e6) + UNITS[2][1];
  if (n >= 1e6) return dec(n / 1e6, 1) + UNITS[2][1];
  return Math.round(n / 1e3) + UNITS[3][1];
}

export const esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
