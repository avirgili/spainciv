// A small city search box (a combobox with up to 6 suggestions), with the top bar's matching rules.
// Used by the City view's Compare section and the rent exploration to choose cities.
import { esc, popShort } from "../format.js";
import { cityMatcher } from "../app/search.js";

let uid = 0;

/**
 * cityPicker(host, opts) → {input, focus(), setDisabled(on, placeholder?), close()}
 * opts: {cities, onPick(city), exclude() → Set of ids not offered, placeholder, label (accessible name)}
 */
export function cityPicker(host, opts) {
  const find = cityMatcher(opts.cities);
  const id = `cpick-${++uid}`;
  const wrap = document.createElement("div");
  wrap.className = "cpick";
  wrap.innerHTML = `
    <input type="search" class="cpick-in" role="combobox" aria-autocomplete="list" aria-expanded="false"
      aria-controls="${id}" autocomplete="off" spellcheck="false" placeholder="${esc(opts.placeholder || "Buscar una ciudad")}"
      aria-label="${esc(opts.label || opts.placeholder || "Buscar una ciudad")}">
    <div class="cpick-list" id="${id}" role="listbox" hidden></div>`;
  host.appendChild(wrap);
  const input = wrap.querySelector("input");
  const list = wrap.querySelector(".cpick-list");
  const basePlaceholder = input.placeholder;
  let results = [], sel = -1;

  function render() {
    const q = input.value.trim();
    if (!q) return close();
    list.innerHTML = results.length
      ? results.map((c, i) => `<div class="cpick-it${i === sel ? " sel" : ""}" role="option" id="${id}-${i}" aria-selected="${i === sel}" data-i="${i}">
          <b>${esc(c.name)}</b><small>${esc((c.states || []).join("–") || c.full || "")}</small><span>${esc(popShort(c.population))}</span></div>`).join("")
      : `<div class="cpick-empty">Ninguna ciudad del mapa coincide con “${esc(q)}”</div>`;
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
    if (sel >= 0) input.setAttribute("aria-activedescendant", `${id}-${sel}`);
    else input.removeAttribute("aria-activedescendant");
  }
  function close() {
    list.hidden = true;
    list.innerHTML = "";
    results = [];
    sel = -1;
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
  }
  function update() {
    results = find(input.value, { max: 6, exclude: opts.exclude?.() });
    sel = results.length ? 0 : -1;
    render();
  }
  function choose(i) {
    const c = results[i];
    if (!c) return;
    input.value = "";
    close();
    opts.onPick(c);
  }

  input.addEventListener("input", update);
  input.addEventListener("focus", () => input.value.trim() && update());
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!results.length) return;
      sel = (sel + (e.key === "ArrowDown" ? 1 : -1) + results.length) % results.length;
      render();
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (results.length) choose(Math.max(0, sel));
    } else if (e.key === "Escape") {
      // Esc empties the box first; the panel around it closes only on the next Esc.
      if (input.value || !list.hidden) {
        e.preventDefault();
        e.stopPropagation();
        input.value = "";
        close();
      }
    }
  });
  input.addEventListener("blur", () => setTimeout(() => { if (document.activeElement !== input) close(); }, 150));
  list.addEventListener("pointerdown", (e) => e.preventDefault()); // keep the focus in the box
  list.addEventListener("click", (e) => {
    const it = e.target.closest(".cpick-it");
    if (it) choose(+it.dataset.i);
  });

  return {
    input,
    focus() { input.focus(); },
    close,
    setDisabled(on, placeholder) {
      input.disabled = !!on;
      input.placeholder = on && placeholder ? placeholder : basePlaceholder;
      if (on) { input.value = ""; close(); }
    },
  };
}
