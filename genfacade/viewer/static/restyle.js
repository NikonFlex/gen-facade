// @ts-check
/** @typedef {import("/static/gen/openapi").components["schemas"]} Schemas */
// Панель «Переодеть дом» (gf#527): стиль, палитра OKLCH, переплёт, дверь, ставни, наличники.
// Меняем только параметры дома и выведенные элементы — координаты проёмов не трогаются; лист и
// дом объёмом приходят в ответе того же render/, что и на выходе, и подменяются на месте.

import { refusedFrom } from "/static/refusal.js";

const $el = (tag, className = "", text = "") => {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
};

async function sheetJson(url) {
  const res = await fetch(url);
  if (!res.ok) throw await refusedFrom(res);
  return res.json();
}

function option(value, title) {
  return { value: value ?? "", title };
}

function select(label, choices, value, onPick) {
  const box = $el("label", "restyle-field");
  box.append($el("span", "restyle-label", label));
  const pick = $el("select", "select");
  for (const choice of choices) {
    const item = $el("option", "", choice.title);
    item.value = choice.value;
    pick.append(item);
  }
  pick.value = value ?? "";
  pick.addEventListener("change", () => onPick(pick.value));
  box.append(pick);
  return { box, pick };
}

function paletteBox() {
  const box = $el("div", "restyle-palette");
  box.setAttribute("aria-live", "polite");
  return box;
}

function paint(box, palette, labels) {
  box.replaceChildren(...palette.map(({ role, color }) => {
    const item = $el("span", "restyle-swatch");
    item.title = `${labels.role?.[role] ?? role}: ${color}`;
    const dot = $el("span", "swatch");
    dot.style.background = color;
    item.append(dot);
    return item;
  }));
}

function original(sheet) {
  return {
    style: sheet.spec.style,
    palette_seed: 0,
    window_grid: "",
    door: sheet.spec.trim.door,
    shutters: sheet.spec.trim.shutters,
    casing: sheet.spec.trim.casing,
  };
}

export async function mountRestyle(host, { api, runId, sheetUrl, labels, onUpdate, onReset, saved }) {
  /** @type {[Schemas["RestyleOptions"], {spec: Schemas["HouseSpec"]}]} */
  const [options, sheet] = await Promise.all([api("/api/restyle/options"), sheetJson(sheetUrl)]);
  // Панель вернулась с другой вкладки — показывает то же «переодетое» состояние (gf#527).
  const state = { ...original(sheet), ...(saved?.input ?? {}) };
  if (!options.styles.some((s) => s.value === state.style)) {
    state.style = options.styles[0]?.value ?? "";
  }
  host.replaceChildren();

  const details = $el("details", "restyle-box");
  details.open = true;
  const summary = $el("summary", "restyle-summary");
  const shown = saved?.result ? `гармония ${Number(saved.result.harmony_score).toFixed(2)}` : "гармония —";
  const score = $el("span", "chip restyle-score", shown);
  summary.append($el("span", "restyle-title", "Переодеть дом"), score);
  details.append(summary);

  const body = $el("div", "restyle-body");
  const controls = $el("div", "restyle-controls");
  const swatches = paletteBox();
  const start = sheet.spec.materials.filter((m) => m.color)
    .map((m) => ({ role: m.id, color: m.color }));
  paint(swatches, saved?.result?.palette ?? start, labels);
  const error = $el("span", "restyle-error");
  error.hidden = true;

  let sequence = 0;
  async function update() {
    const mine = ++sequence;
    error.hidden = true;
    const body = {
      style: state.style || null,
      palette_seed: state.palette_seed,
      window_grid: state.window_grid || null,
      door: state.door || null,
      shutters: state.shutters || null,
      casing: state.casing || null,
    };
    try {
      /** @type {Schemas["RestyleResponse"]} */
      const result = await api(`/api/runs/${encodeURIComponent(runId)}/restyle`, body);
      if (mine !== sequence) return;
      score.textContent = `гармония ${Number(result.harmony_score).toFixed(2)}`;
      paint(swatches, result.palette ?? [], labels);
      onUpdate(result, { ...state });
    } catch (err) {
      if (mine === sequence) {
        error.textContent = err.message;
        error.hidden = false;
      }
    }
  }

  const stylePick = select("Стиль", options.styles, state.style, (value) => {
    state.style = value;
    update();
  });
  const gridPick = select("Переплёт окон", [option("", "по стилю"), ...options.window_grid],
    state.window_grid, (value) => {
      state.window_grid = value;
      update();
    });
  const doorPick = select("Дверь", options.door, state.door, (value) => {
    state.door = value;
    update();
  });
  const shutterPick = select("Ставни", options.shutters, state.shutters, (value) => {
    state.shutters = value;
    update();
  });
  const casingPick = select("Наличники", options.casing, state.casing, (value) => {
    state.casing = value;
    update();
  });
  controls.append(stylePick.box, gridPick.box, doorPick.box, shutterPick.box, casingPick.box);

  const palette = $el("div", "restyle-row");
  const fresh = $el("button", "btn", "Новая палитра OKLCH");
  fresh.type = "button";
  fresh.addEventListener("click", () => {
    state.palette_seed += 1;
    update();
  });
  palette.append(swatches, fresh);

  const footer = $el("div", "restyle-row");
  const reset = $el("button", "btn ghost", "Сбросить");
  reset.type = "button";
  reset.addEventListener("click", () => {
    Object.assign(state, original(sheet));
    stylePick.pick.value = state.style;
    gridPick.pick.value = state.window_grid;
    doorPick.pick.value = state.door;
    shutterPick.pick.value = state.shutters;
    casingPick.pick.value = state.casing;
    score.textContent = "гармония —";
    onReset();
  });
  footer.append(reset, error);

  body.append(controls, palette, footer);
  details.append(body);
  host.append(details);
  return { state, update };
}
