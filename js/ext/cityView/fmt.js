// Number formatting for the City View: format.js's compact helpers with a roll-over fix, so a value that rounds up
// to the next unit reads "1,0 M" rather than "1000 mil" (e.g. Westchester's 999,600 people). format.js is shared
// with the rest of the app; this wrapper keeps the same output for every other value.
import { compact as baseCompact, popShort as basePopShort, withCurrency, UNITS } from "../../format.js";

/** Rounds n up to the next unit when its compact form would print 1000 of the current one. */
function rollover(n, fmt) {
  if (n == null || Number.isNaN(n)) return fmt(n);
  const s = fmt(n);
  const i = UNITS.findIndex(([, u]) => new RegExp(`^-?1000(?:,0+)?${u}$`).test(s));
  if (i < 1) return s;
  return fmt(Math.sign(n) * UNITS[i - 1][0]);
}

export const compact = (n) => rollover(n, baseCompact);
export const money = (n) => (n == null ? "–" : withCurrency(compact(n)));
export const yieldValue = (y, v) => (y.unit === "usd" ? money(v) : compact(v));
export const popShort = (n) => rollover(n, basePopShort);
