// City View "Ciudadanos": the city's people as rows of small figures (citizens.json, INE annual census).
//
//   citizensHtml(m, data) → HTML      the rows (placeholders for the figure canvases)
//   mountCitizens(host, m, data)       paints the figures and wires the hover / focus read-out
//
// Each row: N figures (workforce 20, ages 10, place of work 10 from the file; education and origins 10, rounded here
// with the same largest-remainder method), a caption ("cada figura ≈ 72K ocupados"), a read-out line that a hovered
// or focused figure fills ("1 de cada 7 ocupados de Madrid es directivo o gerente (España: 1 de cada 27)"), and a
// thin bar with Spain's mix for comparison. A row INE did not publish for the city is said so, never drawn as zeros.
import { esc, pct } from "../../format.js";
import { compact } from "./fmt.js";
import { CATEGORY_COLOR, figureCanvas, loadPainter } from "./figures.js";

const ROWS = [
  { id: "workforce", title: "Oficios", sub: "ocupados por ocupación", noun: ["ocupado", "ocupados"], n: null },
  { id: "age", title: "Generaciones", sub: "por edad", noun: ["residente", "residentes"], n: null },
  { id: "commute", title: "Dónde trabajan", sub: "ocupados por lugar de trabajo", noun: ["ocupado", "ocupados"], n: null },
  { id: "education", title: "Estudios", sub: "personas de 15 años o más", noun: ["persona de 15 años o más", "personas de 15 años o más"], n: 10 },
  { id: "nativity", title: "Orígenes", sub: "dónde nacieron los residentes", noun: ["residente", "residentes"], n: 10 },
];

// [singular, plural] verb phrase per category, for "1 de cada 7 ocupados de X es …" / "3 de cada 10 … son …".
const PHRASE = {
  workforce: {
    executive: ["es directivo o gerente", "son directivos o gerentes"],
    scholar: ["es profesional científico o intelectual (medicina, docencia, ingeniería, derecho…)", "son profesionales científicos o intelectuales (medicina, docencia, ingeniería, derecho…)"],
    engineer: ["es técnico o profesional de apoyo", "son técnicos o profesionales de apoyo"],
    clerk: ["trabaja de administrativo o en una oficina", "trabajan de administrativos o en oficinas"],
    service: ["trabaja en hostelería, servicios personales, seguridad o ventas", "trabajan en hostelería, servicios personales, seguridad o ventas"],
    farmer: ["trabaja en el campo, la ganadería o la pesca", "trabajan en el campo, la ganadería o la pesca"],
    builder: ["es artesano u obrero cualificado de la industria o la construcción", "son artesanos u obreros cualificados de la industria o la construcción"],
    maker: ["maneja maquinaria o instalaciones, o monta piezas", "manejan maquinaria o instalaciones, o montan piezas"],
    laborer: ["tiene una ocupación elemental (limpieza, peones, reparto…)", "tienen una ocupación elemental (limpieza, peones, reparto…)"],
  },
  age: {
    child: ["es menor de 16 años", "son menores de 16 años"],
    young: ["tiene de 16 a 34 años", "tienen de 16 a 34 años"],
    midlife: ["tiene de 35 a 54 años", "tienen de 35 a 54 años"],
    senior: ["tiene de 55 a 74 años", "tienen de 55 a 74 años"],
    elder: ["tiene 75 años o más", "tienen 75 años o más"],
  },
  commute: {
    local: ["trabaja en su propio municipio", "trabajan en su propio municipio"],
    province: ["trabaja en otro municipio de su provincia", "trabajan en otro municipio de su provincia"],
    region: ["trabaja en otra provincia de su comunidad", "trabajan en otra provincia de su comunidad"],
    far: ["trabaja en otra comunidad autónoma", "trabajan en otra comunidad autónoma"],
  },
  education: {
    primary: ["no tiene estudios o solo tiene primaria", "no tienen estudios o solo tienen primaria"],
    lower_secondary: ["terminó la ESO y no siguió", "terminaron la ESO y no siguieron"],
    upper_secondary: ["terminó el bachillerato o una FP de grado medio", "terminaron el bachillerato o una FP de grado medio"],
    vocational: ["tiene una FP de grado superior", "tienen una FP de grado superior"],
    university: ["tiene un grado, una diplomatura o una licenciatura", "tienen un grado, una diplomatura o una licenciatura"],
    postgraduate: ["tiene un máster o un doctorado", "tienen un máster o un doctorado"],
  },
  nativity: {
    muni: ["nació en el mismo municipio", "nacieron en el mismo municipio"],
    province: ["nació en otro municipio de la provincia", "nacieron en otro municipio de la provincia"],
    region: ["nació en otra provincia de la comunidad", "nacieron en otra provincia de la comunidad"],
    other_region: ["nació en otra comunidad autónoma", "nacieron en otra comunidad autónoma"],
    abroad: ["nació en el extranjero", "nacieron en el extranjero"],
  },
};

// Short legend labels (the file's labels are long).
const SHORT = {
  workforce: { executive: "Directivos", scholar: "Profesionales", engineer: "Técnicos", clerk: "Oficina", service: "Servicios",
    farmer: "Campo", builder: "Oficios", maker: "Maquinaria", laborer: "Elementales" },
  age: { child: "<16", young: "16–34", midlife: "35–54", senior: "55–74", elder: "75+" },
  commute: { local: "Su municipio", province: "Su provincia", region: "Su comunidad", far: "Otra comunidad" },
  education: { primary: "Primaria o menos", lower_secondary: "ESO", upper_secondary: "Bachillerato o FP media",
    vocational: "FP superior", university: "Universidad", postgraduate: "Máster o doctorado" },
  nativity: { muni: "Este municipio", province: "Su provincia", region: "Su comunidad", other_region: "Otra comunidad",
    abroad: "Extranjero" },
};

/** Largest-remainder rounding of counts into n figures (the pipeline's method, for rows without figures). */
export function largestRemainder(counts, keys, n) {
  const tot = keys.reduce((a, k) => a + (counts[k] || 0), 0);
  if (!(tot > 0)) return null;
  const raw = keys.map((k) => ((counts[k] || 0) / tot) * n);
  const out = raw.map(Math.floor);
  let left = n - out.reduce((a, v) => a + v, 0);
  const order = raw.map((v, j) => [v - Math.floor(v), j]).sort((a, b) => b[0] - a[0] || a[1] - b[1]);
  for (let k = 0; k < left; k++) out[order[k][1]]++;
  return Object.fromEntries(keys.map((k, j) => [k, out[j]]));
}

/** "1 de cada 7", "3 de cada 10", "menos de 1 de cada 1000". */
export function oneIn(share) {
  if (share == null || !Number.isFinite(share)) return null;
  if (share <= 0) return { text: "ninguno de los", plural: false };
  if (share < 0.001) return { text: "menos de 1 de cada 1000", plural: false };
  if (share >= 0.3) {
    const k = Math.round(share * 10);
    return k >= 10 ? { text: "casi todos los", plural: true } : { text: `${k} de cada 10`, plural: k !== 1 };
  }
  const n = Math.round(1 / share);
  return { text: `1 de cada ${n}`, plural: false };
}

function sentence(rowId, key, share, natShare, cityName, noun) {
  const a = oneIn(share);
  if (!a) return "";
  const ph = PHRASE[rowId]?.[key] || ["está en este grupo", "están en este grupo"];
  const es = oneIn(natShare);
  const lead = a.text.charAt(0).toUpperCase() + a.text.slice(1);
  return `${lead} ${noun[1]} de ${cityName} ${a.plural ? ph[1] : ph[0]}${es ? ` (España: ${es.text.replace(/ los$/, "")})` : ""}`;
}

function rowModel(rowDef, row, nat, groups, figuresN) {
  const keys = (groups[rowDef.id] || []).map((g) => g.key);
  const n = figuresN[rowDef.id] ?? rowDef.n ?? 10;
  const figs = row.figures || largestRemainder(row.counts || {}, keys, n);
  const natFigs = nat?.figures || (nat ? largestRemainder(nat.counts || {}, keys, n) : null);
  return { keys, n, figs, natFigs };
}

// Specialists by row/key from the file (ratios from unrounded shares).
function specMap(city) {
  const m = new Map();
  for (const s of city?.specialists || []) m.set(`${s.row}|${s.key}`, s);
  return m;
}

/** The Citizens rows. data = citizens.json (or null / undefined while loading). */
export function citizensHtml(m, data) {
  const c = m.city;
  if (data === undefined) return `<p class="muted cv-note">Cargando la población…</p>`;
  if (!data || !data.cities) return `<p class="muted cv-note">La composición de la población aún no está disponible para España.</p>`;
  const row0 = data.cities[c.id];
  if (!row0) {
    return `<p class="muted cv-note">El INE no publica las tablas de población del censo para ${esc(c.name)}, así que aquí no hay figuras.</p>`;
  }
  const nat = data.national || {};
  const groups = data.groups || {};
  const specs = specMap(row0);
  const label = Object.fromEntries(Object.entries(groups).map(([r, gs]) => [r, Object.fromEntries(gs.map((g) => [g.key, g.label]))]));

  // Headline: university degrees, born abroad, working in their own town, and the "great person" call-out (the
  // strongest specialist).
  const med = row0.age?.median, esMed = nat.age?.median;
  const uni = row0.education?.university_plus, esUni = nat.education?.university_plus;
  const fb = row0.nativity?.foreign_born, esFb = nat.nativity?.foreign_born;
  const loc = row0.commute?.local, esLoc = nat.commute?.local;
  const chip = (v, es, fmt, lbl, tip) => (v == null ? "" : `<div class="cv-cz-chip" title="${esc(tip)}"><b>${fmt(v)}</b><span>${esc(lbl)}</span>${es != null ? `<small>España ${fmt(es)}</small>` : ""}</div>`);
  const top = (row0.specialists || []).find((s) => s.ratio >= (data.rule?.specialist_high ?? 1.5));
  const topRow = ROWS.find((r) => r.id === top?.row);
  const great = top && topRow ? `<div class="cv-great" style="--fc:${esc(CATEGORY_COLOR[top.row]?.[top.key] || "#c9a45c")}">
      <span class="cv-great-fig" data-great="${esc(top.row)}|${esc(top.key)}" aria-hidden="true"></span>
      <div><small>Ciudadanos destacados</small><b>${esc(label[top.row]?.[top.key] || top.key)}</b>
      <span>${pct(top.share, 1)} aquí frente al ${pct(top.national, 1)} en España (${esc(topRow.title.toLowerCase())}): ${top.ratio.toFixed(1)}× el peso nacional.</span></div></div>` : "";

  const rows = ROWS.map((rd) => {
    const row = row0[rd.id];
    const head = `<div class="cv-cz-h"><b>${esc(rd.title)}</b><span>${esc(rd.sub)}</span></div>`;
    if (!row) {
      return `<div class="cv-cz-row missing" data-row="${rd.id}">${head}
        <p class="muted cv-note">El INE no publica esta tabla para ${esc(c.name)}${rd.id === "commute" ? " (solo la da para las capitales de provincia y las principales ciudades)" : ""}, así que esta fila queda fuera.</p></div>`;
    }
    const { keys, n, figs, natFigs } = rowModel(rd, row, nat[rd.id], groups, data.figures || {});
    if (!figs) return `<div class="cv-cz-row missing" data-row="${rd.id}">${head}<p class="muted cv-note">Sin datos para esta fila.</p></div>`;
    const per = row.total / n;
    const cells = [];
    for (const k of keys) {
      for (let j = 0; j < (figs[k] || 0); j++) {
        const sp = specs.get(`${rd.id}|${k}`);
        const mark = sp ? (sp.ratio >= 1 ? "up" : "down") : "";
        // One tab stop per category (its first figure), not one per figure.
        cells.push(`<span class="cv-fig${mark ? ` ${mark}` : ""}" tabindex="${j ? -1 : 0}" role="img" data-k="${esc(k)}" aria-label="${esc(label[rd.id]?.[k] || k)}"></span>`);
      }
    }
    // Legend: every category, with its share, Spain's share and a chevron for specialists. Categories that
    // round to no figure are still listed (greyed), so nothing silently disappears.
    const legend = keys.map((k) => {
      const sh = row.shares?.[k], us = nat[rd.id]?.shares?.[k];
      const sp = specs.get(`${rd.id}|${k}`);
      const chev = sp ? `<em class="${sp.ratio >= 1 ? "up" : "down"}" title="${sp.ratio.toFixed(1)}× el peso en España">${sp.ratio >= 1 ? "▲" : "▼"}</em>` : "";
      return `<span class="cv-cz-k${figs[k] ? "" : " zero"}" data-k="${esc(k)}" title="${esc(label[rd.id]?.[k] || k)}: ${sh != null ? pct(sh, 1) : "–"}${us != null ? ` (España ${pct(us, 1)})` : ""}${figs[k] ? "" : ". No llega a una figura."}"><i style="background:${esc(CATEGORY_COLOR[rd.id]?.[k] || "#888")}"></i>${esc(SHORT[rd.id]?.[k] || k)} <small>${sh != null ? pct(sh, 0) : "–"}</small>${chev}</span>`;
    }).join("");
    // Spain's comparison bar (shares), aligned with the figures' order.
    const usBar = nat[rd.id]?.shares ? `<div class="cv-cz-us" title="Reparto de España, en el mismo orden"><span>ES</span><div>${keys.map((k) => {
      const s = nat[rd.id].shares[k] || 0;
      return s > 0 ? `<i style="flex:${s};background:${esc(CATEGORY_COLOR[rd.id]?.[k] || "#888")}" title="${esc(SHORT[rd.id]?.[k] || k)}: ${pct(s, 1)} en España"></i>` : "";
    }).join("")}</div></div>` : "";
    const yr = data.years?.[rd.id];
    const cap = `Cada figura ≈ ${compact(per)} ${rd.noun[1]} · ${compact(row.total)} en total${yr ? ` · ${yr}` : ""}${rd.n && !row.figures ? " · redondeado aquí" : ""}`;
    const extra = rd.id === "age" && med != null ? ` · edad mediana ${med.toFixed(1)}${esMed != null ? ` (España ${esMed.toFixed(1)})` : ""}` : "";
    return `<div class="cv-cz-row" data-row="${rd.id}" style="--n:${n}">${head}
      <div class="cv-figs" role="group" aria-label="${esc(rd.title)}: ${keys.filter((k) => figs[k]).map((k) => `${figs[k]} de ${n} ${SHORT[rd.id]?.[k] || k}`).join(", ")}">${cells.join("")}</div>
      ${usBar}
      <div class="cv-cz-out" aria-live="polite" data-default="${esc(cap + extra)}">${esc(cap + extra)}</div>
      <div class="cv-cz-legend">${legend}</div>
    </div>`;
  }).join("");

  const unreliable = row0.reliable === false
    ? `<p class="cv-warn">Cifras poco fiables aquí: léelas como aproximadas.</p>` : "";
  return `
    <div class="cv-cz-top">
      ${chip(uni, esUni, (v) => pct(v, 0), "con estudios universitarios", "Personas de 15 años o más con un grado, diplomatura, licenciatura, máster o doctorado (INE, censo)")}
      ${chip(fb, esFb, (v) => pct(v, 0), "nacidos en el extranjero", "Residentes nacidos en otro país (INE, censo)")}
      ${chip(loc, esLoc, (v) => pct(v, 0), "trabajan en su municipio", "Ocupados que trabajan en el mismo municipio en el que viven (INE, censo)")}
    </div>
    ${great}
    ${unreliable}
    <div class="cv-cz${row0.reliable === false ? " unreliable" : ""}">${rows}</div>
    <p class="cv-note">${esc(data.vintage || "INE, censo")}. Las figuras se redondean (método del mayor resto) para que cada fila sume exacto; pasa el ratón o toca una figura para ver su peso. ▲▼ = al menos 1,5× o como mucho 0,67× el peso en España. «Dónde trabajan» cuenta ocupados, no a todos los residentes; los casos sin dato («No consta») quedan fuera.</p>`;
}

/** Paint the figure canvases and wire the read-outs. */
export function mountCitizens(host, m, data) {
  if (!host || !data?.cities?.[m.city.id]) return;
  const row0 = data.cities[m.city.id];
  const nat = data.national || {};
  const dpr = Math.min(3, Math.max(1, Math.round((devicePixelRatio || 1) * 2) / 2));
  const paintAll = () => {
    host.querySelectorAll(".cv-cz-row[data-row]").forEach((rowEl) => {
      const rid = rowEl.dataset.row;
      rowEl.querySelectorAll(".cv-fig").forEach((el) => {
        const src = figureCanvas(rid, el.dataset.k, 36, dpr);
        const cv = document.createElement("canvas");
        cv.width = src.width;
        cv.height = src.height;
        cv.getContext("2d").drawImage(src, 0, 0);
        el.replaceChildren(cv);
      });
    });
    const g = host.querySelector("[data-great]");
    if (g) {
      const [rid, k] = g.dataset.great.split("|");
      const src = figureCanvas(rid, k, 36, dpr);
      const cv = document.createElement("canvas");
      cv.width = src.width;
      cv.height = src.height;
      cv.getContext("2d").drawImage(src, 0, 0);
      g.replaceChildren(cv);
    }
  };
  paintAll();
  // Once the citizen painter (render/art/people.js) loads, repaint the figures.
  loadPainter().then(() => { if (host.isConnected) paintAll(); });

  host.querySelectorAll(".cv-cz-row[data-row]").forEach((rowEl) => {
    const rid = rowEl.dataset.row;
    const rd = ROWS.find((r) => r.id === rid);
    const row = row0[rid];
    const out = rowEl.querySelector(".cv-cz-out");
    if (!row || !out) return;
    const show = (k) => {
      rowEl.querySelectorAll("[data-k]").forEach((el) => el.classList.toggle("lit", el.dataset.k === k));
      rowEl.classList.toggle("focus", !!k);
      if (!k) {
        out.textContent = out.dataset.default;
        out.classList.remove("on");
        return;
      }
      const sh = row.shares?.[k], us = nat[rid]?.shares?.[k];
      out.innerHTML = `${esc(sentence(rid, k, sh, us, m.city.name, rd.noun))}<small>${sh != null ? pct(sh, 1) : "–"} aquí${us != null ? ` · ${pct(us, 1)} en España` : ""}${row.counts?.[k] != null ? ` · ≈${compact(row.counts[k])} personas` : ""}</small>`;
      out.classList.add("on");
    };
    let pinned = null;
    rowEl.addEventListener("pointerover", (e) => {
      const el = e.target.closest("[data-k]");
      if (el && rowEl.contains(el)) show(el.dataset.k);
    });
    rowEl.addEventListener("pointerleave", () => show(pinned));
    rowEl.addEventListener("focusin", (e) => {
      const el = e.target.closest("[data-k]");
      if (el) show(el.dataset.k);
    });
    rowEl.addEventListener("focusout", () => show(pinned));
    // A tap pins the category (phones have no hover); another tap on it lets go.
    rowEl.addEventListener("click", (e) => {
      const el = e.target.closest("[data-k]");
      if (!el) return;
      pinned = pinned === el.dataset.k ? null : el.dataset.k;
      show(pinned);
    });
  });
}
