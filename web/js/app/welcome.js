// Welcome screen: what SpainCIV is, what it is for and how to use it, with a guided exploration to start from.
// Shown once on a first visit opened without a shared view in the link; reopened from the help (?).
import { icon } from "../ui/icon.js";
import { esc } from "../format.js";

const SEEN_KEY = "spainciv.welcome.v1";

const STEPS = [
  ["pop", "Muévete", "Arrastra el mapa y usa la rueda del ratón (o pellizca, en el móvil) para acercarte."],
  ["terrain", "Abre una ficha", "Toca una ciudad o una comunidad para ver sus cifras y compararla con otras."],
  ["layers", "Cambia de lente", "Los botones de abajo colorean el mapa por renta, paro, alquiler, densidad…"],
  ["g-people", "Pregunta a los asesores", "El botón Asesores abre paneles con gráficos y clasificaciones sobre cada tema."],
  ["share", "Comparte lo que ves", "La dirección de la página abre siempre la misma vista: cópiala o usa Compartir."],
];

const seen = () => { try { return localStorage.getItem(SEEN_KEY) === "1"; } catch { return false; } };
const markSeen = () => { try { localStorage.setItem(SEEN_KEY, "1"); } catch { /* private mode: it shows again next time */ } };

/**
 * opts: {tour: {title, sub, open()} | null (the guided exploration, left out when it is not available), onHelp()}
 * Returns {open(), close(), maybeShow(hasSharedView), isOpen}.
 */
export function initWelcome(opts = {}) {
  const modal = document.getElementById("welcome");
  if (!modal) return { open() {}, close() {}, maybeShow() {}, get isOpen() { return false; } };
  const card = modal.querySelector(".welcome-card");
  let restore = null;
  const tour = opts.tour;
  card.innerHTML = `
    <button class="icon-btn help-close" data-close aria-label="Cerrar la bienvenida">${icon("close", "✕", { size: 13 })}</button>
    <h2 id="welcome-title">Te damos la bienvenida a SpainCIV</h2>
    <p class="wl-lead">La España real dibujada como el mapa de un juego de estrategia. Cada hexágono, ciudad y cifra sale
      de datos públicos: INE, Eurostat, Ministerio de Vivienda, IGN y otros.</p>
    <p class="wl-what"><b>Para qué sirve:</b> para explorar cómo es el país y comparar lugares: dónde vive la gente, cuánto se
      gana, lo que cuesta la vivienda o de dónde sale la energía.</p>
    <h3>Cómo se usa</h3>
    <ol class="wl-steps">${STEPS.map(([ic, t, d]) => `<li><span class="wl-ic">${icon(ic, "•", { size: 16 })}</span><span><b>${esc(t)}.</b> ${esc(d)}</span></li>`).join("")}</ol>
    ${tour ? `<h3>Empieza con una exploración guiada</h3>
    <button type="button" class="wl-tour" data-tour><b>${esc(tour.title)}</b><span>${esc(tour.sub || "")}</span><i aria-hidden="true">›</i></button>` : ""}
    <div class="wl-actions">
      <button type="button" class="wl-btn primary" data-close>Explorar el mapa</button>
      <button type="button" class="wl-btn" data-help>Ver los controles</button>
    </div>
    <p class="help-foot">Puedes volver a esta bienvenida desde la ayuda (botón ? o tecla ?).</p>`;

  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    markSeen();
    if (restore && document.contains(restore)) restore.focus();
    restore = null;
  };
  const open = () => {
    if (!modal.hidden) return;
    restore = document.activeElement;
    modal.hidden = false;
    // Focus the main button without scrolling to it: on a phone the card opens at its title.
    card.querySelector(".wl-btn.primary").focus({ preventScroll: true });
    card.scrollTop = 0;
  };
  modal.addEventListener("click", (e) => {
    if (e.target === modal || e.target.closest("[data-close]")) return close();
    if (e.target.closest("[data-tour]")) { restore = null; close(); tour?.open(); return; }
    if (e.target.closest("[data-help]")) { restore = null; close(); opts.onHelp?.(); }
  });
  // Keep Tab inside the dialog.
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    const f = [...card.querySelectorAll("button, a[href]")].filter((x) => !x.disabled);
    if (!f.length) return;
    const i = f.indexOf(document.activeElement);
    const next = e.shiftKey ? (i <= 0 ? f.length - 1 : i - 1) : (i === f.length - 1 ? 0 : i + 1);
    e.preventDefault();
    f[next].focus();
  });

  return {
    open,
    close,
    /** First visit, and the link does not already open a view someone shared: show it. */
    maybeShow(hasSharedView) {
      if (!seen() && !hasSharedView) open();
    },
    get isOpen() { return !modal.hidden; },
  };
}
