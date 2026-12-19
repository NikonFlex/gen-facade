// @ts-check
import { el, buildSimpleTable, fmtNum, labCard, pillsGroup, statusTag } from "./metrics.js";

const labels = {
  reference: "Эталон",
  "gpt-free-nosnap": "GPT · без ограничений",
  "gpt-free-snap": "GPT · привязка",
  "gpt-guard-nosnap": "GPT · Страж",
  "gpt-guard-snap": "GPT · Страж + привязка",
  "gpt-guard-retry": "GPT · весь метод",
  "codex-raw1": "Codex · исходный ответ",
  "codex-snap1": "Codex · привязка",
  "codex-retry": "Codex · повторы",
  "codex-feedback": "Codex · с диагностикой",
  "gemini-raw1": "Gemini · исходный ответ",
  "gemini-snap1": "Gemini · привязка",
  "gemini-retry": "Gemini · повторы",
  "gemini-feedback": "Gemini · с диагностикой",
};
const finalists = ["gpt-guard-retry", "codex-feedback", "gemini-feedback"];
const metrics = [
  ["fb_pass_rate", "Прошли проверку"], ["windows_f1_loose", "F1 окон"], ["upper_f1_loose", "F1 верхних этажей"],
];
const block = (cls, ...nodes) => el("div", { className: "fa-" + cls }, ...nodes);
const note = text => el("div", { className: "fa-note" }, text);
const fold = (label, ...nodes) => el("details", {}, el("summary", {}, label), ...nodes);
const num = (x, digits = 3) => fmtNum(x, digits).replace(".", ",");
const interval = a => a ? num(a[1]) + " … " + num(a[2]) : "—";

async function read(name, signal) {
  const res = await fetch("/static/lab/frontier/" + name, { signal });
  if (!res.ok) throw new Error(name + " · " + res.status);
  if (!name.endsWith(".bin")) return res.json();
  return new Response(res.body.pipeThrough(new DecompressionStream("gzip"))).json();
}

function chart(result, key, title, size) {
  const values = finalists.map(id => result.methods[id][key][0]);
  return labCard(title, "↑", ...finalists.map((id, i) => {
    const row = result.methods[id];
    const label = key === "fb_pass_rate" ? row.fb_pass + " / " + size : num(values[i]);
    return block("bar" + (values[i] === Math.max(...values) ? " fa-best" : ""),
      el("span", {}, labels[id].split(" ·")[0]),
      el("meter", { min: 0, max: 1, value: values[i], "aria-label": labels[id] + " · " + title }),
      el("strong", { title: "95% ДИ " + interval(row[key]) }, label));
  }));
}

function tables(result) {
  const rows = Object.entries(result.methods);
  const cell = a => el("span", { title: "95% ДИ " + interval(a) }, num(a?.[0]));
  const scores = rows.map(([id, r]) => [labels[id], r.issued, r.fb_pass, cell(r.windows_f1_loose),
    cell(r.upper_f1_loose), cell(r.doors_f1_loose), cell(r.c2st_17), num(r.fid_openings?.[0], 1),
    num(r.kid_openings?.[0], 5), num(r.diversity)]);
  const failures = rows.map(([id, r]) => [labels[id], r.failure_causes.refused || 0,
    Object.entries(r.failure_causes).filter(([k]) => k !== "refused").map(([k, n]) => k + " × " + n).join(" · ") || "—"]);
  return block("tables",
    note("F1 при IoU ≥ 0,5 учитывает пропуски на всей выборке. Реализм и разнообразие рассчитаны по выданным листам. Состав домов различается."),
    buildSimpleTable(["Метод", "Выдано", "PASS", "Окна", "Верх", "Двери", "c2st 17", "FID", "KID", "Разнообр."], scores),
    fold("95% интервалы по домам", buildSimpleTable(["Метод", "Доля PASS", "Окна", "Верх", "Двери", "c2st 17"],
      rows.map(([id, r]) => [labels[id], ...metrics.map(([k]) => interval(r[k])), interval(r.doors_f1_loose), interval(r.c2st_17)]))),
    fold("Причины потерь", note("В отсутствие листа входят ошибки схемы. У одного листа может быть несколько нарушений."),
      buildSimpleTable(["Метод", "Нет листа", "Проверки FacadeBench"], failures, 3)));
}

function comparisons(result) {
  const pairs = Object.entries(result.paired).map(([id, pair]) => {
    const [win, upper] = pair.scores["gpt-guard-retry"];
    const [otherWin, otherUpper] = pair.scores[id];
    return [labels[id], pair.delta, pair.bounds.join(" … "), pair.both.length,
      num(win) + " / " + num(otherWin), num(upper) + " / " + num(otherUpper)];
  });
  const losses = Object.entries(result.breakdown).map(([id, stats]) =>
    [labels[id], stats.upper_hits, stats.refused, stats.palette, stats.zones_only]);
  return labCard("На одних и тех же домах", "GPT / LLM",
    note("Разница PASS в домах равна результату GPT минус результат LLM по всей выборке. F1 сравниваем только там, где прошли обе модели."),
    buildSimpleTable(["Соперник GPT", "Разница PASS", "95% ДИ", "Обе прошли", "F1 окон", "F1 верха"], pairs),
    note("Отдельно показаны явные отказы, ошибки палитры и дома, где провалилась только проверка геометрии зон."),
    buildSimpleTable(["Модель", "Найдено окон наверху", "Отказы", "Палитра", "Только зоны"], losses));
}

function feedback(result) {
  return buildSimpleTable(["Модель", "PASS с повторами", "PASS с диагностикой", "Разница, п. п.", "95% ДИ, п. п."],
    ["codex", "gemini"].map(id => {
      const r = result.feedback_vs_retry_754[id];
      const [d, lo, hi] = r.delta_pass_ci95.map(x => num(x * 100, 1));
      return [labels[id + "-retry"].split(" ·")[0], r.all_64_retry_pass, r.all_64_feedback_pass, d, lo + " … " + hi];
    }));
}

function sheetCard(id, card, sheets) {
  const title = labels[id];
  if (!card.svg) return labCard(title, statusTag(card.status), note(card.schema_err || "Лист не выдан"));
  const src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(sheets[card.svg]);
  const img = el("img", { src, alt: title });
  const button = el("button", { className: "fa-sheet", type: "button", title: "Увеличить" }, img);
  button.onclick = () => {
    const dialog = el("dialog", { className: "fa-zoom" }, el("button", { type: "button" }, "Закрыть ×"), img.cloneNode());
    dialog.onclick = () => dialog.close();
    dialog.onclose = () => dialog.remove();
    document.body.append(dialog);
    dialog.showModal();
  };
  return labCard(title, statusTag(card.status), button,
    id !== "reference" && note("F1 окон " + num(card.win_f1) + " · верх " + num(card.up_f1)),
    card.hard_failed?.length && note(card.hard_failed.join(" · ")) || null);
}

function request(part, prompts, index) {
  const full = prompts[part.key];
  const copy = el("button", { type: "button", className: "lab-pill" }, "Скопировать запрос");
  copy.onclick = async () => {
    try { await navigator.clipboard.writeText(full); copy.textContent = "Скопировано"; }
    catch { copy.textContent = "Выделите текст вручную"; }
  };
  return block("request", el("strong", {}, index + "Расшифровка условия"), el("div", {}, part.text),
    fold("Условие дома в токенах", el("pre", {}, part.condition)),
    fold("Полный запрос к Codex и Gemini · первая попытка", copy, el("pre", {}, full)));
}

function inspector(result, assets, selection) {
  const rows = result.gallery;
  const select = el("select", { "aria-label": "Дом" }, rows.map(r => el("option", { value: r.id }, r.id)));
  select.value = selection.house;
  const body = block("house");
  function show() {
    const row = rows[select.selectedIndex];
    selection.house = row.id;
    body.replaceChildren(...row.parts.map((part, i) =>
      request(part, assets.prompts, row.parts.length > 1 ? "Часть " + (i + 1) + " · " : "")),
      block("sheets", ...Object.entries(row.cards).map(([id, c]) => sheetCard(id, c, assets.sheets))));
  }
  select.onchange = show;
  const step = (n, label) => el("button", { className: "lab-pill", type: "button", onclick: () => {
    select.selectedIndex = (select.selectedIndex + n + rows.length) % rows.length;
    show();
  } }, label);
  show();
  return labCard("Запрос и фасады", block("picker", step(-1, "←"), select, step(1, "→")), body);
}

function protocol(data, result) {
  const p = data.protocol;
  return fold("Протокол, время вызовов и состав выборки",
    note("Шаг сетки " + p.grid_step_m + " м. Формат " + p.format + ". Время указано на один вызов за оба режима. Стоимость не сообщалась."),
    buildSimpleTable(["Модель", "Вызовы", "Ошибки", "Медиана, с", "P95, с"], Object.entries(data.calls).map(([id, c]) =>
      [p.models[id].model, c.calls, c.failed, num(c.p50_seconds, 1), num(c.p95_seconds, 1)])),
    note("Общие выданные листы всех пяти вариантов с повторами (" + result.common_valid_ids.length + "). Среди них возможны FAIL."),
    el("p", {}, result.common_valid_ids.join(" · ")),
    el("a", { href: "/static/lab/frontier/frontier.json", download: "frontier.json" }, "Скачать результаты JSON"));
}

export async function renderFrontier(host, state, signal) {
  const data = await read("frontier.json", signal);
  const selection = { house: data.houses[0] };
  const assets = Promise.all([read("requests.bin", signal), read("frontier.bin", signal)]);
  host.className = "fa-study lab-m-stack";
  function draw() {
    const result = data.modes[state.mode];
    const toggle = pillsGroup([["with_openings", "Окна из плана"], ["blind", "Окна скрыты"]], state.mode,
      mode => { state.mode = mode; draw(); });
    const media = block("loading", "Загрузка запросов и листов…");
    const text = state.mode === "blind" ? "Совпадение с одним реальным фасадом не учитывает другие возможные решения."
      : "На верхних этажах все совпадения Codex пришлись на дома FreeFarmhouse.";
    host.replaceChildren(block("heading", el("h2", {}, "GPT и внешние модели"), toggle),
      block("charts", ...metrics.map(([k, t]) => chart(result, k, t, data.houses.length))),
      note("GPT со Стражем, привязкой и повторами · Codex и Gemini с диагностикой. " + text),
      media, comparisons(result), labCard("Все варианты шага 4", "FacadeBench 0.2.1", tables(result)),
      labCard("Что даёт текст ошибки", "Парное сравнение", feedback(result)), protocol(data, result));
    assets.then(([prompts, sheets]) => media.replaceWith(inspector(result, { prompts, sheets }, selection)))
      .catch(() => { media.textContent = "Не удалось загрузить запросы и листы. Откройте раздел повторно."; });
  }
  draw();
}
