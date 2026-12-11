// Опыт с оценками людей (gf#389): две картинки одного дома без названий — какой лист больше
// похож на настоящий дом. Выбор отправляется сразу и идемпотентен по паре; «Годен» у стороны —
// необязательная отметка, она не мешает выбору и по умолчанию пустая. Имя оценщика живёт в
// localStorage; пара и число пар приходят с сервера (страница своего списка не держит).
// Клавиши: 1 — левый, 2 — одинаково, 3 — правый. Тап по листу открывает его на весь экран.

import { $, toast } from "/static/dom.js";
import { refusedFrom } from "/static/refusal.js";
import { topbar } from "/static/shell.js";

const RATER_KEY = "study.rater";
const GOOD = [null, true, false];
const state = { rater: "", pair: null, good: [null, null], busy: false, total: 0 };

topbar($("topbar"), "study");

function screen(name) {
  for (const id of ["start", "quiz", "done"]) $(id).hidden = id !== name;
}

function paintGood() {
  for (const [side, id] of [[0, "good-left"], [1, "good-right"]]) {
    const value = state.good[side];
    const node = $(id);
    node.textContent = `Годен: ${value === null ? "—" : value ? "да" : "нет"}`;
    node.classList.toggle("on-yes", value === true);
    node.classList.toggle("on-no", value === false);
  }
}

function setEnabled(enabled) {
  for (const id of ["pick-left", "pick-tie", "pick-right"]) $(id).disabled = !enabled;
}

async function fail(res) {
  const error = await refusedFrom(res);
  $("start-note").textContent = error.message;
  screen("start");
  state.busy = false;
}

function loadImage(node, url) {
  return new Promise((resolve) => {
    node.onload = () => resolve(true);
    node.onerror = () => resolve(false);
    node.src = url;
  });
}

async function loadInto(pair) {
  setEnabled(false);
  const shown = await Promise.all([
    loadImage($("img-left"), pair.left_url),
    loadImage($("img-right"), pair.right_url),
  ]);
  if (state.pair?.pair_id !== pair.pair_id) return;   // ответ запоздал: показана уже другая пара
  if (!shown.every(Boolean)) toast("Лист не загрузился — обновите страницу", "error");
  setEnabled(true);
}

async function next() {
  const res = await fetch(`/api/study/next?rater=${encodeURIComponent(state.rater)}`);
  if (!res.ok) return fail(res);
  const data = await res.json();
  state.total = data.total ?? state.total;
  if (data.done) {
    state.pair = null;
    screen("done");
    return;
  }
  state.pair = data;
  state.good = [null, null];
  state.busy = false;
  screen("quiz");
  paintGood();
  $("progress").textContent = `пара ${data.index + 1} из ${data.total}`;
  await loadInto(data);
}

async function vote(choice) {
  if (!state.pair || state.busy) return;
  state.busy = true;
  setEnabled(false);
  const body = {
    rater: state.rater, pair_id: state.pair.pair_id, choice,
    left_good: state.good[0], right_good: state.good[1],
  };
  try {
    const res = await fetch("/api/study/vote", {
      method: "POST", body: JSON.stringify(body), headers: { "Content-Type": "application/json" },
    });
    if (!res.ok) throw await refusedFrom(res);
  } catch (error) {
    state.busy = false;
    setEnabled(true);
    toast(`Не сохранено: ${error.message}`, "error");
    return;
  }
  await next();
}

function zoom(src, alt) {
  $("zoom-img").src = src;
  $("zoom-img").alt = alt;
  if (!$("zoom").open) $("zoom").showModal();
}

function begin() {
  state.rater = (localStorage.getItem(RATER_KEY) ?? "").trim();
  $("start-note").textContent = "";
  if (!state.rater) {
    screen("start");
    $("rater").focus();
    return;
  }
  next();
}

function forget() {
  localStorage.removeItem(RATER_KEY);
  state.rater = "";
  state.pair = null;
  screen("start");
  $("rater").focus();
}

$("who").addEventListener("submit", (event) => {
  event.preventDefault();
  const name = $("rater").value.trim();
  if (!name) return;
  localStorage.setItem(RATER_KEY, name);
  state.rater = name;
  next();
});
$("change").addEventListener("click", forget);
$("again").addEventListener("click", forget);
$("good-left").addEventListener("click", () => {
  state.good[0] = GOOD[(GOOD.indexOf(state.good[0]) + 1) % GOOD.length];
  paintGood();
});
$("good-right").addEventListener("click", () => {
  state.good[1] = GOOD[(GOOD.indexOf(state.good[1]) + 1) % GOOD.length];
  paintGood();
});
$("pick-left").addEventListener("click", () => vote("left"));
$("pick-tie").addEventListener("click", () => vote("tie"));
$("pick-right").addEventListener("click", () => vote("right"));
$("view-left").addEventListener("click", () => state.pair && zoom($("img-left").src, "Левый лист"));
$("view-right").addEventListener("click", () => state.pair && zoom($("img-right").src, "Правый лист"));
$("zoom").addEventListener("click", () => $("zoom").close());
document.addEventListener("keydown", (event) => {
  if (event.target instanceof HTMLInputElement || $("zoom").open) return;
  const keys = { 1: "left", 2: "tie", 3: "right" };
  if (keys[event.key]) vote(keys[event.key]);
});

begin();
