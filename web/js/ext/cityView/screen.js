// The city screen: a docked dashboard (a bottom sheet on phones) with the header (and its city-type badge),
// Citizens (figure rows from citizens.json), Districts (districts.json + military.json), Economy, Workforce,
// Resources and Compare. Plain HTML strings + inline SVG charts; render(el, model, handlers) fills `el`. The
// citizens and districts files load on demand (h.loadData) and fill their sections when they arrive.
import { dec, dollars, esc, int, pct, withCurrency } from "../../format.js";
import { compact, money, popShort, yieldValue } from "./fmt.js";
import { icon, glyph } from "../../ui/icon.js";
import { css } from "../../color.js";
import { isCapital } from "../../world.js";
import { sparkline, meter, bar } from "./charts.js";
import { popSeries, rankCount, resourceValue, LAND } from "./model.js";
import { citizensHtml, mountCitizens } from "./citizens.js";
import { badgeHtml, cityDistricts, districtsHtml } from "./districts.js";
import { cityPicker } from "../../ui/cityPicker.js";

const TABS = [
  ["citizens", "Ciudadanos", "pop"],
  ["districts", "Distritos", "l-developed"],
  ["economy", "Economía", "y-gold"],
  ["workforce", "Empleo", "y-production"],
  ["resources", "Recursos", "resources"],
  ["compare", "Comparar", "layers"],
];

const signed = (g, d = 1) => (g == null ? "–" : `${g >= 0 ? "+" : "−"}${dec(Math.abs(g * 100), d)} %`);
const rankCache = new WeakMap();
function countOf(cities, key) {
  let m = rankCache.get(cities);
  if (!m) rankCache.set(cities, (m = new Map()));
  if (!m.has(key)) m.set(key, rankCount(cities, key));
  return m.get(key);
}

function rankBadge(rank, of, label, tip) {
  if (rank == null) return "";
  const tier = rank <= 10 ? "gold" : rank <= 50 ? "silver" : "bronze";
  return `<div class="cv-rank ${tier}" title="${esc(tip || `${label}: #${rank} de ${of} ciudades (1 = el más alto)`)}">
    <span class="cv-medal">#${rank}</span><span class="cv-rank-l">${esc(label)}</span></div>`;
}

function lqBadge(lq) {
  if (lq == null) return "";
  const tip = `Cociente de localización: esta proporción es ${dec(lq, 2)}× la de España`;
  const cls = lq >= 1.25 ? "hi" : lq <= 0.75 ? "lo" : "mid";
  return `<span class="cv-lq ${cls}" title="${esc(tip)}">×${dec(lq, 1)}</span>`;
}

function medallion(id, fallback, bg, size = 18) {
  return `<span class="cv-med" style="--bg:${esc(bg)}">${icon(id, fallback, { size })}</span>`;
}

// --- header --------------------------------------------------------------------------------------------------------
function header(m) {
  const c = m.city, n = m.nation.nation;
  const cities = m.cityList;
  const col = css(m.stateRGB);
  const chips = m.states.map((s) => (s.index >= 0
    ? `<button class="chip" data-state="${s.index}" title="Open ${esc(s.name)}">${esc(s.abbr)}</button>`
    : `<span class="chip">${esc(s.abbr)}</span>`)).join("");
  const g = Number.isFinite(c.growth) ? c.growth : null;
  const yrs = Array.isArray(c.growth_years) ? c.growth_years : null;
  const growth = g == null ? "" : `<span class="cv-growth ${g >= 0 ? "good" : "bad"}" title="Cambio de población ${yrs ? `${yrs[0]}–${yrs[1]}` : ""} (padrón, INE). España: ${signed(n.growth)}">${g >= 0 ? "▲" : "▼"} ${dec(Math.abs(g * 100), 1)} %${yrs ? ` <small>desde ${yrs[0]}</small>` : ""}</span>`;
  const perCap = c.gdp != null && c.population ? c.gdp / c.population : null;
  const r = c.ranks || {};
  const N = (k) => countOf(cities, k);
  return `
  <div class="sheet-grip cv-grip" aria-hidden="true"></div>
  <header class="cv-head" style="--sc:${col}">
    <div class="cv-ribbon" aria-hidden="true"></div>
    <button class="icon-btn cv-close" data-close aria-label="Cerrar la ficha de ciudad (Esc)" title="Volver al mapa (Esc)">${icon("close", "✕", { size: 13 })}</button>
    <div class="cv-kind">Ficha de ciudad · ${c.metro === false ? "Capital de provincia" : "Municipio"}</div>
    <div class="cv-title">
      <div class="cv-crest" aria-hidden="true"><span>${esc(popShort(c.population))}</span></div>
      <div class="cv-tt">
        <h2 class="cv-name" tabindex="-1">${isCapital(c) ? `<span class="cv-cap" title="Capital del país">★</span> ` : ""}${esc(c.name)}</h2>
        <div class="cv-full">${esc(c.full || "")}</div>
        <div class="cv-typeslot" data-ctype></div>
        ${chips ? `<div class="chips">${chips}</div>` : ""}
      </div>
    </div>
    <div class="cv-headline">
      <div class="cv-big"><span class="lbl">${icon("pop", "👥", { size: 13 })} Población</span><b>${int(c.population)}</b>${growth}</div>
      <div class="cv-big"><span class="lbl">${icon("y-gold", "💰", { size: 13 })} PIB${c.gdp_year ? ` ${c.gdp_year}` : ""}</span><b>${money(c.gdp)}</b>${
        perCap != null ? `<span class="cv-sub">${money(perCap)} por persona</span>` : ""}</div>
    </div>
    <div class="cv-ranks" aria-label="Puesto entre ${cities.length} ciudades">
      ${rankBadge(r.population, N("population"), "Población")}
      ${rankBadge(r.gdp, N("gdp"), "PIB")}
      ${rankBadge(r.gdp_per_capita, N("gdp_per_capita"), "PIB / persona")}
      ${rankBadge(r.growth, N("growth"), "Crecimiento", r.growth != null ? `Crecimiento: #${r.growth} de ${N("growth")} (1 = el que más crece)` : "")}
    </div>
  </header>
  <nav class="cv-tabs" aria-label="Secciones de la ficha">
    ${TABS.map(([id, label, ic]) => `<button type="button" data-tab="${id}">${icon(ic, "•", { size: 14 })}<span>${label}</span></button>`).join("")}
  </nav>`;
}

// --- citizens ------------------------------------------------------------------------------------------------------
function citizens(m) {
  const c = m.city, n = m.nation.nation;
  const series = popSeries(c);
  const ch = series.length >= 2 ? series.at(-1).value / series[0].value - 1 : null;
  // sub: the small line beside the value; by default the U.S. value, left out when there is none.
  const row = (ic, fb, label, v, us, fmt, better, max, sub = us != null ? `España ${fmt(us)}` : "", tick = us) => `
    <div class="cv-stat">
      <div class="cv-stat-top"><span class="sl">${icon(ic, fb, { size: 14 })}${esc(label)}</span>
        <span class="sv"><b>${v == null ? "–" : fmt(v)}</b>${sub ? `<small>${sub}</small>` : ""}</span></div>
      ${meter(v, tick, max ?? Math.max(v || 0, us || 0) * 1.35, better)}
    </div>`;
  // Employed residents: no U.S. figure to set beside a count, so the share of residents (and the U.S. share).
  const empShare = c.employed != null && c.population > 0 ? c.employed / c.population : null;
  const usEmpShare = n.employed != null && n.population > 0 ? n.employed / n.population : null;
  const empSub = empShare == null ? ""
    : `${pct(empShare)} de los habitantes${usEmpShare != null ? ` · España ${pct(usEmpShare)}` : ""}`;
  const multi = m.tiles.length > 1;
  const tilesNote = multi
    ? `En el mapa, cada hexágono de la ciudad muestra <b>≈ habitantes</b> (densidad de la provincia × superficie del hexágono, una estimación) y su
       <b>uso del suelo principal</b> (parte del suelo del hexágono)${m.residentsSum > 0
        ? `. Entre los ${m.tiles.length} hexágonos suman unas ${compact(m.residentsSum)} personas según esa estimación` : ""}.`
    : `Esta ciudad cabe en un hexágono del mapa (unos ${compact(m.hexArea)} km²).`;
  return `
  <section class="cv-sec" id="cv-citizens" data-sec="citizens" aria-labelledby="cv-h-citizens">
    <h3 id="cv-h-citizens">${icon("pop", "👥", { size: 15 })}Ciudadanos</h3>
    <div class="cv-citizens" data-citizens>${citizensHtml(m, undefined)}</div>
    <h4 class="cv-h4">Población</h4>
    <div class="cv-card">
      <div class="cv-card-h"><span>Población ${series.length ? `${series[0].year}–${series.at(-1).year}` : ""}</span>${
        ch != null ? `<span class="${ch >= 0 ? "good" : "bad"}">${signed(ch)}</span>` : ""}</div>
      ${sparkline(series, { fmt: (v) => popShort(v), title: `Población de ${c.name} por año` })}
      <p class="cv-note">Población a 1 de enero (padrón municipal: cifras oficiales del INE).</p>
    </div>
    <div class="cv-stats">
      ${row("pop", "👥", "Ocupados", c.employed, null, int, null, c.population, empSub, usEmpShare != null ? usEmpShare * c.population : null)}
      ${row("unemployment", "😐", "Paro", c.unemployment, n.unemployment, (x) => pct(x), "low")}
      ${row("l-income", "💵", "Renta media por hogar", c.median_income, n.median_income, dollars, "high")}
      ${row("l-homeownership", "🔑", "Alquiler mediano / mes", c.median_rent, n.median_rent, dollars, null)}
      ${row("l-home", "🏠", "Valor de la vivienda (90 m², provincia)", c.home_value, n.home_value, dollars, null)}
      ${row(null, "⚖️", "Esfuerzo del alquiler (alquiler ÷ renta)", c.rent_burden, n.rent_burden, (x) => pct(x), "low")}
    </div>
    <div class="cv-legend-tiles">${tileLegend(m)}<p>${tilesNote}</p></div>
    <h4 class="cv-h4">Provincia <span class="muted">(${(c.counties || []).length})</span></h4>
    <div class="cv-counties" data-counties><p class="muted cv-note">Cargando provincias…</p></div>
  </section>`;
}

function tileLegend(m) {
  const counts = new Map();
  for (const t of m.tiles) if (t.land) counts.set(t.land.key, (counts.get(t.land.key) || 0) + 1);
  return `<div class="cv-tl">${LAND.filter((g) => counts.has(g.key)).map((g) =>
    `<span class="cv-tl-i"><i style="background:${esc(m.landColor(g.key))}"></i>${esc(g.label)} <small>${counts.get(g.key)}</small></span>`).join("")}</div>`;
}

export function countiesTable(m, data) {
  const c = m.city;
  if (!data || !Array.isArray(data.rows)) return `<p class="muted cv-note">Tabla de provincias no disponible.</p>`;
  const col = Object.fromEntries(data.columns.map((k, j) => [k, j]));
  const want = new Set(c.counties || []);
  const rows = data.rows.filter((r) => want.has(r[col.geoid])).sort((a, b) => (b[col.population] || 0) - (a[col.population] || 0));
  if (!rows.length) return `<p class="muted cv-note">No county rows for this metro.</p>`;
  const maxPop = rows[0][col.population] || 1;
  const show = rows.slice(0, 8);
  const vint = data.vintage ? ` (${esc(data.vintage)})` : "";
  return `<div class="cv-ctable" role="table" aria-label="Territorios">
    <div class="cv-cr cv-cr-h" role="row"><span role="columnheader">Territorio</span><span role="columnheader">Habitantes</span><span role="columnheader">/km²</span><span role="columnheader">Renta</span></div>
    ${show.map((r) => `<div class="cv-cr" role="row">
      <span role="cell" class="cv-cn">${esc(r[col.name])} <small>${esc(r[col.state])}</small>${bar(r[col.population] / maxPop, "var(--sc, #c9a45c)")}</span>
      <span role="cell">${compact(r[col.population])}</span><span role="cell">${r[col.density] != null ? int(r[col.density]) : "–"}</span>
      <span role="cell">${money(r[col.income])}</span></div>`).join("")}
    ${rows.length > show.length ? `<p class="muted cv-note">y ${rows.length - show.length} más.</p>` : ""}
    <p class="cv-note">Estimaciones por territorio${vint}.</p>
  </div>`;
}

// --- districts -----------------------------------------------------------------------------------------------------
function districts(m) {
  return `
  <section class="cv-sec" id="cv-districts" data-sec="districts" aria-labelledby="cv-h-districts">
    <h3 id="cv-h-districts">${icon("l-developed", "🏙", { size: 15 })}Distritos</h3>
    <div data-districts>${districtsHtml(m, undefined, null)}</div>
  </section>`;
}

// --- economy -------------------------------------------------------------------------------------------------------
function economy(m) {
  const c = m.city, nat = m.nation, n = nat.nation;
  const r = c.ranks || {};
  const cities = m.cityList;
  const perCap = c.gdp != null && c.population ? c.gdp / c.population : null;
  const usPerCap = n.gdp && n.population ? n.gdp / n.population : null;
  const yields = nat.yields.map((y) => {
    const v = c.yields?.[y.key];
    const rk = r[y.key];
    return `<div class="cv-yield" style="--yc:${esc(y.color)}" title="${esc(y.label)}: ${esc(y.description || "")}">
      <div class="ico">${glyph(y, 20)}</div><div class="val">${yieldValue(y, v)}</div>
      <div class="lbl">${esc(y.key === "gold" ? "PIB" : y.label)}</div>
      ${rk != null ? `<div class="rk">#${rk} <small>de ${countOf(cities, y.key)}</small></div>` : ""}</div>`;
  }).join("");
  const gi = m.gdpInds;
  const maxShare = gi.length ? Math.max(...gi.map((d) => Math.max(d.share, d.natShare))) : 1;
  const gdpRow = (d) => d.undisclosed
    ? `<div class="cv-ind und" title="Parte del dato no se publica: ${esc(d.missing.map((k) => nat.industries?.[k] || k).join(", ") || "varios sectores")}. Es el PIB de la ciudad menos el de los sectores publicados.">
      <span class="cv-ind-ic" style="--bg:${esc(d.color)}">${icon(d.icon, "?", { size: 13 })}</span>
      <span class="cv-ind-n">${esc(d.short)}</span>
      <span class="cv-ind-v">${money(d.value)} <small>${pct(d.share, 0)}</small></span>
      ${bar(d.share / maxShare, "#7c8494", 0)}
    </div>`
    : `<div class="cv-ind" title="${esc(d.label)}: ${money(d.value)} (${pct(d.share)} del PIB de la ciudad; España ${pct(d.natShare)})${d.estimated ? ". Incluye una estimación para la parte no publicada." : ""}">
      <span class="cv-ind-ic" style="--bg:${esc(d.color)}">${icon(d.icon, "•", { size: 13 })}</span>
      <span class="cv-ind-n">${esc(d.short)}${lqBadge(d.lq)}</span>
      <span class="cv-ind-v">${d.estimated ? "≈" : ""}${money(d.value)} <small>${pct(d.share, 0)}</small></span>
      ${bar(d.share / maxShare, d.lq != null && d.lq >= 1.25 ? "#9fd76a" : "#c9a45c", d.natShare / maxShare)}
    </div>`;
  return `
  <section class="cv-sec" id="cv-economy" data-sec="economy" aria-labelledby="cv-h-economy">
    <h3 id="cv-h-economy">${icon("y-gold", "💰", { size: 15 })}Economía</h3>
    <div class="cv-gdp">
      <div><span class="lbl">PIB${c.gdp_year ? ` (${c.gdp_year})` : ""}</span><b>${money(c.gdp)}</b>${r.gdp != null ? `<small>#${r.gdp} de ${countOf(cities, "gdp")}</small>` : ""}</div>
      <div><span class="lbl">PIB por persona</span><b>${money(perCap)}</b>${
        usPerCap ? `<small class="${perCap >= usPerCap ? "good" : "bad"}">España ${money(usPerCap)}</small>` : ""}</div>
      <div><span class="lbl">Parte del PIB de España</span><b>${c.gdp != null && n.gdp ? pct(c.gdp / n.gdp, 2) : "–"}</b><small>${pct(c.population / n.population, 2)} de la población</small></div>
    </div>
    <h4 class="cv-h4">Rendimientos <span class="muted">puesto entre ciudades</span></h4>
    <div class="cv-yields">${yields}</div>
    <h4 class="cv-h4">PIB por sector <span class="muted">marca = proporción de España</span></h4>
    ${gi.length ? `<div class="cv-inds">${gi.slice(0, 8).map(gdpRow).join("")}</div>
      ${gi.length > 8 ? `<details class="cv-more"><summary>Los ${gi.length} sectores</summary><div class="cv-inds">${gi.slice(8).map(gdpRow).join("")}</div></details>` : ""}`
      : `<p class="muted cv-note">Sin desglose por sectores para esta ciudad.</p>`}
    <p class="cv-note">${esc(nat.gdp_vintage || "")}, euros corrientes, contado donde se produce; las proporciones son del PIB total de la ciudad. ×N = la parte del PIB de ese sector comparada con su parte en España.${
      gi.some((d) => d.estimated) ? " ≈ incluye una estimación donde el dato no se publica." : ""}${
      gi.some((d) => d.undisclosed) ? " «No publicado» = PIB que no se publica por confidencialidad." : ""}</p>
  </section>`;
}

// --- workforce -----------------------------------------------------------------------------------------------------
function workforce(m) {
  const cards = m.inds.map((d) => {
    const spec = d.lq != null && d.lq >= 1.25;
    return `<div class="cv-bld${spec ? " spec" : ""}" title="${esc(d.label)}: ${int(d.jobs)} ocupados (${pct(d.share)}; España ${pct(d.natShare)})">
      ${medallion(d.icon, "•", d.color, 17)}
      <div class="cv-bld-t"><span class="cv-bld-n">${esc(d.short)}</span>
        <span class="cv-bld-v">${compact(d.jobs)} <small>${pct(d.share, 1)}</small></span></div>
      ${lqBadge(d.lq)}
    </div>`;
  }).join("");
  return `
  <section class="cv-sec" id="cv-workforce" data-sec="workforce" aria-labelledby="cv-h-workforce">
    <h3 id="cv-h-workforce">${icon("y-production", "⚙️", { size: 15 })}Empleo</h3>
    <p class="cv-lead">Dónde trabajan los ${int(m.city.employed)} ocupados estimados de la ciudad, por sector. <span class="cv-lq hi">×N</span> compara la proporción de empleo de cada sector con la de España.</p>
    <div class="cv-blds">${cards || `<p class="muted cv-note">Sin datos de sectores.</p>`}</div>
    <p class="cv-note">${esc(m.nation.vintage)}. Los distritos del mapa salen de otra fuente, el censo del INE (ocupados por rama de actividad): consulta Distritos.</p>
  </section>`;
}

// --- resources -----------------------------------------------------------------------------------------------------
function resources(m) {
  const list = m.sites.map((s, k) => {
    const t = s.type;
    const val = resourceValue(s.item, t, compact);
    return `<button type="button" class="cv-site" data-site="${k}" title="Ir a ${esc(s.item.name)}">
      <span class="cv-med" style="--bg:${esc(t?.color || "#3a4a5e")}">${glyph(t, 16)}</span>
      <span class="cv-site-t"><b>${esc(s.item.name)}</b><small>${esc(t?.name || s.item.type)}${s.item.state ? ` · ${esc(s.item.state)}` : ""}</small>
        ${s.item.detail ? `<small class="cv-site-d">${esc(s.item.detail)}</small>` : ""}</span>
      <span class="cv-site-v">${esc(val)}<i aria-hidden="true">›</i></span>
    </button>`;
  }).join("");
  const cats = {};
  for (const s of m.sites) cats[s.type?.category || "other"] = (cats[s.type?.category || "other"] || 0) + 1;
  const mw = m.sites.filter((s) => s.type?.unit === "MW").reduce((a, s) => a + (s.item.value || 0), 0);
  const summary = m.sites.length
    ? `<p class="cv-lead">${m.sites.length} recurso${m.sites.length === 1 ? "" : "s"} en el mapa${
      mw ? ` · ${mw >= 1000 ? `${dec(mw / 1000, 1)} GW` : `${int(mw)} MW`} de potencia cartografiada` : ""}. Pulsa uno para ir hasta él.</p>`
    : `<p class="muted cv-note">No hay recursos cartografiados en esta ciudad.</p>`;
  return `
  <section class="cv-sec" id="cv-resources" data-sec="resources" aria-labelledby="cv-h-resources">
    <h3 id="cv-h-resources">${icon("resources", "⛏️", { size: 15 })}Recursos</h3>
    ${summary}
    <div class="cv-sites">${list}</div>
    ${m.sites.length ? `<p class="cv-note">Recursos cuyo hexágono cae dentro de la ciudad. Solo los que están en el mapa, no toda su capacidad.</p>` : ""}
  </section>`;
}

// --- compare -------------------------------------------------------------------------------------------------------
// Each column: [label, value(city), format, scope]. scope: "prov" = the province's figure (every city of a province
// shares it), "est" = an estimate from the province's figure; none = the municipality's own figure.
const SCOPE = {
  prov: { tag: "prov.", tip: "Dato de la provincia: todas las ciudades de una provincia comparten este valor." },
  est: { tag: "≈ prov.", tip: "Estimación: el PIB de la provincia repartido según la población, así que equivale al PIB por persona de la provincia." },
};
const COMPARE = {
  size: [
    ["Población", (c) => c.population, (v) => popShort(v)],
    ["PIB / persona", (c) => (c.gdp != null && c.population ? c.gdp / c.population : null), money, "est"],
    ["Renta", (c) => c.median_income, money],
    ["Crecimiento", (c) => (Number.isFinite(c.growth) ? c.growth : null), (v) => signed(v)],
  ],
  housing: [
    ["Valor vivienda", (c) => c.home_value, money, "prov"],
    ["Alquiler / mes", (c) => c.median_rent, (v) => withCurrency(int(v))],
    ["Esfuerzo alquiler", (c) => c.rent_burden, (v) => pct(v, 0)],
    ["Paro", (c) => c.unemployment, (v) => pct(v), "prov"],
  ],
};
const COMPARE_NOTE = {
  size: "Población y crecimiento: padrón municipal. Renta: renta media por hogar del municipio (INE). PIB / persona ≈ prov.: estimación a partir del PIB de la provincia.",
  housing: "Alquiler y esfuerzo: los del municipio (Ministerio de Vivienda e INE). Valor de la vivienda (90 m²) y paro, marcados «prov.»: los de su provincia.",
};
export const MAX_COMPARE = 2;

/**
 * The Compare table. others: the cities beside the open one; chosen: true if the user picked them (rows get
 * Cambiar / Quitar), false for the population suggestions (rows get Añadir). A missing value shows "–", never 0.
 */
export function compareTable(m, set = "size", others = m.peers, chosen = false) {
  const rows = [m.city, ...others];
  const cols = COMPARE[set] || COMPARE.size;
  const max = cols.map(([, f]) => Math.max(...rows.map((c) => Math.abs(f(c) ?? 0))) || 1);
  const head = ([l, , , sc]) => `<span role="columnheader"${sc ? ` title="${esc(SCOPE[sc].tip)}"` : ""}>${esc(l)}${sc ? ` <i class="cv-scope">${esc(SCOPE[sc].tag)}</i>` : ""}</span>`;
  const actions = (c) => (chosen
    ? `<span class="cv-cmp-act"><button type="button" data-swap="${esc(c.id)}" aria-label="Cambiar ${esc(c.name)} por otra ciudad">Cambiar</button><button type="button" data-remove="${esc(c.id)}" aria-label="Quitar ${esc(c.name)} de la comparación">Quitar</button></span>`
    : `<span class="cv-cmp-act"><button type="button" data-add="${esc(c.id)}" aria-label="Fijar ${esc(c.name)} en la comparación">Fijar</button></span>`);
  return `<div class="cv-cmp" role="table" aria-label="${esc(m.city.name)} comparada con ${others.length} ciudades">
    <div class="cv-cmp-r cv-cmp-h" role="row"><span role="columnheader">Ciudad</span>${cols.map(head).join("")}</div>
    ${rows.map((c, k) => `<div class="cv-cmp-r${k === 0 ? " me" : ""}" role="row">
      <span role="cell">${k === 0 ? `<b class="cv-cmp-n">${esc(c.name)}</b>` : `<button type="button" class="cv-cmp-n" data-peer="${esc(c.id)}" title="Abrir la ficha de ${esc(c.full || c.name)}">${esc(c.name)}</button>`}<small>${esc((c.states || []).join("–"))}</small>${k ? actions(c) : ""}</span>
      ${cols.map(([l, f, fmt], j) => {
        const v = f(c);
        const col = v != null && v < 0 ? "#f08a6a" : k === 0 ? "#ecd08e" : "#8fa6bd";
        return `<span role="cell"${v == null ? ` title="${esc(l)}: sin dato"` : ""}><em>${v == null ? "–" : esc(fmt(v))}</em>${bar(v == null ? 0 : Math.abs(v) / max[j], col)}</span>`;
      }).join("")}
    </div>`).join("")}
  </div>
  <p class="cv-note">${esc(COMPARE_NOTE[set] || "")} «–» = sin dato.</p>`;
}

function compare() {
  return `
  <section class="cv-sec" id="cv-compare" data-sec="compare" aria-labelledby="cv-h-compare">
    <h3 id="cv-h-compare">${icon("layers", "⚖️", { size: 15 })}Comparar</h3>
    <p class="cv-lead" data-cmp-lead></p>
    <div class="cv-cmp-pick" data-cmp-pick></div>
    <p class="cv-note cv-cmp-hint" data-cmp-hint aria-live="polite"></p>
    <div class="cv-seg" role="group" aria-label="Indicadores">
      <button type="button" data-set="size" aria-pressed="true">Tamaño y riqueza</button>
      <button type="button" data-set="housing" aria-pressed="false">Vivienda y empleo</button>
    </div>
    <div data-compare></div>
    <div class="cv-cmp-sugg" data-cmp-sugg></div>
  </section>`;
}

function footer(m) {
  const nat = m.nation;
  return `<div class="cv-foot">Fuentes: ${esc(nat.vintage)}${nat.gdp_vintage ? `; PIB: ${esc(nat.gdp_vintage)}` : ""}. Los puestos son entre las ${m.cityList.length} ciudades del mapa.
    <a href="#" data-pedia>Almanaque ›</a></div>`;
}

/**
 * Fill the dock. handlers: {onClose, onState(idx), onPeer(id), onSite(site), onSiteHover(site|null), onPedia,
 * loadCounties() → Promise<counties.json|null>, loadData(name) → Promise<data|null>, onDistricts(list)} (the
 * metro's districts once districts.json is in, for the map plaques).
 */
/**
 * Scrolls the dock to a section (its tab id, e.g. "districts"). Citizens and districts arrive later and change the
 * heights above, so the section is re-aligned as they do, for up to 4 s or until the user scrolls themselves.
 */
export function goToSection(el, id) {
  const sec = el?.querySelector(`[data-sec="${id}"]`);
  if (!sec) return false;
  const align = () => {
    const nav = el.querySelector(".cv-tabs");
    el.scrollTop = Math.max(0, sec.offsetTop - (nav?.offsetHeight || 0) - 4);
    el.onscroll?.(); // the tab spy (a scroll event is not always sent for a programmatic jump)
  };
  align();
  let ro = null;
  const stop = () => {
    ro?.disconnect();
    ro = null;
    for (const t of ["wheel", "touchstart", "keydown", "pointerdown"]) el.removeEventListener(t, stop);
  };
  for (const t of ["wheel", "touchstart", "keydown", "pointerdown"]) el.addEventListener(t, stop, { passive: true });
  if (typeof ResizeObserver === "function") {
    ro = new ResizeObserver(() => { if (sec.isConnected) align(); else stop(); });
    for (const c of el.children) ro.observe(c);
  }
  setTimeout(stop, 4000);
  return true;
}

// The cities the user chose to compare (ids, up to MAX_COMPARE). Kept while other city screens open, so a choice
// survives a jump to one of the compared cities; the open city itself is never listed beside itself.
let chosenIds = [];

function mountCompare(el, m, h) {
  const byId = new Map(m.cityList.map((c) => [c.id, c]));
  const cmp = el.querySelector("[data-compare]");
  const lead = el.querySelector("[data-cmp-lead]");
  const hint = el.querySelector("[data-cmp-hint]");
  const sugg = el.querySelector("[data-cmp-sugg]");
  let set = "size";
  let swapping = null; // id of the chosen city being replaced
  const chosen = () => chosenIds.filter((id) => id !== m.city.id && byId.has(id)).map((id) => byId.get(id));
  const picker = cityPicker(el.querySelector("[data-cmp-pick]"), {
    cities: m.cityList,
    label: "Añadir una ciudad a la comparación",
    placeholder: "Añadir una ciudad para comparar…",
    exclude: () => new Set([m.city.id, ...chosen().map((c) => c.id)]),
    onPick(c) {
      const ids = chosen().map((x) => x.id);
      if (swapping && ids.includes(swapping)) ids[ids.indexOf(swapping)] = c.id;
      else if (ids.length < MAX_COMPARE) ids.push(c.id);
      chosenIds = ids;
      swapping = null;
      refresh();
    },
  });
  function refresh() {
    const list = chosen();
    const mine = list.length > 0;
    lead.textContent = mine
      ? `${m.city.name} frente a las ciudades que has elegido (hasta ${MAX_COMPARE}). Haz clic en un nombre para abrir su ficha.`
      : `Las ${m.peers.length} ciudades más parecidas en población, como punto de partida. Busca otra ciudad o fija una sugerencia para compararla.`;
    cmp.innerHTML = compareTable(m, set, mine ? list : m.peers, mine);
    const swapCity = swapping && byId.get(swapping);
    if (swapCity) {
      picker.setDisabled(false);
      picker.input.placeholder = `Cambiar ${swapCity.name} por…`;
      hint.innerHTML = `Elige la ciudad que sustituirá a <b>${esc(swapCity.name)}</b>. <button type="button" class="cv-linkbtn" data-cancel>Cancelar</button>`;
    } else if (list.length >= MAX_COMPARE) {
      picker.setDisabled(true, `Ya comparas ${MAX_COMPARE} ciudades: quita o cambia una`);
      hint.textContent = "";
    } else {
      picker.setDisabled(false);
      hint.textContent = mine ? `Puedes añadir ${MAX_COMPARE - list.length === 1 ? "una ciudad más" : `${MAX_COMPARE - list.length} ciudades más`}.` : "";
    }
    // With a choice made, the population suggestions stay one click away.
    const rest = mine ? m.peers.filter((p) => !list.some((c) => c.id === p.id)) : [];
    sugg.innerHTML = rest.length && list.length < MAX_COMPARE
      ? `<span class="muted">Sugerencias:</span> ${rest.map((p) => `<button type="button" class="cv-chip-add" data-add="${esc(p.id)}" aria-label="Añadir ${esc(p.name)} a la comparación">+ ${esc(p.name)}</button>`).join("")}
         <button type="button" class="cv-linkbtn" data-reset>Volver a las sugerencias</button>`
      : mine ? `<button type="button" class="cv-linkbtn" data-reset>Volver a las sugerencias</button>` : "";
  }
  el.querySelectorAll("[data-set]").forEach((b) => (b.onclick = () => {
    el.querySelectorAll("[data-set]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    set = b.dataset.set;
    refresh();
  }));
  el.querySelector("#cv-compare").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.peer) return h.onPeer(b.dataset.peer);
    if (b.dataset.add) {
      const ids = chosen().map((c) => c.id);
      if (ids.length < MAX_COMPARE && !ids.includes(b.dataset.add)) chosenIds = [...ids, b.dataset.add];
      swapping = null;
    } else if (b.dataset.remove) {
      chosenIds = chosen().map((c) => c.id).filter((id) => id !== b.dataset.remove);
      if (swapping === b.dataset.remove) swapping = null;
    } else if (b.dataset.swap) {
      swapping = b.dataset.swap;
      refresh();
      picker.focus();
      return;
    } else if (b.hasAttribute("data-cancel")) {
      swapping = null;
    } else if (b.hasAttribute("data-reset")) {
      chosenIds = [];
      swapping = null;
    } else return;
    refresh();
  });
  refresh();
}

export function render(el, m, h) {
  el.classList.add("cv-dock");
  el.style.setProperty("--sc", css(m.stateRGB));
  el.innerHTML = header(m) + citizens(m) + districts(m) + economy(m) + workforce(m) + resources(m) + compare() + footer(m);
  el.scrollTop = 0;

  el.querySelector("[data-close]").onclick = () => h.onClose();
  el.querySelectorAll("[data-state]").forEach((b) => (b.onclick = () => h.onState(+b.dataset.state)));
  el.querySelector("[data-pedia]").onclick = (e) => { e.preventDefault(); h.onPedia(); };

  // Sites: hover lights the hex on the map, click flies there.
  el.querySelectorAll("[data-site]").forEach((b) => {
    const s = m.sites[+b.dataset.site];
    b.onclick = () => h.onSite(s);
    b.onmouseenter = b.onfocus = () => h.onSiteHover(s);
    b.onmouseleave = b.onblur = () => h.onSiteHover(null);
  });

  mountCompare(el, m, h);

  // Tabs scroll to their section; the active tab follows the scroll position.
  const nav = el.querySelector(".cv-tabs");
  const tabs = [...el.querySelectorAll("[data-tab]")];
  const secs = tabs.map((t) => el.querySelector(`[data-sec="${t.dataset.tab}"]`));
  tabs.forEach((t, k) => (t.onclick = () => {
    const top = secs[k].offsetTop - nav.offsetHeight - 4;
    el.scrollTo({ top, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }));
  const spy = () => {
    const y = el.scrollTop + nav.offsetHeight + 24;
    let k = 0;
    secs.forEach((s, j) => { if (s.offsetTop <= y) k = j; });
    if (el.scrollTop + el.clientHeight >= el.scrollHeight - 4) k = secs.length - 1;
    tabs.forEach((t, j) => t.classList.toggle("on", j === k));
  };
  el.onscroll = spy;
  spy();

  // Citizens and districts arrive with their files (each loaded once, on demand).
  const czHost = el.querySelector("[data-citizens]");
  Promise.resolve(h.loadData?.("citizens")).then((data) => {
    if (!czHost.isConnected) return;
    czHost.innerHTML = citizensHtml(m, data ?? null);
    mountCitizens(czHost, m, data);
  }, () => { if (czHost.isConnected) czHost.innerHTML = citizensHtml(m, null); });
  const dHost = el.querySelector("[data-districts]");
  const typeSlot = el.querySelector("[data-ctype]");
  Promise.all([h.loadData?.("districts"), Promise.resolve(h.loadData?.("military")).catch(() => null)]).then(([dd, mil]) => {
    if (!dHost.isConnected) return;
    dHost.innerHTML = districtsHtml(m, dd ?? null, mil ?? null);
    typeSlot.innerHTML = badgeHtml(m, dd ?? null);
    h.onDistricts?.(dd || mil ? cityDistricts(dd ?? null, mil ?? null, m.city.id) : []);
  }, () => { if (dHost.isConnected) dHost.innerHTML = districtsHtml(m, null, null); });

  // Member counties arrive with counties.json (loaded once, on demand).
  const host = el.querySelector("[data-counties]");
  Promise.resolve(h.loadCounties()).then((data) => {
    if (host.isConnected) host.innerHTML = countiesTable(m, data);
  }, () => { if (host.isConnected) host.innerHTML = `<p class="muted cv-note">County table not available.</p>`; });
}
