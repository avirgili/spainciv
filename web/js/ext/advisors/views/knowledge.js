// Knowledge advisor: degrees, broadband and the Science yield.
import { esc, fin, ratio, colorScale, robustDomain, RAMPS } from "../core/util.js";
import { money, pct, int, count3, fmtShort, dec } from "../core/fmt.js";
import { barList, histogram, rampLegend } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { createScatter } from "../core/scatter.js";
import { section, tiles, segmented, mapPicker, frameBtn, sourcesHtml, topBy } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";
import { scienceLens, countyLens } from "../core/lenses.js";

const METRO_MIN = 250000;

export function mount(ctx) {
  const { app, data, el, link } = ctx;
  const n = data.nat;
  const nation = app.data.nation;
  const { metros, counties } = data.levels;
  const sci = nation.yields?.find((y) => y.key === "science");
  const usSci = n.yields?.science;
  const usShare = ratio(usSci, n.employed);
  const wavg = (k) => {
    if (!counties) return null;
    let a = 0, w = 0;
    for (const r of counties.rows) if (fin(r.v[k]) && fin(r.v.population)) { a += r.v[k] * r.v.population; w += r.v.population; }
    return w ? a / w : null;
  };

  el.insertAdjacentHTML("beforeend", tiles([
    { label: "Trabajadores de ciencia", value: count3(usSci), sub: `el ${pct(usShare)} de los ocupados`, color: sci?.color },
    { label: "Con estudios universitarios", value: pct(wavg("bachelors")), sub: fin(wavg("bachelors")) ? "personas de 15 años o más (censo)" : "aún sin datos" },
    ...(counties?.field("broadband") ? [{ label: "Banda ancha", value: pct(wavg("broadband")), sub: "hogares" }] : []),
  ]));
  const hasBB = !!counties?.field("broadband");
  const degLens = () => app.lensById?.get("bachelors") ? "bachelors" : countyLens(data, "bachelors", { name: "Universitarios", group: "prosperity" });

  // --- the map: degrees by default (the scatter's x axis), or the Science yield's share by metro ----------------
  const mapRow = document.createElement("div");
  mapRow.className = "adv-sec adv-mapsec";
  el.appendChild(mapRow);
  const picker = mapPicker(ctx, mapRow, {
    value: counties ? "bachelors" : "science",
    options: [
      ...(counties ? [{ value: "bachelors", label: "Universitarios", lens: degLens }] : []),
      { value: "science", label: "Empleo en ciencia", lens: () => scienceLens(data) },
      ...(hasBB ? [{ value: "broadband", label: "Banda ancha", lens: () => "broadband" }] : []),
      { value: "terrain", label: "Terreno", lens: () => null },
    ],
  });

  // --- science yield --------------------------------------------------------------------------------------------
  const sBody = section(el, { title: "El rendimiento de Ciencia", note: `${esc(sci?.description || "")} En la clasificación por proporción, ciudades de ${count3(METRO_MIN)}+ habitantes.` });
  const sHost = document.createElement("div");
  let mode = "share";
  segmented(sBody, { label: "Ordenar por", value: mode, options: [{ value: "share", label: "Parte del empleo" }, { value: "abs", label: "Más trabajadores" }], onChange: (v) => { mode = v; drawSci(); } });
  const sMap = document.createElement("button");
  sMap.type = "button";
  sMap.className = "adv-mini";
  sMap.textContent = "Colorear el mapa por empleo en ciencia";
  sMap.addEventListener("click", () => picker.set("science"));
  sBody.querySelector(".adv-seg")?.after(sMap);
  sBody.appendChild(sHost);
  const share = (r) => ratio(r.v.y_science, r.v.employed);
  function drawSci() {
    sHost.innerHTML = "";
    const list = mode === "abs" ? topBy(metros.rows, (r) => r.v.y_science, { n: 12 }) : topBy(metros.rows, share, { n: 12, min: METRO_MIN });
    barList(sHost, {
      rank: true, ariaLabel: "Líderes en ciencia",
      rows: list.map((x) => ({ key: x.r.key, label: x.r.name, sub: mode === "abs" ? pct(share(x.r)) : `×${dec(share(x.r) / usShare, 2)} España`, value: x.v, text: mode === "abs" ? count3(x.v) : pct(x.v), color: sci?.color, row: x.r })),
      onHover: (r) => link.hover(r ? rowsHighlight(metros, [r.row]) : null),
      onClick: (r) => metros.focus(r.row),
    });
  }
  drawSci();

  if (!counties) {
    el.insertAdjacentHTML("beforeend", `<p class="adv-empty pad">Los gráficos por provincia aún no están disponibles para España (falta counties.json).</p>`);
    el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["acs_1yr"], []));
    return {};
  }

  // --- degrees vs income ----------------------------------------------------------------------------------------
  const cKey = hasBB ? "broadband" : "foreign_born";
  const cLabel = hasBB ? "Banda ancha" : "Nacidos en el extranjero";
  const dBody = section(el, { title: "Estudios y renta", note: `Parte de la población con estudios universitarios frente a la renta media por hogar; color = ${cLabel.toLowerCase()}. Arrastra para seleccionar; pasa el ratón por el mapa para encontrar un lugar.` });
  const dCtl = document.createElement("div");
  dCtl.className = "adv-row";
  dBody.appendChild(dCtl);
  let level = "counties";
  if (metros.rows.some((r) => fin(r.v.bachelors))) segmented(dCtl, { label: "Lugares", value: level, options: [{ value: "counties", label: "Provincias" }, { value: "metros", label: "Ciudades" }], onChange: (v) => { level = v; drawDeg(); } });
  const lv = () => data.levels[level];
  const inc = (r) => (level === "counties" ? r.v.income_household ?? r.v.income : r.v.median_income);
  const bbDom = robustDomain(counties.rows.map((r) => r.v[cKey]), 0.02) || [0.7, 0.95];
  const bbColor = colorScale({ type: "seq", domain: bbDom, ramp: RAMPS.seq });
  const scatter = createScatter(dBody, {
    height: 300, points: [],
    x: { label: "Con estudios universitarios", fmt: (v) => fmtShort("pct", v) },
    y: { label: "Renta media por hogar", fmt: money, log: true },
    size: { label: "Población", fmt: count3, max: 14, min: 1.4 },
    color: (c) => bbColor(c), colorLabel: cLabel, colorFmt: (v) => pct(v),
    onHover: (p) => link.hover(p ? rowsHighlight(lv(), [p.row]) : null),
    onClick: (p) => lv().focus(p.row),
    onBrush: (set) => {
      const sel = set ? lv().rows.filter((r) => set.has(r.key)) : [];
      link.base(sel.length ? rowsHighlight(lv(), sel, { dim: true }) : null, { frame: sel.length > 1 });
      selInfo.innerHTML = sel.length ? `<b>${int(sel.length)}</b> ${level === "counties" ? "provincias" : "ciudades"} · ${count3(sel.reduce((a, r) => a + (r.v.population || 0), 0))} habitantes ${frameBtn()}<button type="button" class="adv-mini" data-clear>Quitar</button>` : "";
    },
  });
  dBody.insertAdjacentHTML("beforeend", rampLegend({ ramp: RAMPS.seq, domain: bbDom, fmt: (v) => fmtShort("pct", v), label: cLabel }));
  const selInfo = document.createElement("div");
  selInfo.className = "adv-brushinfo";
  dBody.appendChild(selInfo);
  const clearSel = () => { scatter.setSelected(null); link.base(null); selInfo.innerHTML = ""; };
  selInfo.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) clearSel(); });
  function drawDeg() {
    clearSel();
    const rows = lv().rows;
    scatter.update({
      points: rows.map((r) => ({ key: r.key, x: r.v.bachelors, y: inc(r), s: r.v.population, c: r.v[cKey], label: r.name, sub: r.sub, row: r })),
      labels: topBy(rows, (r) => r.v.population, { n: 6 }).map((x) => x.r.key),
    });
  }
  drawDeg();

  // --- broadband ------------------------------------------------------------------------------------------------
  let bbHist = null;
  if (hasBB) {
  const bBody = section(el, { title: "Who is offline", note: "Counties by the share of households with any broadband subscription (cable, fibre, DSL, satellite or a cellular data plan). Hover a bar to outline those counties." });
  const bHost = document.createElement("div");
  bBody.appendChild(bHost);
  bbHist = histogram(bHost, {
    values: counties.rows.map((r) => ({ key: r.key, v: r.v.broadband })), bins: 30, domain: [0.5, 1], height: 120,
    fmt: (v) => fmtShort("pct", v), unitLabel: "counties", label: "Histogram of county broadband shares",
    colorOf: (_, t) => colorScale({ type: "seq", domain: [0, 1], ramp: RAMPS.seq })(t),
    onHover: (bin) => link.hover(bin ? rowsHighlight(counties, bin.keys.map((k) => counties.byKey.get(k)), { dim: true }) : null),
  });
  createTable(bBody, {
    caption: "County broadband", rank: true, maxHeight: 240, search: "Search counties",
    rows: counties.rows.filter((r) => fin(r.v.broadband)),
    columns: [
      { key: "name", label: "County", align: "l", value: (r) => r.name, html: (r) => `${esc(r.name)} <span class="sub">${esc(r.sub)}</span>` },
      { key: "population", label: "People", value: (r) => r.v.population, text: (r) => count3(r.v.population) },
      { key: "broadband", label: "Broadband", value: (r) => r.v.broadband, text: (r) => pct(r.v.broadband), bar: { max: 1, color: "rgba(74,134,214,.4)" } },
      { key: "bachelors", label: "Degrees", value: (r) => r.v.bachelors, text: (r) => pct(r.v.bachelors) },
    ],
    sort: { key: "broadband", dir: "asc" },
    onHover: (r) => link.hover(r ? rowsHighlight(counties, [r]) : null),
    onClick: (r) => counties.focus(r),
  });
  }

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["acs_1yr", "ine_censo"], [
    "Los trabajadores de ciencia son los de los sectores de información y comunicaciones y de actividades profesionales, científicas y técnicas (Eurostat): cuentan sectores enteros, no profesiones.",
    "Los estudios universitarios son los del censo del INE (personas de 15 años o más; grado, diplomatura, licenciatura, máster o doctorado), sumados por provincia.",
    "El mapa de empleo en ciencia colorea solo las ciudades (los hexágonos grises quedan fuera de ellas).",
    ...(hasBB ? ["La banda ancha cuenta cualquier suscripción de pago, también una tarifa de datos del móvil: mide el acceso en casa, no la velocidad."] : []),
    ...(data.countiesOffMap ? [`${int(data.countiesOffMap)} de las provincias más pequeñas no llegan a un hexágono, así que al seleccionarlas no se marca nada en el mapa.`] : []),
  ]));

  return {
    onMapHover(h) {
      const r = h.cell >= 0 ? lv().rowAtCell(h.cell) : null;
      scatter.setHot(r ? r.key : null);
      const c = h.cell >= 0 ? counties.rowAtCell(h.cell) : null;
      bbHist?.setHot(c ? bbHist.binOf(c.v.broadband)?.i ?? null : null);
    },
    onEscape() {
      if (scatter.selected) { clearSel(); return true; }
      return false;
    },
  };
}
