// Prosperity & Housing advisor: income vs home values, poverty, rents and unemployment.
import { esc, fin, colorScale, RAMPS } from "../core/util.js";
import { money, dollars, pct, int, count3, fmtShort, dec } from "../core/fmt.js";
import { barList, histogram, rampLegend } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { createScatter } from "../core/scatter.js";
import { section, tiles, segmented, lensButton, sourcesHtml, topBy, frameBtn } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";
import { mountRentTour, TOUR_ID, TOUR_TITLE } from "./rentTour.js";

const METRO_MIN = 250000;
const BIG_METRO = 500000;

export function mount(ctx) {
  if (ctx.params?.tema === TOUR_ID) return mountRentTour(ctx);
  const { app, data, el, link } = ctx;
  const n = data.nat;
  const { states, metros, counties } = data.levels;

  // The guided exploration of rent effort, one click from the advisor (also linked from the welcome screen).
  const tourBtn = () => `<button type="button" class="adv-tour-card" data-tour><span class="adv-kicker">Exploración guiada</span>
    <b>${esc(TOUR_TITLE)}</b><span class="d">Compara el peso del alquiler en la renta de los hogares, ciudad por ciudad.</span><i aria-hidden="true">›</i></button>`;
  el.insertAdjacentHTML("beforeend", tourBtn());
  el.addEventListener("click", (e) => { if (e.target.closest("[data-tour]")) ctx.switchTo("prosperity", { tema: TOUR_ID }); });

  el.insertAdjacentHTML("beforeend", tiles([
    { label: "Renta media", value: dollars(n.median_income), sub: "por hogar" },
    { label: "Vivienda de 90 m²", value: money(n.home_value), sub: `${dec(n.home_value / n.median_income, 1)}× la renta · alquiler ${dollars(n.median_rent)}/mes` },
    { label: "Paro", value: pct(n.unemployment), sub: "EPA, media de 4 trimestres" },
  ]));

  // --- income vs home value -------------------------------------------------------------------------------------
  const aBody = section(el, { title: "Lo que cuesta una vivienda", note: "Valor de la vivienda frente a la renta por hogar. Las líneas discontinuas marcan 3, 5 y 8 años de renta: por encima, la vivienda es menos asequible. El valor es el de una vivienda tipo de 90 m² al valor tasado de la provincia, así que todas las ciudades de una provincia comparten valor y se diferencian por su renta." });
  const aCtl = document.createElement("div");
  aCtl.className = "adv-row";
  aBody.appendChild(aCtl);
  let level = counties ? "counties" : "metros";
  segmented(aCtl, { label: "Lugares", value: level, options: [...(counties ? [{ value: "counties", label: "Provincias" }] : []), { value: "metros", label: "Ciudades" }], onChange: (v) => { level = v; drawAfford(); } });
  for (const [id, label] of [["income", "Lente de renta"], ["home", "Lente de vivienda"]]) {
    const b = lensButton(app, id, label);
    if (b) aCtl.appendChild(b);
  }
  const ratioDomain = [2, 10];
  const ratioColor = colorScale({ type: "seq", domain: ratioDomain, ramp: RAMPS.heat });
  const lv = () => data.levels[level];
  const inc = (r) => (level === "counties" ? r.v.income_household ?? r.v.income : r.v.median_income);
  const ratioOf = (r) => (fin(r.v.home_value) && fin(inc(r)) && inc(r) > 0 ? r.v.home_value / inc(r) : null);
  const scatter = createScatter(aBody, {
    height: 310, points: [],
    x: { label: "Renta media por hogar", fmt: money, log: true },
    y: { label: "Valor de la vivienda", fmt: money, log: true },
    size: { label: "Población", fmt: count3, max: 14, min: 1.4 },
    refLines: [{ k: 3, label: "3×" }, { k: 5, label: "5×" }, { k: 8, label: "8×" }],
    color: (c) => ratioColor(c), colorLabel: "Vivienda ÷ renta", colorFmt: (v) => `×${dec(+v, 1)}`,
    onHover: (p) => { link.hover(p ? rowsHighlight(lv(), [p.row]) : null); affTable.setHot(p ? p.key : null, false); },
    onClick: (p) => lv().focus(p.row),
    onBrush: (set) => {
      const sel = set ? lv().rows.filter((r) => set.has(r.key)) : [];
      link.base(sel.length ? rowsHighlight(lv(), sel, { dim: true }) : null, { frame: sel.length > 1 });
      affTable.setSelected(set);
      selInfo.innerHTML = sel.length ? `<b>${int(sel.length)}</b> seleccionados · ${count3(sel.reduce((a, r) => a + (r.v.population || 0), 0))} habitantes ${frameBtn()}<button type="button" class="adv-mini" data-clear>Quitar</button>` : "";
    },
  });
  aBody.insertAdjacentHTML("beforeend", rampLegend({ ramp: RAMPS.heat, domain: ratioDomain, fmt: (v) => `×${v}`, label: "Vivienda ÷ renta" }));
  const selInfo = document.createElement("div");
  selInfo.className = "adv-brushinfo";
  aBody.appendChild(selInfo);
  const clearSel = () => { scatter.setSelected(null); affTable.setSelected(null); link.base(null); selInfo.innerHTML = ""; };
  selInfo.addEventListener("click", (e) => { if (e.target.closest("[data-clear]")) clearSel(); });
  aBody.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">Tabla de asequibilidad</h4>`);
  const affTable = createTable(aBody, {
    caption: "Vivienda frente a renta", rank: true, maxHeight: 260, rows: [], search: "Buscar lugares",
    columns: [
      { key: "name", label: "Lugar", align: "l", value: (r) => r.name, html: (r) => `${esc(r.name)} <span class="sub">${esc(r.sub)}</span>` },
      { key: "inc", label: "Renta", value: inc, text: (r) => money(inc(r)) },
      { key: "home", label: "Vivienda", value: (r) => r.v.home_value, text: (r) => money(r.v.home_value) },
      { key: "ratio", label: "Relación", value: (r) => ratioOf(r), html: (r) => fin(ratioOf(r)) ? `<span class="dot" style="background:${ratioColor(ratioOf(r))}"></span>×${dec(ratioOf(r), 1)}` : "–" },
    ],
    sort: { key: "ratio", dir: "desc" },
    onHover: (r) => { link.hover(r ? rowsHighlight(lv(), [r]) : null); scatter.setHot(r ? r.key : null); },
    onClick: (r) => lv().focus(r),
  });
  function drawAfford() {
    clearSel();
    const rows = lv().rows.filter((r) => fin(ratioOf(r)));
    scatter.update({
      points: rows.map((r) => ({ key: r.key, x: inc(r), y: r.v.home_value, s: r.v.population, c: ratioOf(r), label: r.name, sub: r.sub, row: r })),
      labels: topBy(rows, (r) => r.v.population, { n: 6 }).map((x) => x.r.key),
    });
    affTable.setRows(rows);
  }
  drawAfford();

  // --- poverty --------------------------------------------------------------------------------------------------
  let povHist = null;
  if (counties?.field("poverty")) {
    const pBody = section(el, { title: "Poverty", note: "Counties by the share of people below the official poverty line. Hover a bar to outline those counties; the table lists them all." });
    const pCtl = document.createElement("div");
    pCtl.className = "adv-row";
    pBody.appendChild(pCtl);
    const lb = lensButton(app, "poverty", "Poverty lens");
    if (lb) pCtl.appendChild(lb);
    const pHost = document.createElement("div");
    pBody.appendChild(pHost);
    const usPov = (() => {
      let a = 0, w = 0;
      for (const r of counties.rows) if (fin(r.v.poverty) && fin(r.v.population)) { a += r.v.poverty * r.v.population; w += r.v.population; }
      return w ? a / w : null;
    })();
    povHist = histogram(pHost, {
      values: counties.rows.map((r) => ({ key: r.key, v: r.v.poverty, w: r.v.population })), bins: 30, domain: [0, 0.45], height: 120,
      fmt: (v) => fmtShort("pct", v), unitLabel: "counties", label: "Histogram of county poverty rates",
      colorOf: (_, t) => colorScale({ type: "seq", domain: [0, 1], ramp: RAMPS.heat })(t),
      markers: fin(usPov) ? [{ v: usPov, label: `Lower 48 ${pct(usPov)}` }] : [],
      onHover: (bin) => link.hover(bin ? rowsHighlight(counties, bin.keys.map((k) => counties.byKey.get(k)), { dim: true }) : null),
    });
    const povTable = createTable(pBody, {
      caption: "County poverty rates", rank: true, maxHeight: 240, rows: counties.rows.filter((r) => fin(r.v.poverty)), search: "Search counties",
      columns: [
        { key: "name", label: "County", align: "l", value: (r) => r.name, html: (r) => `${esc(r.name)} <span class="sub">${esc(r.sub)}</span>` },
        { key: "population", label: "People", value: (r) => r.v.population, text: (r) => count3(r.v.population) },
        { key: "poverty", label: "Poverty", value: (r) => r.v.poverty, text: (r) => pct(r.v.poverty), bar: { max: 0.5, color: "rgba(232,119,74,.4)" } },
        { key: "income", label: "Income", value: (r) => r.v.income, text: (r) => money(r.v.income) },
      ],
      sort: { key: "poverty", dir: "desc" },
      onHover: (r) => link.hover(r ? rowsHighlight(counties, [r]) : null),
      onClick: (r) => counties.focus(r),
    });
    ctx.cleanup(() => povTable.destroy());
  }

  // --- rent -----------------------------------------------------------------------------------------------------
  const rBody = section(el, { title: "Esfuerzo del alquiler por ciudad", note: `Alquiler mensual mediano × 12 ÷ renta media por hogar, en ciudades de ${count3(METRO_MIN)}+ habitantes (Ministerio de Vivienda e INE).` });
  const rentRows = (list) => list.map((x) => ({ key: x.r.key, label: x.r.name, sub: `${dollars(x.r.v.median_rent)}/mes`, value: x.v, text: pct(x.v), row: x.r }));
  const rOpts = { onHover: (r) => link.hover(r ? rowsHighlight(metros, [r.row]) : null), onClick: (r) => metros.focus(r.row) };
  const hi = topBy(metros.rows, (r) => r.v.rent_burden, { n: 10, min: METRO_MIN });
  const lo = topBy(metros.rows, (r) => r.v.rent_burden, { n: 5, min: METRO_MIN, asc: true });
  const rmax = Math.max(...hi.map((x) => x.v));
  rBody.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">Mayor esfuerzo</h4>`);
  barList(rBody, { ...rOpts, rows: rentRows(hi), max: rmax, ariaLabel: "Mayor esfuerzo del alquiler" });
  rBody.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">Menor esfuerzo</h4>`);
  barList(rBody, { ...rOpts, rows: rentRows(lo), max: rmax, ariaLabel: "Menor esfuerzo del alquiler" });
  rBody.insertAdjacentHTML("beforeend", `<button type="button" class="adv-link" data-tour>Compara las ciudades que quieras en «${esc(TOUR_TITLE)}» ›</button>`);

  // --- unemployment ---------------------------------------------------------------------------------------------
  const uBody = section(el, { title: "Paro", note: `Parados ÷ población activa (INE, Encuesta de Población Activa, por provincia). Ciudades de ${count3(BIG_METRO)}+ habitantes.` });
  const uHost = document.createElement("div");
  let uLevel = "states";
  segmented(uBody, { label: "Ámbito", value: uLevel, options: [{ value: "states", label: "Comunidades" }, { value: "metros", label: "Ciudades grandes" }], onChange: (v) => { uLevel = v; drawU(); } });
  uBody.appendChild(uHost);
  function drawU() {
    uHost.innerHTML = "";
    const lvU = uLevel === "states" ? states : metros;
    const min = uLevel === "states" ? 0 : BIG_METRO;
    const high = topBy(lvU.rows, (r) => r.v.unemployment, { n: 8, min });
    const low = topBy(lvU.rows, (r) => r.v.unemployment, { n: 8, min, asc: true });
    const max = Math.max(...high.map((x) => x.v));
    const mk = (list) => list.map((x) => ({ key: x.r.key, label: x.r.name, sub: uLevel === "metros" ? x.r.sub : "", value: x.v, text: pct(x.v), tone: x.v > n.unemployment * 1.03 ? "bad" : x.v < n.unemployment * 0.97 ? "good" : null, row: x.r }));
    const o = { max, onHover: (r) => link.hover(r ? rowsHighlight(lvU, [r.row]) : null), onClick: (r) => lvU.focus(r.row) };
    uHost.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">Más alto</h4>`);
    barList(uHost, { ...o, rows: mk(high) });
    uHost.insertAdjacentHTML("beforeend", `<h4 class="adv-h4">Más bajo</h4>`);
    barList(uHost, { ...o, rows: mk(low) });
  }
  drawU();

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["acs_1yr", "ine_adrh", "mivau_vivienda", "ine_epa_paro"], [
    `Fuentes: ${esc(data.vintage)}. El paro de cada ciudad es el de su provincia; la renta, la de su propio municipio.`,
    "El alquiler es la mediana de las viviendas alquiladas de cada municipio según las declaraciones de la renta de los caseros (SERPAVI): no incluye los alquileres no declarados.",
    "El valor de la vivienda es una vivienda tipo de 90 m² al valor tasado medio de la provincia: no hay datos abiertos por municipio, así que todas las ciudades de una provincia comparten valor.",
    "El esfuerzo del alquiler divide entre la renta media de todos los hogares, no solo la de los que alquilan.",
    "La renta es la renta neta media por hogar del Atlas de Distribución de Renta del INE, a partir de datos tributarios.",
    "La EPA es una encuesta: en las provincias pequeñas su margen de error es grande.",
    ...(data.countiesOffMap ? [`${int(data.countiesOffMap)} de las provincias más pequeñas no llegan a un hexágono, así que al seleccionarlas no se marca nada en el mapa.`] : []),
  ]));

  return {
    onMapHover(h) {
      const l = lv();
      const r = h.cell >= 0 ? l.rowAtCell(h.cell) : null;
      scatter.setHot(r ? r.key : null);
      affTable.setHot(r ? r.key : null);
      if (povHist && counties) {
        const c = h.cell >= 0 ? counties.rowAtCell(h.cell) : null;
        povHist.setHot(c ? povHist.binOf(c.v.poverty)?.i ?? null : null);
      }
    },
    onEscape() {
      if (scatter.selected) { clearSel(); return true; }
      return false;
    },
  };
}
