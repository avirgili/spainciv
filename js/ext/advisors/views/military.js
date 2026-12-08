// Military advisor ("General"): the armed forces' installations and training grounds (military.json, from
// OpenStreetMap), what each autonomous community holds, the garrison cities and the largest ranges.
// Spain publishes no headcount per base nor troops by place of residence: installations are sized by their land.
import { esc, fin, el as mk } from "../core/util.js";
import { int, count3 } from "../core/fmt.js";
import { stackedBars, sizeLegend, swatchLegend } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { section, tiles, chips, segmented, mapPicker, sourcesHtml } from "../core/view.js";
import { rowsHighlight, extendData } from "../core/data.js";
import { stateLens } from "../core/lenses.js";
import { frameBox, focusPoint } from "../core/frame.js";

// Colours per branch.
const COMP_COLOR = { army: "#7d9a46", navy: "#3f6fc2", air_force: "#6fb3e0", marines: "#c24a3e", other: "#9a9aa8" };
const COMP_SHORT = { army: "Tierra", navy: "Armada", air_force: "Aire", marines: "Inf. Marina", other: "Conjuntos" };
const COMP_GROUPS = [
  { id: "army", label: "Tierra", ids: ["army"] },
  { id: "sea", label: "Armada e Infantería de Marina", ids: ["navy", "marines"] },
  { id: "air", label: "Aire y Espacio", ids: ["air_force"] },
];
const TIER_LABEL = { major: "Principal", base: "Base", site: "Emplazamiento" };
const AREA_CAP = 150; // km²: circles stop growing here (San Gregorio is 337 km²)
const STEEL_RAMP = ["#141b26", "#2a3a52", "#46627f", "#6f91ad", "#a9c3d6", "#eef4f8"];
const km2 = (v) => (!fin(v) ? "–" : v >= 10 ? `${count3(v)} km²` : v < 0.05 ? "< 0,1 km²" : `${v.toFixed(1).replace(".", ",")} km²`);

export async function mount(ctx) {
  const { app, data, el, link } = ctx;
  await extendData(data, ["military"]);
  const mil = app.data.military;
  if (!mil) {
    el.innerHTML = `<p class="adv-empty pad">Aún no hay datos de instalaciones militares de España, así que el General no tiene nada que contar.</p>`;
    return {};
  }
  const { states: stLevel, metros } = data.levels;
  const comps = (mil.components || []).map((c) => ({ ...c, color: COMP_COLOR[c.id] || "#9a9aa8", short: COMP_SHORT[c.id] || c.name }));
  const compById = new Map(comps.map((c) => [c.id, c]));
  const insts = (mil.installations || []).map((it, i) => ({ ...it, key: it.id || String(i) }));
  const instByKey = new Map(insts.map((it) => [it.key, it]));
  const vint = mil.vintage || {};
  const stateIdx = (abbr) => stLevel.byKey.get(abbr)?.ref ?? null;
  const stateName = (abbr) => stLevel.byKey.get(abbr)?.name || abbr;
  const instCells = (it) => (it.cells && it.cells.length ? it.cells : it.cell != null ? [it.cell] : []);
  const cellInst = new Map();
  for (const it of insts) for (const c of instCells(it)) if (!cellInst.has(c)) cellInst.set(c, it);
  const cellRange = new Map();
  for (const r of mil.ranges || []) for (const c of r.cells || []) if (!cellRange.has(c)) cellRange.set(c, r);
  const big = (it) => it.tier === "major" || it.tier === "base";

  const st = { comps: new Set(comps.map((c) => c.id)), tier: "big", state: null };

  // --- headline -------------------------------------------------------------------------------------------------
  const nTier = (t) => insts.filter((it) => it.tier === t).length;
  const land = insts.reduce((s, it) => s + (it.area_km2 || 0), 0);
  const garrisonCount = Object.keys(mil.cities || {}).length;
  el.insertAdjacentHTML("beforeend", tiles([
    { label: "Instalaciones", value: int(insts.length), sub: `${int(nTier("major"))} principales · ${int(nTier("base"))} bases`, color: "#a9c3d6" },
    { label: "Terreno militar", value: `${count3(land)} km²`, sub: `${int((mil.ranges || []).length)} grandes campos de maniobras` },
    { label: "Plazas militares", value: int(garrisonCount), sub: "ciudades con guarnición" },
  ]) + `<p class="adv-callout">No se publican efectivos por base, así que el mapa mide cada instalación por el terreno dentro de su contorno.</p>`);

  // --- map colour -----------------------------------------------------------------------------------------------
  const mapRow = mk("div", "adv-sec adv-mapsec");
  el.appendChild(mapRow);
  const perState = new Map();
  for (const it of insts) {
    if (!it.state) continue;
    const s = perState.get(it.state) || { n: 0, big: 0, area: 0, by: {}, areaBy: {} };
    s.n++;
    if (big(it)) s.big++;
    s.area += it.area_km2 || 0;
    s.by[it.component] = (s.by[it.component] || 0) + 1;
    s.areaBy[it.component] = (s.areaBy[it.component] || 0) + (it.area_km2 || 0);
    perState.set(it.state, s);
  }
  const areaLens = () => stateLens(data, "mil-area", (abbr) => perState.get(abbr)?.area ?? 0, {
    name: "Terreno militar", emoji: "🎖️", format: "int", unit: "km²", ramp: STEEL_RAMP, source: "osm_military",
    description: "Superficie de las instalaciones militares de cada comunidad autónoma (OpenStreetMap). Cada hexágono toma la de su comunidad.",
  });
  mapPicker(ctx, mapRow, {
    value: "terrain",
    options: [
      { value: "terrain", label: "Terreno", lens: () => null },
      { value: "area", label: "Terreno militar", lens: areaLens },
    ],
  });

  // --- installations --------------------------------------------------------------------------------------------
  const iBody = section(el, {
    title: "Instalaciones", kicker: esc(vint.installations || "OpenStreetMap"),
    note: `Bases, acuartelamientos, bases aéreas y navales y campos de maniobras: el área del círculo sigue al terreno dentro de su contorno (hasta ${int(AREA_CAP)} km²). ${esc(mil.rules?.tier || "")}`,
  });
  const counts = new Map();
  for (const it of insts) counts.set(it.component, (counts.get(it.component) || 0) + 1);
  const compChips = chips(iBody, {
    label: "Ejércitos",
    items: comps.filter((c) => counts.get(c.id)).map((c) => ({ key: c.id, label: c.short, color: c.color, count: counts.get(c.id) })),
    onChange: (on) => { st.comps = on; apply(); },
  });
  const qRow = mk("div", "adv-row");
  qRow.innerHTML = COMP_GROUPS.map((g) => `<button type="button" class="adv-mini" data-g="${g.id}">${esc(g.label)}</button>`).join("") + `<button type="button" class="adv-mini" data-g="all">Todos</button>`;
  iBody.appendChild(qRow);
  qRow.addEventListener("click", (e) => {
    const g = e.target.closest("[data-g]")?.dataset.g;
    if (!g) return;
    st.comps = g === "all" ? new Set(comps.map((c) => c.id)) : new Set(COMP_GROUPS.find((x) => x.id === g).ids);
    compChips.set(st.comps);
    apply();
  });
  const tRow = mk("div", "adv-row");
  iBody.appendChild(tRow);
  segmented(tRow, {
    label: "Tamaño", value: st.tier,
    options: [{ value: "major", label: "Principales" }, { value: "big", label: "Principales y bases" }, { value: "all", label: "Todas" }],
    onChange: (v) => { st.tier = v; apply(); },
  });
  const stateChip = mk("div", "adv-row adv-filterbar");
  iBody.appendChild(stateChip);
  stateChip.addEventListener("click", (e) => { if (e.target.closest("[data-clear-state]")) setState(null); });
  const legend = mk("div");
  legend.innerHTML = sizeLegend([5, 50, AREA_CAP], (v) => 14 * Math.sqrt(v / AREA_CAP), (v) => `${int(v)} km²`, "Área del círculo = terreno dentro del contorno");
  iBody.appendChild(legend);
  const instTable = createTable(iBody, {
    caption: "Instalaciones militares", search: "Buscar instalaciones, comunidades", rank: true, maxHeight: 280,
    searchText: (r) => `${r.name} ${r.state} ${stateName(r.state)} ${compById.get(r.component)?.name || ""}`,
    columns: [
      { key: "name", label: "Instalación", align: "l", width: "minmax(0,1.9fr)", value: (r) => r.name, html: (r) => `<i class="dot" style="background:${esc(compById.get(r.component)?.color || "#999")}"></i>${esc(r.name)}${r.joint ? ` <span class="sub">uso conjunto</span>` : ""}`, tip: (r) => `${r.name} · ${compById.get(r.component)?.name || r.component}` },
      { key: "component", label: "Ejército", align: "l", width: "minmax(0,.9fr)", hideBelow: 400, value: (r) => compById.get(r.component)?.short, text: (r) => compById.get(r.component)?.short || r.component },
      { key: "tier", label: "Tipo", align: "l", width: "minmax(0,.8fr)", value: (r) => ({ major: 0, base: 1, site: 2 })[r.tier], text: (r) => TIER_LABEL[r.tier] || r.tier },
      { key: "state", label: "CA", align: "l", width: "36px", value: (r) => r.state, text: (r) => r.state || "–", title: "Comunidad autónoma" },
      { key: "area", label: "Superficie", width: "minmax(0,.8fr)", value: (r) => r.area_km2, text: (r) => km2(r.area_km2), title: "Terreno dentro del contorno" },
    ],
    rows: [], sort: { key: "area", dir: "desc" },
    onHover: (r) => {
      link.hover(r ? { cells: new Set(instCells(r)), label: r.name } : null);
      bubbles.setHot(r ? r.key : null);
    },
    onClick: (r) => flyTo(r),
  });
  function flyTo(r) {
    if (r.cells && r.cells.length > 2) {
      const b = app.highlightBounds({ cells: new Set(r.cells) });
      if (b) return frameBox(app, b, { pad: 60, maxScale: 3 });
    }
    focusPoint(app, r.x, r.y, Math.min(app.cam.maxScale, Math.max(app.cam.scale, (app.cam.fitScale || 1) * 3)));
  }

  // --- by community ---------------------------------------------------------------------------------------------
  const sBody = section(el, {
    title: "Por comunidad autónoma",
    note: "Cuántas instalaciones (principales y bases) y cuánto terreno militar tiene cada comunidad, por ejército. Haz clic en una para ver su detalle y filtrar las instalaciones.",
  });
  const sCtl = mk("div", "adv-row");
  sBody.appendChild(sCtl);
  let metric = "count";
  segmented(sCtl, {
    label: "Medida", value: metric,
    options: [{ value: "count", label: "Instalaciones" }, { value: "area", label: "Terreno" }],
    onChange: (v) => { metric = v; drawStates(); },
  });
  const sHost = mk("div");
  sBody.appendChild(sHost);
  const sLegend = mk("div");
  sBody.appendChild(sLegend);
  const detail = mk("div", "adv-detail");
  sBody.appendChild(detail);
  let stacks = null;
  const keys = comps.map((c) => ({ key: c.id, label: c.short, color: c.color }));
  function drawStates() {
    const rows = [...stLevel.rows].map((r) => {
      const lst = insts.filter((it) => it.state === r.key && (metric === "area" || big(it)));
      const parts = {};
      for (const it of lst) parts[it.component] = (parts[it.component] || 0) + (metric === "area" ? it.area_km2 || 0 : 1);
      const total = Object.values(parts).reduce((a, b) => a + b, 0);
      return { key: r.key, label: r.name, sub: "", parts, total, text: metric === "area" ? km2(total) : int(total) };
    }).filter((r) => r.total > 0).sort((a, b) => b.total - a.total);
    sHost.innerHTML = "";
    stacks = stackedBars(sHost, {
      rows, keys, fmt: (v) => (metric === "area" ? km2(v) : int(v)), ariaLabel: "Defensa por comunidad autónoma",
      onHover: (x) => {
        if (!x) return link.hover(null);
        const i = stateIdx(x.row.key);
        link.hover(i != null ? { states: new Set([i]), dimOthers: true, label: x.row.label } : null);
      },
      onClick: (x) => setState(st.state === x.row.key ? null : x.row.key, true),
    });
    if (st.state) stacks.setSelected(st.state);
    sLegend.innerHTML = swatchLegend(keys);
  }

  function drawDetail() {
    const abbr = st.state;
    if (!abbr) { detail.innerHTML = ""; return; }
    const s = perState.get(abbr);
    if (!s) { detail.innerHTML = `<p class="adv-empty">No hay instalaciones militares en ${esc(stateName(abbr))} en OpenStreetMap.</p>`; return; }
    const majors = insts.filter((it) => it.state === abbr && it.tier === "major");
    detail.innerHTML = `<div class="adv-card-detail">
      <h4 class="adv-h4">${esc(stateName(abbr))}</h4>
      ${tiles([
        { label: "Instalaciones", value: int(s.n), sub: `${int(s.big)} principales y bases` },
        { label: "Terreno militar", value: km2(s.area), sub: "dentro de sus contornos" },
        { label: "Principales", value: int(majors.length), sub: majors.length ? "" : "ninguna" },
      ])}
      <p class="adv-note"><b>Por ejército:</b> ${comps.filter((c) => s.by[c.id]).map((c) => `${esc(c.name)} ${int(s.by[c.id])}`).join(" · ")}.</p>
      ${majors.length ? `<p class="adv-note"><b>Principales:</b> ${majors.map((it) => esc(it.name)).join(" · ")}.</p>` : ""}
    </div>`;
  }

  // --- garrisons ------------------------------------------------------------------------------------------------
  const gBody = section(el, { title: "Plazas militares", note: esc(mil.rules?.encampment || mil.rule || "") });
  const garrisons = Object.entries(mil.cities || {}).map(([id, c]) => ({ ...c, key: id, row: metros.byKey.get(id) })).filter((g) => g.row);
  const gTable = createTable(gBody, {
    caption: "Plazas militares", rank: true, maxHeight: 250, search: "Buscar ciudades",
    searchText: (g) => g.row.name,
    columns: [
      { key: "name", label: "Ciudad", align: "l", width: "minmax(0,1.6fr)", value: (g) => g.row.name, html: (g) => `${esc(g.row.name)} <span class="sub">${esc(g.row.sub)}</span>`, tip: (g) => `${g.row.name}: ${(g.installations || []).map((id) => instByKey.get(id)?.name || id).join(", ")}` },
      { key: "tier", label: "Tipo", align: "l", width: "minmax(0,.9fr)", value: (g) => (g.tier === "fortress" ? 0 : 1), text: (g) => `${g.tier === "fortress" ? "Fortaleza" : "Guarnición"}${g.naval ? " ⚓" : ""}` },
      { key: "n", label: "Instal.", value: (g) => g.installation_count, text: (g) => int(g.installation_count), title: "Instalaciones principales y bases que cuentan" },
      { key: "points", label: "Puntos", value: (g) => g.points, text: (g) => int(g.points), bar: { max: Math.max(...garrisons.map((g) => g.points || 0), 1), color: "rgba(135,150,171,.35)" }, title: "Una instalación principal vale 4 puntos y una base 1" },
    ],
    rows: garrisons, sort: { key: "points", dir: "desc" },
    onHover: (g) => link.hover(g ? rowsHighlight(metros, [g.row]) : null),
    onClick: (g) => metros.focus(g.row),
  });
  gBody.insertAdjacentHTML("beforeend", `<p class="adv-note">⚓ naval: la Armada y la Infantería de Marina pesan más que el resto en esa ciudad.</p>`);

  // --- ranges ---------------------------------------------------------------------------------------------------
  const rBody = section(el, { title: "Campos de maniobras y tiro", note: esc(mil.rules?.ranges || "") });
  const ranges = (mil.ranges || []).map((r) => ({ ...r, key: r.id }));
  const rTable = createTable(rBody, {
    caption: "Los mayores campos de maniobras", rank: true, maxHeight: 240,
    columns: [
      { key: "name", label: "Campo", align: "l", width: "minmax(0,2fr)", value: (r) => r.name, html: (r) => `<i class="dot" style="background:${esc(compById.get(r.component)?.color || "#999")}"></i>${esc(r.name)}` },
      { key: "state", label: "CA", align: "l", width: "36px", value: (r) => r.state, text: (r) => r.state || "–" },
      { key: "area", label: "Superficie", width: "minmax(0,.9fr)", value: (r) => r.area_km2, text: (r) => km2(r.area_km2), bar: { max: Math.max(...ranges.map((r) => r.area_km2 || 0), 1), color: "rgba(194,74,62,.3)" } },
    ],
    rows: ranges, sort: { key: "area", dir: "desc" },
    onHover: (r) => link.hover(r ? { cells: new Set(r.cells || []), dimOthers: true, color: "#f09a7f", label: r.name } : null),
    onClick: (r) => { const b = app.highlightBounds({ cells: new Set(r.cells || []) }); if (b) frameBox(app, b, { pad: 60, maxScale: 2.6 }); },
  });

  // --- people ---------------------------------------------------------------------------------------------------
  section(el, {
    title: "Militares y veteranos",
    note: "Aún no hay datos de efectivos de las Fuerzas Armadas ni de veteranos por lugar de residencia en España.",
  });

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, mil.sources || ["osm_military"], [
    esc(mil.caveats || ""),
    esc(mil.rules?.components || ""),
    esc(mil.rules?.joint || ""),
    "El tipo de cada instalación sale de su superficie y de una lista corta, nunca de sus efectivos: un campo de maniobras «principal» puede tener poca gente, y un cuartel general pequeño, mucha.",
    "Las plazas de soberanía del norte de África (Peñón de Vélez de la Gomera, Alhucemas, Chafarinas) y la isla de Alborán no caben en el mapa.",
  ].filter(Boolean)));

  // --- map ------------------------------------------------------------------------------------------------------
  const bubbles = ctx.bubbles("bases", {
    rMax: 14, minR: 2.6, alpha: 0.6,
    tip: (b) => {
      const it = b.it, c = compById.get(it.component);
      return `<b>${esc(it.name)}</b><br>${esc(c?.name || it.component)} · ${esc(TIER_LABEL[it.tier] || it.tier)}${fin(it.area_km2) ? ` · ${km2(it.area_km2)}` : ""}${it.state ? ` · ${esc(it.state)}` : ""}`;
    },
    onHover: (b) => {
      instTable.setHot(b ? b.key : null);
      link.hover(b && b.it.cells?.length ? { cells: new Set(b.it.cells), noBeacon: true } : null);
    },
    onClick: (b) => { instTable.setHot(b.key); flyTo(b.it); },
  });

  function visible() {
    return insts.filter((it) => st.comps.has(it.component) && (st.tier === "all" || it.tier === "major" || (st.tier === "big" && it.tier === "base")) && (!st.state || it.state === st.state));
  }
  function setState(abbr, fly = false) {
    st.state = abbr;
    stacks?.setSelected(abbr);
    if (!abbr) stacks?.setSelected(null);
    apply();
    drawDetail();
    const i = abbr ? stateIdx(abbr) : null;
    if (i != null && fly) {
      const b = app.highlightBounds({ states: new Set([i]) });
      if (b) frameBox(app, b, { pad: 30, maxScale: 2.6 });
    }
  }
  function apply() {
    const vis = visible();
    instTable.setRows(vis);
    bubbles.set(vis.map((it) => ({ key: it.key, x: it.x, y: it.y, value: fin(it.area_km2) ? Math.min(AREA_CAP, it.area_km2) : 0, color: compById.get(it.component)?.color || "#999", it })), { vMax: AREA_CAP });
    const i = st.state ? stateIdx(st.state) : null;
    link.base(i != null ? { states: new Set([i]), dimOthers: true } : null);
    stateChip.innerHTML = st.state
      ? `<span class="adv-fchip">Comunidad: <b>${esc(stateName(st.state))}</b> · ${int(vis.length)} instalaciones<button type="button" data-clear-state aria-label="Quitar el filtro de comunidad">✕</button></span>`
      : "";
  }
  drawStates();
  apply();

  return {
    onMapHover(h) {
      const owner = h.cell >= 0 ? app.w.raw.owner[h.cell] : -1;
      const abbr = owner >= 0 ? stLevel.rows[owner]?.key : null;
      stacks?.setHot(abbr || null);
      const r = h.cell >= 0 ? cellRange.get(h.cell) : null;
      rTable.setHot(r ? r.id : null, !!r);
      const inst = h.item?.kind === "fort" ? instByKey.get(h.item.data?.id) : h.cell >= 0 ? cellInst.get(h.cell) : null;
      if (inst) instTable.setHot(inst.key);
      if (h.item?.kind === "range") rTable.setHot(h.item.data?.id ?? null);
      const m = h.cell >= 0 ? metros.rowAtCell(h.cell) : null;
      gTable.setHot(m && mil.cities?.[m.key] ? m.key : null, false);
    },
    onMapClick(ev) {
      const fort = ev.item?.kind === "fort" ? instByKey.get(ev.item.data?.id) : null;
      if (fort) { instTable.setHot(fort.key); flyTo(fort); return true; }
      // A click on a community (not a city) filters the General's view to it; a second click clears it.
      if (ev.city || ev.state == null) return false;
      const abbr = stLevel.rows[ev.state]?.key;
      if (!abbr) return false;
      setState(st.state === abbr ? null : abbr);
      return true;
    },
    onEscape() {
      if (st.state) { setState(null); return true; }
      return false;
    },
  };
}
