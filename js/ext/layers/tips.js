// Hover tooltips for the map-art layers (HTML strings; every data value is escaped). Each says where the number comes
// from and the caveat that matters for it (FAF values are model estimates; bases have no published headcount; the
// trade arc is a drawing aid; curated landmarks are an editorial pick).
import { dec, esc, compact, int, pct, withCurrency } from "../../format.js";
import { FORT_KINDS, fortKind, WONDER_KINDS } from "../../render/art/sites.js";
import { MODE_STYLE } from "../../render/art/improvements.js";

const muted = (s) => `<span class="muted">${s}</span>`;
const num = (n, d = 1) => (n == null || !Number.isFinite(n) ? "–" : compact(n));
const sign = (x) => (x > 0 ? "+" : x < 0 ? "−" : "±");

function usd(n) {
  if (n == null || !Number.isFinite(n)) return "–";
  const a = Math.abs(n);
  if (a >= 1e12) return withCurrency(`${dec(n / 1e12, 2)} billones`);
  if (a >= 1e9) return withCurrency(`${dec(n / 1e9, a >= 1e10 ? 1 : 2)} mil millones`);
  if (a >= 1e6) return withCurrency(`${dec(n / 1e6, 1)} millones`);
  return withCurrency(int(n));
}

const HUB_NAME = { L: "Gran aeropuerto", M: "Aeropuerto mediano", S: "Aeropuerto pequeño", N: "Aeropuerto regional" };
const PORT_TYPE = { coastal: "Puerto", great_lakes: "Puerto de los Grandes Lagos", inland: "Puerto fluvial" };

export const tips = {
  port(p, m) {
    const yr = p.year ?? "";
    const lines = [
      `<b>${esc(p.name)}</b> ${muted(`${esc(PORT_TYPE[p.type] || "Puerto")}, ${esc(p.state || "")}`)}`,
      `#${esc(p.rank)} por toneladas · <b>${num(p.tons)}</b> t de mercancías (${esc(yr)})`,
    ];
    if (p.foreign != null || p.domestic != null) lines.push(`Exterior ${num(p.foreign)} · nacional ${num(p.domestic)}`);
    if (p.imports != null || p.exports != null) lines.push(`Entradas ${num(p.imports)} · salidas ${num(p.exports)}`);
    lines.push(muted("Eurostat: peso bruto de las mercancías cargadas y descargadas. Dibujado en la localidad del puerto."));
    return lines.join("<br>");
  },
  airport(a) {
    const lines = [`<b>${esc(a.id)} · ${esc(a.name)}</b> ${muted(esc([a.city, a.state].filter(Boolean).join(", ")))}`];
    lines.push(a.hub ? esc(HUB_NAME[a.hub] || a.hub) : "Aeropuerto de carga");
    if (a.enplanements != null) {
      let ch = "";
      if (a.enplanements_prev > 0) {
        const r = a.enplanements / a.enplanements_prev - 1;
        ch = ` (${sign(r)}${dec(Math.abs(r * 100), 1)} % sobre ${a.year - 1})`;
      }
      lines.push(`<b>${num(a.enplanements)}</b> pasajeros en ${esc(a.year)}${ch}`);
    }
    if (a.cargo_lbs != null) lines.push(`Carga aterrizada ${num(a.cargo_lbs)} lb`);
    lines.push(muted("Eurostat: pasajeros transportados, llegadas más salidas."));
    return lines.join("<br>");
  },
  fort(f, m) {
    const comp = m.data.military?.components?.find((c) => c.id === f.component);
    const name = comp?.name || FORT_KINDS[fortKind(f.component)]?.name || "Defensa";
    const tier = { major: "Instalación principal", base: "Base", site: "Emplazamiento" }[f.tier] || "";
    const lines = [
      `<b>${esc(f.name)}</b> ${muted(esc(f.state || ""))}`,
      `${esc(name)} · ${esc(tier)}`,
    ];
    if (f.joint) lines.push("Uso conjunto con Estados Unidos (Convenio de 1988)");
    if (f.parts?.length) lines.push(`Incluye ${f.parts.length === 1 ? esc(f.parts[0]) : `${f.parts.length} zonas con nombre propio`}`);
    if (f.area_km2 != null) lines.push(`Superficie: ${f.area_km2 >= 10 ? int(f.area_km2) : f.area_km2 < 0.05 ? "< 0,1" : dec(f.area_km2, 1)} km²`);
    lines.push(muted("OpenStreetMap. Su tamaño en el mapa sigue a su superficie: no se publican efectivos por base."));
    return lines.join("<br>");
  },
  range(r, m) {
    const comp = m.data.military?.components?.find((c) => c.id === r.component);
    return [
      `<b>${esc(r.name)}</b> ${muted(esc(r.state || ""))}`,
      `Campo de maniobras y tiro · ${esc(comp?.name || "")} · ${int(r.area_km2)} km²`,
      muted("Uno de los grandes campos de 40 km² o más (OpenStreetMap), marcado en los hexágonos que cubre."),
    ].join("<br>");
  },
  wonder(x, m) {
    const k = WONDER_KINDS[x.kind]?.name || "Maravilla";
    const rule = m.data.wonders?.rules?.find((r) => r.id === x.rule);
    const mt = x.metrics || {};
    const lines = [`<b>${esc(x.name)}</b> ${muted(esc([x.state].filter(Boolean).join("")))}`];
    if (x.rule === "national_park") {
      lines.push(`Parque Nacional · #${esc(x.rank)} por antigüedad`);
      if (mt.visits != null) lines.push(`<b>${num(mt.visits)}</b> visitantes (${esc(mt.year)})`);
      if (mt.area_km2 != null) lines.push(`${int(mt.area_km2)} km²${mt.founded ? ` · declarado en ${esc(mt.founded)}` : ""}`);
    } else if (x.rule === "world_heritage") {
      lines.push(`Patrimonio de la Humanidad${mt.inscribed ? ` desde ${esc(mt.inscribed)}` : ""} · #${esc(x.rank)} por antigüedad`);
    } else if (x.kind === "university") {
      lines.push(`${esc(k)} · #${esc(x.rank)} by research spending`);
      if (mt.rd_usd != null) lines.push(`R&amp;D ${usd(mt.rd_usd)} (FY${esc(mt.year)})${mt.federal_usd != null ? `, ${pct(mt.federal_usd / mt.rd_usd, 0)} federal` : ""}`);
      if (mt.enrollment != null) lines.push(`${int(mt.enrollment)} students (12-month headcount, ${esc(mt.enrollment_year)})`);
    } else if (x.curated) {
      lines.push(`${esc(k)} · hand-picked (curated, not ranked by data)`);
      if (mt.visits != null) lines.push(`${num(mt.visits)} recreation visits (${esc(mt.year)})`);
      if (mt.designated) lines.push(`National Historic Landmark since ${esc(mt.designated)}`);
    } else {
      lines.push(`${esc(k)} · #${esc(x.rank)} by visits${mt.unit_type ? ` among ${esc(mt.unit_type === "National Park" ? "National Parks" : "other park units")}` : ""}`);
      if (mt.visits != null) lines.push(`<b>${num(mt.visits)}</b> recreation visits (${esc(mt.year)})${mt.visits_of ? ` ${muted(`(${esc(mt.visits_of)})`)}` : ""}`);
      if (mt.area_km2 != null) lines.push(`${int(mt.area_km2)} km²`);
    }
    if (rule?.text) lines.push(muted(esc(rule.text)));
    return lines.join("<br>");
  },
  route(rt, m) {
    const r = rt.route;
    const t = m.data.trade || {};
    const a = rt.a?.short || rt.a?.name || r.a, b = rt.b?.short || rt.b?.name || r.b;
    const modes = Object.entries(r.modes || {}).filter(([, v]) => v >= 0.05).sort((p, q) => q[1] - p[1])
      .map(([k, v]) => `${esc(MODE_STYLE[k]?.label || k)} ${Math.round(v * 100)}%`).join(" · ");
    const com = t.commodities?.[r.top_commodity];
    const lines = [`<b>${esc(a)} ⇄ ${esc(b)}</b> ${muted(`ruta comercial n.º ${esc(r.rank)}`)}`];
    if (r.value_musd != null) {
      lines.push(`<b>${usd(r.value_musd * 1e6)}</b> en mercancías al año, ${num(r.tons_k * 1e3)} toneladas cortas (estimación FAF ${esc(t.year ?? "")})`);
    } else {
      lines.push(`<b>${num(r.tons_k * 1e3)} toneladas</b> al año por carretera (${esc(t.year ?? "")})`);
      if (r.tons_ab_k != null) lines.push(`${esc(a)} → ${esc(b)}: ${num(r.tons_ab_k * 1e3)} t · ${esc(b)} → ${esc(a)}: ${num(r.tons_ba_k * 1e3)} t`);
    }
    if (modes && Object.keys(r.modes || {}).length > 1) lines.push(modes);
    if (com) lines.push(`Mercancía principal: ${esc(com)}`);
    lines.push(muted(r.value_musd != null
      ? "Suma de los dos sentidos. Se dibuja como un arco entre las ciudades más pobladas de cada zona: FAF registra dónde empieza y acaba la mercancía, no su camino."
      : "Suma de los dos sentidos, en camiones pesados españoles. Se dibuja como un arco entre las ciudades más pobladas de cada comunidad: la encuesta registra dónde se carga y se descarga, no el camino."));
    return lines.join("<br>");
  },
};
