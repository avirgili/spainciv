// Keyboard & mouse cheat-sheet.
import { icon } from "../ui/icon.js";

const isMac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || "");
const MOD = isMac ? "⌘" : "Ctrl";

const ROWS = [
  ["Moverse", [
    [["Arrastrar", "←↑→↓", "WASD"], "Desplazar el mapa"],
    [["Rueda", "+", "–"], "Acercar y alejar"],
    [["Doble clic"], "Acercar a un punto"],
    [["Dos dedos"], "Pellizcar para el zoom, arrastrar para moverse (táctil)"],
    [["Minimapa"], "Clic o arrastrar para ir allí"],
  ]],
  ["Explorar", [
    [["Clic en ciudad"], "Abrir la ficha de la ciudad"],
    [["Clic en tierra"], "Abrir esa comunidad"],
    [["/", `${MOD} K`], "Buscar ciudades y comunidades"],
    [["L", "Mayús L"], "Lente siguiente / anterior"],
    [["Leyenda"], "Pasar o arrastrar sobre la escala para ver solo ese rango"],
    [["R"], "Mostrar u ocultar recursos (el botón Recursos elige cuáles)"],
  ]],
  ["Paneles", [
    [["?"], "Esta ayuda"],
    [["Esc"], "Cerrar la ayuda, la búsqueda, el Almanaque y luego el panel"],
  ]],
];

/** opts: {onWelcome()} — adds a button that reopens the welcome screen. */
export function initHelp(opts = {}) {
  const modal = document.getElementById("help");
  if (!modal) return { open() {}, close() {}, get isOpen() { return false; } };
  const card = modal.querySelector(".help-card");
  let restore = null;
  card.innerHTML = `
    <button class="icon-btn help-close" data-close aria-label="Cerrar la ayuda">${icon("close", "✕", { size: 13 })}</button>
    <h2 id="help-title">${icon("help", "?", { size: 22 })}<span>Controles</span></h2>
    ${opts.onWelcome ? `<p class="help-welcome">¿Es tu primera vez? <button type="button" class="wl-btn" data-welcome>Ver la bienvenida</button></p>` : ""}
    <div class="help-cols">${ROWS.map(([title, rows]) => `
      <section><h3>${title}</h3>${rows.map(([keys, what]) => `
        <div class="help-row"><span class="keys">${keys.map((k) => `<kbd>${k}</kbd>`).join("")}</span><span>${what}</span></div>`).join("")}
      </section>`).join("")}</div>
    <p class="help-foot">Cada número sale de datos públicos: abre el <b>Almanaque</b> para ver las fuentes.
      El enlace de la barra de direcciones siempre vuelve a abrir esta misma vista.
      Código fuente: <a href="spainciv-source.zip" download>spainciv-source.zip</a> (MIT; se ejecuta con uv, ver su README).
      SpainCIV es una adaptación a España de <a href="https://github.com/pablo-mayrgundter/usaciv" target="_blank" rel="noopener">usaciv</a> (Pablo Mayrgundter), basado en el original de Andrej Karpathy. Adaptación: <a href="https://github.com/avirgili/spainciv" target="_blank" rel="noopener">Albert Virgili Moreno</a>.</p>`;

  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    if (restore && document.contains(restore)) restore.focus();
    restore = null;
  };
  modal.addEventListener("click", (e) => {
    if (e.target === modal || e.target.closest("[data-close]")) close();
    else if (e.target.closest("[data-welcome]")) { restore = null; close(); opts.onWelcome(); }
  });
  // Keep Tab inside the dialog.
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    const f = [...card.querySelectorAll("button, a[href]")];
    const i = f.indexOf(document.activeElement);
    e.preventDefault();
    f[e.shiftKey ? (i <= 0 ? f.length - 1 : i - 1) : (i === f.length - 1 ? 0 : i + 1)].focus();
  });

  return {
    open() {
      if (!modal.hidden) return;
      restore = document.activeElement;
      modal.hidden = false;
      card.querySelector("[data-close]").focus();
    },
    close,
    toggle() { modal.hidden ? this.open() : close(); },
    get isOpen() { return !modal.hidden; },
  };
}
