// Guided exploration "¿Dónde pesa más el alquiler?", inside the Prosperity & Housing advisor
// (#advisor=prosperity&tema=alquiler, optionally &comparar=<city ids>).
//
// What the data allows, and so what this shows:
//   * the rent effort (median monthly rent × 12 ÷ mean household income) exists per city (municipality): SERPAVI
//     rent and INE ADRH income, both municipal. It is shown as the city circles' colour, the comparison and the
//     ranking.
//   * the map's lenses are per province, and there is no provincial household income to divide by (the income lens
//     is per person), so there is no effort lens: the map is coloured with the Alquiler lens, monthly rent, and says so.
import { esc, fin, colorScale, RAMPS } from "../core/util.js";
import { money, dollars, pct, count3, int } from "../core/fmt.js";
import { barList, rampLegend, sizeLegend } from "../core/charts.js";
import { createTable } from "../core/table.js";
import { section, sourcesHtml } from "../core/view.js";
import { rowsHighlight } from "../core/data.js";
import { cityPicker } from "../../../ui/cityPicker.js";

export const TOUR_ID = "alquiler";
export const TOUR_TITLE = "¿Dónde pesa más el alquiler?";
const DEFAULT_CITIES = ["28079", "08019", "46250"]; // Madrid, Barcelona, Valencia
const MAX_CITIES = 6;
const R_MAX = 18;

export function mountRentTour(ctx) {
  const { app, data, el, link } = ctx;
  const n = data.nat;
  const { metros } = data.levels;
  const effort = (r) => r.v.rent_burden;
  const rows = metros.rows.filter((r) => fin(effort(r)));
  const byKey = new Map(rows.map((r) => [r.key, r]));
  const srcRent = data.source("mivau_vivienda");
  const srcInc = data.source("ine_adrh");
  // The period of each figure, from the sources' vintage text ("…SERPAVI 2024; valor tasado…", "renta: INE ADRH 2024").
  const yearOf = (src, re) => (String(src?.vintage || "").match(re) || [])[1] || null;
  const rentYear = yearOf(srcRent, /SERPAVI\s*(\d{4})/), incYear = yearOf(srcInc, /ADRH\s*(\d{4})/);

  // --- intro and exits ------------------------------------------------------------------------------------------
  const intro = document.createElement("div");
  intro.className = "adv-tour";
  intro.innerHTML = `
    <div class="adv-kicker">Exploración guiada</div>
    <h3>${esc(TOUR_TITLE)}</h3>
    <p>Qué parte de lo que gana un hogar se iría en pagar el alquiler, ciudad por ciudad. Compara las que te interesen,
      mira la clasificación completa y comparte el enlace: abre esta misma vista con tus ciudades.</p>
    <div class="adv-tour-actions">
      <button type="button" class="adv-mini" data-copy>Copiar enlace</button>
      <button type="button" class="adv-mini" data-full>Ver el asesor completo</button>
      <button type="button" class="adv-mini primary" data-exit>Salir y explorar el mapa</button>
    </div>
    <p class="adv-tour-msg" aria-live="polite"></p>`;
  el.appendChild(intro);
  const msg = intro.querySelector(".adv-tour-msg");
  intro.addEventListener("click", async (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.hasAttribute("data-exit")) app.setMode(null);
    else if (b.hasAttribute("data-full")) ctx.switchTo("prosperity", {});
    else if (b.hasAttribute("data-copy")) {
      app.hash?.flush?.();
      let ok = false;
      try { await navigator.clipboard.writeText(location.href); ok = true; } catch { /* no clipboard: show the link */ }
      msg.innerHTML = ok ? "Enlace copiado." : `Copia este enlace: <code>${esc(location.href)}</code>`;
    }
  });

  // --- what it measures -----------------------------------------------------------------------------------------
  const covered = rows.length, total = metros.rows.length;
  const mBody = section(el, { title: "Qué mide el esfuerzo del alquiler" });
  mBody.insertAdjacentHTML("beforeend", `
    <p class="adv-formula"><b>Esfuerzo</b> = alquiler mensual mediano × 12 ÷ renta media por hogar</p>
    <dl class="adv-defs">
      <dt>Alquiler mensual mediano</dt>
      <dd>El de las viviendas alquiladas de cada municipio, según las declaraciones de la renta de los caseros
        (Sistema Estatal de Referencia del Precio del Alquiler, SERPAVI). ${esc(srcRent?.publisher || "Ministerio de Vivienda")}${rentYear ? ` · <span class="v">datos de ${rentYear}</span>` : ""}.</dd>
      <dt>Renta media por hogar</dt>
      <dd>Renta neta media de todos los hogares del municipio, a partir de datos tributarios (Atlas de Distribución
        de Renta de los Hogares). ${esc(srcInc?.publisher || "INE")}${incYear ? ` · <span class="v">datos de ${incYear}</span>` : ""}.</dd>
      <dt>Cobertura</dt>
      <dd>${int(covered)} de las ${int(total)} ciudades del mapa: los municipios de 50.000 habitantes o más y las capitales
        de provincia. España: ${pct(n.rent_burden)} (alquiler ${dollars(n.median_rent)}/mes, renta ${money(n.median_income)} por hogar).</dd>
    </dl>
    <p class="adv-note">Es una referencia, no lo que paga cada familia: divide entre la renta de todos los hogares, no solo
      la de quienes alquilan (que suelen ganar menos), y no incluye los alquileres no declarados.</p>`);

  // --- the map --------------------------------------------------------------------------------------------------
  const vals = rows.map(effort).sort((a, b) => a - b);
  const q = (p) => vals[Math.min(vals.length - 1, Math.max(0, Math.round(p * (vals.length - 1))))];
  const domain = [Math.floor(q(0.02) * 100) / 100, Math.ceil(q(0.98) * 100) / 100];
  const colorOf = colorScale({ type: "seq", domain, ramp: RAMPS.heat });
  const lensOk = !!app.lensById?.get("rent");
  if (lensOk) ctx.setLens("rent");
  const mapBody = section(el, {
    title: "En el mapa",
    note: `${lensOk ? "El fondo es la lente <b>Alquiler</b>: el <b>alquiler mensual</b> (€/mes) de cada provincia, no el esfuerzo. No hay una lente de esfuerzo porque la renta por hogar solo existe por municipio, y una media provincial mezclaría ciudades muy distintas. " : ""}Los <b>círculos</b> son las ciudades: su color es el esfuerzo del alquiler y su tamaño, la población. Pasa el ratón por uno para ver sus cifras; haz clic para añadirlo a la comparación.`,
  });
  const popMax = Math.max(...rows.map((r) => r.v.population || 0));
  const bubbles = ctx.bubbles("rent", {
    rMax: R_MAX, minR: 2.5, alpha: 0.78,
    tip: (b) => `<b>${esc(b.row.name)}</b> <span class="sub">${esc(b.row.sub)}</span><br>Esfuerzo <b>${pct(effort(b.row))}</b><br>Alquiler ${dollars(b.row.v.median_rent)}/mes · renta ${money(b.row.v.median_income)} por hogar`,
    onHover: (b) => { table.setHot(b ? b.key : null, false); cmpBars?.setHot(b ? b.key : null); },
    onClick: (b) => add(b.key),
  });
  bubbles.set(rows.map((r) => ({ key: r.key, x: app.w.grid.cx(r.ref.cell), y: app.w.grid.cy(r.ref.cell), value: r.v.population, color: colorOf(effort(r)), row: r })), { vMax: popMax });
  mapBody.insertAdjacentHTML("beforeend", rampLegend({ ramp: RAMPS.heat, domain, fmt: (v) => pct(v, 0), label: "Esfuerzo del alquiler (círculos)" })
    + sizeLegend([100e3, 1e6].filter((v) => v <= popMax), (v) => R_MAX * Math.sqrt(v / popMax), count3, "Área del círculo = habitantes (con el zoom inicial)"));

  // --- comparison -----------------------------------------------------------------------------------------------
  const fromLink = String(ctx.params.comparar || "").split(",").map((s) => s.trim()).filter((k) => byKey.has(k));
  let chosen = [...new Set(fromLink.length ? fromLink : DEFAULT_CITIES.filter((k) => byKey.has(k)))].slice(0, MAX_CITIES);
  const cBody = section(el, { title: "Compara ciudades", note: `Hasta ${MAX_CITIES} ciudades. La línea de cada barra llega a su esfuerzo; la de España está en ${pct(n.rent_burden)}.` });
  const chips = document.createElement("div");
  chips.className = "adv-chips";
  cBody.appendChild(chips);
  const pickHost = document.createElement("div");
  cBody.appendChild(pickHost);
  const picker = cityPicker(pickHost, {
    cities: rows.map((r) => r.ref),
    label: "Añadir una ciudad a la comparación",
    placeholder: "Añadir una ciudad…",
    exclude: () => new Set(chosen),
    onPick: (c) => add(c.id),
  });
  const cmpHost = document.createElement("div");
  cBody.appendChild(cmpHost);
  let cmpBars = null;
  function add(key) {
    if (!byKey.has(key) || chosen.includes(key)) return;
    if (chosen.length >= MAX_CITIES) return;
    chosen = [...chosen, key];
    drawCompare(true);
  }
  function remove(key) {
    chosen = chosen.filter((k) => k !== key);
    drawCompare(true);
  }
  chips.addEventListener("click", (e) => {
    const b = e.target.closest("[data-remove]");
    if (b) remove(b.dataset.remove);
  });
  function drawCompare(changed) {
    const list = chosen.map((k) => byKey.get(k));
    chips.innerHTML = list.map((r) => `<span class="adv-chip">${esc(r.name)}<button type="button" data-remove="${esc(r.key)}" aria-label="Quitar ${esc(r.name)} de la comparación">✕</button></span>`).join("");
    picker.setDisabled(chosen.length >= MAX_CITIES, `Ya comparas ${MAX_CITIES} ciudades: quita alguna`);
    cmpHost.innerHTML = "";
    const sorted = [...list].sort((a, b) => effort(b) - effort(a));
    const nat = { key: "__es", label: "España", sub: `${dollars(n.median_rent)}/mes · ${money(n.median_income)} por hogar`, value: n.rent_burden, text: pct(n.rent_burden), color: "#8fa6bd" };
    const max = Math.max(n.rent_burden || 0, ...sorted.map(effort)) * 1.05;
    cmpBars = sorted.length ? barList(cmpHost, {
      rows: [...sorted.map((r) => ({ key: r.key, label: r.name, sub: `${dollars(r.v.median_rent)}/mes · ${money(r.v.median_income)} por hogar`, value: effort(r), text: pct(effort(r)), color: colorOf(effort(r)), tone: effort(r) > n.rent_burden * 1.03 ? "bad" : effort(r) < n.rent_burden * 0.97 ? "good" : null, row: r })), nat],
      max, ariaLabel: "Esfuerzo del alquiler de las ciudades elegidas",
      onHover: (x) => { link.hover(x?.row ? rowsHighlight(metros, [x.row]) : null); bubbles.setHot(x?.row ? x.key : null); },
      onClick: (x) => x.row && metros.focus(x.row),
    }) : null;
    if (!sorted.length) cmpHost.innerHTML = `<p class="adv-empty">Añade una ciudad para compararla.</p>`;
    else {
      const top = sorted[0];
      cmpHost.insertAdjacentHTML("beforeend", `<p class="adv-note">En <b>${esc(top.name)}</b>, un alquiler mediano (${dollars(top.v.median_rent)} al mes, ${money(top.v.median_rent * 12)} al año) equivale al <b>${pct(effort(top))}</b> de la renta media de un hogar (${money(top.v.median_income)} al año).</p>`);
    }
    link.base(list.length ? rowsHighlight(metros, list) : null);
    if (changed) ctx.setParams?.({ comparar: chosen.join(",") });
  }
  drawCompare(false);

  // --- ranking --------------------------------------------------------------------------------------------------
  const tBody = section(el, { title: "Clasificación", note: `Las ${int(covered)} ciudades, de mayor a menor esfuerzo. Haz clic en una para añadirla a la comparación.` });
  const table = createTable(tBody, {
    caption: "Esfuerzo del alquiler por ciudad", rank: true, maxHeight: 300, rows, search: "Buscar ciudades",
    columns: [
      { key: "name", label: "Ciudad", align: "l", value: (r) => r.name, html: (r) => `${esc(r.name)} <span class="sub">${esc(r.sub)}</span>` },
      { key: "rent", label: "Alquiler / mes", value: (r) => r.v.median_rent, text: (r) => dollars(r.v.median_rent) },
      { key: "inc", label: "Renta hogar", value: (r) => r.v.median_income, text: (r) => money(r.v.median_income), hideBelow: 360 },
      { key: "effort", label: "Esfuerzo", value: effort, html: (r) => `<span class="dot" style="background:${colorOf(effort(r))}"></span>${pct(effort(r))}` },
    ],
    sort: { key: "effort", dir: "desc" },
    onHover: (r) => { link.hover(r ? rowsHighlight(metros, [r]) : null); bubbles.setHot(r ? r.key : null); },
    onClick: (r) => add(r.key),
  });
  ctx.cleanup(() => table.destroy());

  el.insertAdjacentHTML("beforeend", sourcesHtml(data, ["mivau_vivienda", "ine_adrh"], [
    "El alquiler es la mediana de las viviendas alquiladas de cada municipio según las declaraciones de la renta de los caseros (SERPAVI): no incluye los alquileres no declarados.",
    "La renta es la renta neta media de todos los hogares del municipio, no solo la de los hogares que alquilan.",
    "El año del alquiler y el de la renta son los últimos publicados de cada fuente; pueden no coincidir.",
    "La lente Alquiler del mapa es por provincia: la mediana de sus municipios ponderada por viviendas alquiladas.",
  ]));

  return {
    onMapHover(h) {
      const r = h.cell >= 0 ? metros.rowAtCell(h.cell) : null;
      table.setHot(r && byKey.has(r.key) ? r.key : null, false);
    },
    onEscape() {
      return false;
    },
  };
}
