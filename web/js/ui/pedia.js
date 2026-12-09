// The Almanac: what every number means and exactly where it comes from.
import { resolveTables } from "../terrain.js";
import { dec, esc } from "../format.js";
import { parseHex, luminance } from "../color.js";
import { icon, glyph } from "./icon.js";

const COVER_ICON = { forest_deciduous: "l-forest", forest_evergreen: "l-forest", forest_mixed: "l-forest", cropland: "l-farmland", pasture: "l-farmland", urban: "l-developed" };
// Glyph colour that reads on a resource medallion (dark on light faces such as nuclear yellow or silver).
const inkOn = (hex) => {
  try { return /^#[0-9a-f]{6}$/i.test(hex || "") && luminance(parseHex(hex)) > 0.4 ? "#1c1710" : "#f8f0d8"; } catch { return "#f8f0d8"; }
};
const CATEGORY = { energy: "Energía", mineral: "Minerales", agri: "Agricultura" };
// Page keys stay in English (other modules open pages by key); these are the titles shown.
const TITLE = { "About this map": "Acerca de este mapa", Yields: "Rendimientos", States: "Comunidades", Terrain: "Terreno",
  Lenses: "Lentes", Resources: "Recursos", Sources: "Fuentes" };

export function initPedia(data) {
  const modal = document.getElementById("pedia");
  const card = modal.querySelector(".modal-card");
  const nav = document.getElementById("pedia-nav");
  const body = document.getElementById("pedia-body");
  const srcName = (id) => data.sources?.find((s) => s.id === id)?.title || id || "";
  let restoreFocus = null;

  const h2 = (ic, fb, text) => `<h2>${icon(ic, fb, { size: 24 })}<span>${esc(text)}</span></h2>`;

  const pages = {
    "About this map": () => `
      ${h2("pedia", "📖", "Acerca de este mapa")}
      <p>Esta es la España real, dibujada como un juego de estrategia. No hay nada inventado: cada casilla, ciudad y
      número sale de datos públicos, que se citan en <i>Fuentes</i>.</p>
      <h4>Cómo está hecho</h4>
      <p>La Península, Baleares, Ceuta y Melilla se proyectan (cónica equivalente de Albers) y se dividen en
      ${data.world.grid.cols}×${data.world.grid.rows} hexágonos de ${data.world.grid.radius * 2} km de vértice a vértice.
      Cada hexágono pertenece a la comunidad autónoma y la provincia que hay bajo su centro (Eurostat GISCO, NUTS 2024).
      El relieve sale de las altitudes de ETOPO1 y los usos del suelo de CORINE Land Cover 2018.</p>
      <p><b>Canarias</b> se dibuja en un recuadro abajo a la izquierda, como en la mayoría de los mapas de España: con su
      propia proyección, así que su forma y su tamaño son los reales, pero no su posición (está unos 1.000 km más al
      suroeste).</p>
      <p><b>Ciudades</b>: los municipios de 50.000 habitantes o más y todas las capitales de provincia y autonómicas, con su
      población oficial del padrón (INE), dibujados en su núcleo urbano (GeoNames). Su economía es una estimación: la de su
      provincia (Eurostat) multiplicada por su parte de la población provincial.</p>
      <p>SpainCIV es una adaptación a España de
      <a href="https://github.com/pablo-mayrgundter/usaciv" target="_blank" rel="noopener">usaciv</a>, el mapa de Estados Unidos de Pablo Mayrgundter, basado en el original de Andrej
      Karpathy (licencia MIT). Adaptación: <a href="https://github.com/avirgili/spainciv" target="_blank" rel="noopener">Albert Virgili Moreno</a>.</p>
      <h4>Controles</h4>
      <p>Arrastra o usa las flechas / WASD para moverte · rueda, +/– o doble clic para el zoom · clic en una ciudad o una
      comunidad para abrirla · / o ⌘K para buscar · L para cambiar de lente · R para mostrar u ocultar recursos · ? para
      todos los atajos · Esc para cerrar.</p>
      <p>La barra de direcciones siempre guarda un enlace a lo que estás viendo (lente, selección y vista); usa
      <i>Compartir</i> para copiarlo o descargar una imagen.</p>`,
    Yields: () => `
      ${h2("y-production", "⚙️", "Rendimientos")}
      <p>Los rendimientos de Civilization, convertidos en medidas reales. Los basados en empleo cuentan
      <i>trabajadores</i> de cada sector. <b>El oro es el PIB</b>: la producción de un año, en euros corrientes.</p>
      <table>${data.nation.yields.map((y) => `<tr><td class="ic" style="color:${esc(y.color)}">${glyph(y, 26)}</td><td><b style="color:${esc(y.color)}">${esc(y.label)}${y.key === "gold" ? " (PIB)" : ""}</b><br>${esc(y.description)}</td></tr>`).join("")}</table>
      <h4>Una estimación por provincias</h4>
      <p>Eurostat publica el PIB y el empleo por provincia, no por municipio. Cada ciudad recibe los datos de su provincia
      multiplicados por su parte de la población, así que dos ciudades de la misma provincia tienen el mismo PIB por
      persona. Renta, alquiler y paro todavía no están en estos datos.</p>`,
    States: () => `
      ${h2("terrain", "🗺️", "Comunidades")}
      <p>Haz clic en un hexágono sin ciudad para abrir su comunidad autónoma.</p>
      ${data.states ? "" : `<p class="muted">Las estadísticas por comunidad aún no están en estos datos, así que su panel
      muestra el nombre y sus ciudades.</p>`}`,
    Terrain: () => {
      const t = data.w?.tables || resolveTables(data.world.tables);
      const hasCover = Array.isArray(data.world.cover);
      const row = (x) => `<tr><td class="nm">${x.color ? `<span class="swatch" style="background:${esc(x.color)}"></span>` : ""}${
        COVER_ICON[x.key] ? icon(COVER_ICON[x.key], "", { size: 15 }) + " " : ""}<b>${esc(x.name)}</b></td><td>${esc(x.rule || "")}</td></tr>`;
      return `
      ${h2("terrain", "🗺️", "Terreno")}
      <p>Cada hexágono promedia las altitudes de ETOPO1 que caen dentro. El relieve sale de la altitud media y de su
      rugosidad (desviación típica); el sombreado, de la diferencia de altitud con los hexágonos vecinos, iluminados desde el
      noroeste.</p>
      <h4>${icon("l-forest", "🌲", { size: 16 })} Usos del suelo</h4>
      ${hasCover
        ? `<p>El color de cada hexágono es su uso del suelo dominante: el grupo más grande entre los puntos de tierra que caen
           dentro. Los símbolos muestran la mezcla: los árboles crecen con la parte de bosque, y los campos, juncos, matorrales
           y matas de hierba marcan cultivos, humedales, matorral y pastizal.</p>
           <table>${t.cover.filter((x) => x.id > 0).map(row).join("")}</table>`
        : `<p class="muted">Estos datos aún no tienen usos del suelo; la tierra se colorea por altitud.</p>`}
      <h4>Relieve</h4>
      <table>${t.relief.map(row).join("")}</table>
      <h4>${icon("r-hydro", "💧", { size: 16 })} Agua</h4>
      <table>${t.water.filter((x) => x.id > 0).map(row).join("")}</table>
      <h4>Fuera de las fronteras</h4>
      <p class="muted">Los países vecinos (Portugal, Francia, Andorra, Marruecos…) se dibujan bajo una ligera niebla: se
      muestran como contexto, sin datos.</p>`;
    },
    Lenses: () => `
      ${h2("layers", "▤", "Lentes")}
      <p>Las lentes colorean el mapa según una medida${data.lenses.vintage ? ` (${esc(data.lenses.vintage)})` : ""}.
      ${data.lenses.lenses.length ? "" : "Todavía no hay lentes para España: llegarán con los datos por provincia."}</p>
      <p>La leyenda muestra cuántos hexágonos hay en cada valor. Pasa o arrastra sobre ella para ver solo ese rango.</p>
      ${(data.lenses.groups || [{ id: null, name: "" }]).map((g) => {
        const ls = data.lenses.lenses.filter((l) => !g.id || l.group === g.id);
        if (!ls.length) return "";
        return `${g.name ? `<h3 class="grp">${icon(`g-${g.id}`, "", { size: 16 })} ${esc(g.name)}</h3>` : ""}${ls.map((l) => `
          <div class="lens-entry"><div class="le-ic">${glyph(l, 26)}</div><div>
          <h4>${esc(l.name)}</h4><p>${esc(l.description)}<br>
          <i class="le-ramp" style="background:linear-gradient(90deg, ${(l.ramp || []).map(esc).join(",")})"></i>
          <span class="muted">Escala: ${esc(l.scale)}, ${l.domain[0].toLocaleString()}–${l.domain[1].toLocaleString()} ${esc(l.unit)}${
            l.higher_is === "good" ? " · más es mejor" : l.higher_is === "bad" ? " · más es peor" : ""}${l.source ? " · " + esc(srcName(l.source)) : ""}</span></p></div></div>`).join("")}`;
      }).join("")}`,
    Resources: () => {
      const r = data.resources;
      if (!r?.types?.length) return `${h2("resources", "⛏️", "Recursos")}<p class="muted">Estos datos aún no tienen capa de recursos.</p>`;
      const count = new Map();
      for (const it of r.items || []) count.set(it.type, (count.get(it.type) || 0) + 1);
      const cats = [...new Set(r.types.map((t) => t.category || "other"))];
      return `
      ${h2("resources", "⛏️", "Recursos")}
      <p>Los recursos marcan las mayores centrales, minas y yacimientos en las casillas donde están. Solo se muestran los
      importantes: el umbral de cada tipo está en su descripción. El botón <b>Recursos</b> elige qué tipos se ven; pulsa
      <b>R</b> para mostrarlos u ocultarlos todos.</p>
      ${cats.map((c) => `<h4>${esc(CATEGORY[c] || c)}</h4><table class="res-table">
        <tr><th></th><th>Tipo</th><th>Qué cuenta</th><th>Sitios</th></tr>
        ${r.types.filter((t) => (t.category || "other") === c).map((t) => `<tr>
          <td class="ic"><span class="res-ic" style="background:${esc(t.color || "#24384f")};color:${inkOn(t.color)}">${glyph(t, 20)}</span></td>
          <td class="nm"><b>${esc(t.name)}</b>${t.unit ? `<br><span class="muted">valor en ${esc(t.unit)}</span>` : ""}</td>
          <td>${esc(t.description || "")}<br><span class="muted">Fuente: ${esc(srcName(t.source))}</span></td>
          <td class="num">${count.get(t.id) || 0}</td></tr>`).join("")}</table>`).join("")}`;
    },
    Sources: () => `
      ${h2("pedia", "📖", "Fuentes")}
      ${data.sources.map((s) => `
        <h4>${esc(s.title)}</h4>
        <p>${esc(s.description)}<br>
        <span class="muted">${esc(s.publisher)} · ${esc(s.license)}${s.vintage ? " · " + esc(s.vintage) : ""} ·
        <a href="${esc(s.homepage)}" target="_blank" rel="noopener">web</a></span></p>
        <table>${(s.files || []).map((f) => `<tr><td><code>${esc(f.url)}</code></td><td class="muted" style="white-space:nowrap">${esc((f.retrieved || "").slice(0, 10))}<br>${dec((f.bytes || 0) / 1e6, 1)} MB</td></tr>`).join("")}</table>`).join("")}`,
  };

  const show = (name) => {
    if (!pages[name]) name = "About this map";
    body.innerHTML = pages[name]();
    body.scrollTop = 0;
    nav.querySelectorAll("button").forEach((b) => {
      const on = b.dataset.page === name;
      b.classList.toggle("active", on);
      b.setAttribute("aria-current", on ? "page" : "false");
    });
  };
  nav.innerHTML = `<div class="hd">Almanaque</div>` + Object.keys(pages).map((p) => `<button data-page="${esc(p)}">${esc(TITLE[p] || p)}</button>`).join("");
  nav.onclick = (e) => {
    const b = e.target.closest("button[data-page]");
    if (b) show(b.dataset.page);
  };
  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    if (restoreFocus && document.contains(restoreFocus)) restoreFocus.focus();
    restoreFocus = null;
  };
  modal.onclick = (e) => {
    if (e.target === modal || e.target.closest("[data-close]")) close();
  };
  // Keep Tab inside the dialog.
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    const f = [...card.querySelectorAll("button, a[href], [tabindex]:not([tabindex='-1'])")].filter((x) => x.offsetParent);
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  });

  return {
    open(page = "About this map") {
      if (modal.hidden) restoreFocus = document.activeElement;
      show(page);
      modal.hidden = false;
      (nav.querySelector("button.active") || card.querySelector("[data-close]"))?.focus();
    },
    close,
    get isOpen() {
      return !modal.hidden;
    },
  };
}
