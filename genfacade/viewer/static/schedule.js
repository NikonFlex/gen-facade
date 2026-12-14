// @ts-check
/** @typedef {import("/static/gen/openapi").components["schemas"]} Schemas */
// Вкладка «Ведомость» прогона (gf#528): ведомость проёмов (ОК/Д/В), ведомость отделки
// по материалам и WWR по сторонам света. Числа, марки и подписи ролей считает сервер
// (GET /api/runs/<id>/schedule): страница своих списков классов, видов и ролей не держит.

import { el } from "/static/dom.js";

const NUMBER = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 2 });
const PERCENT = new Intl.NumberFormat("ru-RU", { style: "percent", maximumFractionDigits: 1 });

/** @param {Schemas["FacadeSchedule"]} schedule */
export function scheduleView(schedule, { csvUrl, labels }) {
  const grid = el("div", { className: "schedule-grid" });
  grid.append(finishesPanel(schedule.finishes, labels), wwrPanel(schedule));
  const view = el("div", { className: "schedule" });
  view.append(head(csvUrl), openingsPanel(schedule.openings, labels), grid);
  return view;
}

function head(csvUrl) {
  const title = el("div");
  title.append(
    el("h2", {}, "Ведомость фасадов"),
    el("p", { className: "hint-line" },
      "площади — по векторному листу прогона, ведомости по ГОСТ 21.501 форма 9"));
  const save = el("a", { className: "btn", href: csvUrl, download: "schedule.csv" }, "Скачать CSV");
  save.title = "Ведомости проёмов, отделки и WWR файлом для Excel";
  const box = el("div", { className: "schedule-head" });
  box.append(title, save);
  return box;
}

function panel(title, note) {
  const head = el("div", { className: "panel-head" });
  head.append(el("h2", {}, title), el("span", { className: "chip" }, note));
  const box = el("section", { className: "panel schedule-panel" });
  box.append(head);
  return box;
}

// Таблица: заголовки и ячейки — пары [значение, число ли]; узлом приходит свотч отделки.
function table(headers, rows) {
  const thead = el("thead");
  const head = el("tr");
  for (const [label, numeric] of headers) {
    head.append(el("th", numeric ? { className: "num" } : {}, label));
  }
  thead.append(head);
  const body = el("tbody");
  for (const cells of rows) body.append(row(cells));
  const node = el("table", { className: "table" });
  node.append(thead, body);
  return node;
}

function row(cells) {
  const tr = el("tr");
  for (const [value, numeric] of cells) {
    const td = el("td", numeric ? { className: "num" } : {});
    if (value instanceof Node) td.append(value);
    else td.textContent = value;
    tr.append(td);
  }
  return tr;
}

export function formatVariant(variant, labels) {
  if (!variant) return "—";
  const [head, ...rest] = String(variant).split(" ");
  const translated = labels?.variant?.[head] ?? labels?.door?.[head] ?? head;
  if (!rest.length) return translated;
  const tail = rest.map((part) => labels?.window_grid?.[part] ?? part);
  return `${translated} ${tail.join(" ")}`;
}

/** @param {Schemas["OpeningRow"][]} rows */
function openingsPanel(rows, labels) {
  const headers = [["Марка", false], ["Класс", false], ["Ширина × высота, мм", true],
    ["Вид и переплёт", false], ["1 шт., м²", true], ["Кол-во", true], ["Площадь, м²", true]];
  const data = rows.map((r) => [
    [r.mark, false], [labels.cls[r.cls] ?? r.cls, false], [`${r.width_mm} × ${r.height_mm}`, true],
    [formatVariant(r.variant, labels), false], [NUMBER.format(r.area_m2), true], [String(r.count), true],
    [NUMBER.format(r.total_area_m2), true],
  ]);
  const box = panel("Ведомость проёмов", `типоразмеров: ${rows.length}`);
  box.append(table(headers, data));
  return box;
}

/** @param {Schemas["FinishRow"][]} rows */
function finishesPanel(rows, labels) {
  const headers = [["Отделка", false], ["Вид материала", false], ["Площадь, м²", true]];
  const data = rows.map((r) => finishRow(r, labels));
  const box = panel("Ведомость отделки фасадов", "без площади проёмов");
  box.append(table(headers, data));
  return box;
}

/** @param {Schemas["FinishRow"]} finish */
function finishRow(finish, labels) {
  const swatch = el("span", { className: "swatch" });
  swatch.style.background = finish.color;
  const name = el("span", { className: "finish-name" });
  name.append(swatch, el("span", {}, finish.label));
  return [[name, false], [labels.kind[finish.kind] ?? finish.kind, false],
    [NUMBER.format(finish.area_m2), true]];
}

/** @param {Schemas["FacadeSchedule"]} schedule */
function wwrPanel(schedule) {
  const headers = [["Сторона", false], ["Стены, м²", true], ["Стекло, м²", true], ["WWR", true]];
  const rows = schedule.wwr_by_side.map((side) => [
    [side.direction, false],
    [NUMBER.format(side.wall_area_m2), true],
    [NUMBER.format(side.glass_area_m2), true],
    [PERCENT.format(side.wwr), true],
  ]);
  rows.push([
    [el("strong", {}, "Итого по дому"), false],
    [el("strong", {}, NUMBER.format(schedule.total_wall_area_m2)), true],
    [el("strong", {}, NUMBER.format(schedule.total_glass_area_m2)), true],
    [el("strong", {}, PERCENT.format(schedule.total_wwr)), true],
  ]);
  const box = panel("Коэффициент остекления (WWR)", "окна / стены");
  box.append(table(headers, rows));
  return box;
}
