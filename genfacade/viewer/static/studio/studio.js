// @ts-check
/** @typedef {import("/static/gen/openapi").components["schemas"]} Schemas */
// GenFacade Studio — Spatial Glass · Sand & Brass (gf#589).
// Стартовый экран, 2 вкладки проекта (3D-модель с BIM-кликом и Чертёж АР), единое меню скачивания,
// чат итеративных правок с версиями и паспорт дома. Своей геометрии нет: 3D — house3d.js,
// чертёж — stage.js, ведомости — schedule.js.

import { el, toast } from "/static/dom.js";
import { HouseStage } from "/static/house3d.js";
import { formatBimCard } from "/static/house3d_bim.js";
import { api, readJson } from "/static/gen/api.js";
import { scheduleView } from "/static/schedule.js";
import { SvgStage } from "/static/stage.js";

const PROGRESS = ["Читаем план…", "Параметры дома…", "Раскладка стен…", "Привязка и сетка…",
  "Чертёж и ведомости…"];
const $ = (id) => document.getElementById(id);
const state = {
  /** @type {Schemas["OptionsResponse"]} */
  options: null,
  /** @type {Schemas["RunCard"][]} */
  runs: [],
  /** @type {Schemas["RunMeta"]} */
  meta: null, runId: null, tab: "3d", light: "day",
  stage: null, latestEdit: null, progress: null, arSvg: false, snapBtn: null,
  uploadedSvg: null, uploadedName: null,
  /** @type {{filename: string, content_b64: string} | null} */
  uploadedFile: null,
  /** @type {{filename: string, photo_b64: string} | null} */
  startRefPhoto: null,
  /** @type {((file: File) => Promise<void>) | null} */
  pasteChatRef: null,
  /** @type {Schemas["Version"][]} */
  versions: [], currentVer: 1,
};

// ——— запросы ———

const runParams = () => ({ run_id: state.runId });
const fileUrl = (name) => `/api/runs/${encodeURIComponent(state.runId)}/${name}`;
const staticFile = (name) => `/files/${encodeURIComponent(state.runId)}/${name}`;
const runName = (id) => id.replace(/^\d{8}-\d{6}-/, "").replace(/-\d+$/, "");
const plural = (n, forms) => forms[{ one: 0, few: 1, many: 2, other: 2 }[
  new Intl.PluralRules("ru").select(n)]] ?? forms[2];

// ——— всплывающие меню ———

function closePops() {
  for (const wrap of document.querySelectorAll(".st-pop-wrap.open")) {
    wrap.classList.remove("open");
    wrap.querySelector("[aria-expanded]")?.setAttribute("aria-expanded", "false");
  }
}

function togglePop(wrapId, event) {
  event.stopPropagation();
  const wrap = $(wrapId);
  const wasOpen = wrap.classList.contains("open");
  closePops();
  if (!wasOpen) {
    wrap.classList.add("open");
    wrap.querySelector("[aria-expanded]")?.setAttribute("aria-expanded", "true");
  }
}

// ——— стартовый экран ———

async function showLanding() {
  disposeStage();
  Object.assign(state, { meta: null, runId: null, latestEdit: null, snapBtn: null });
  $("studio-screen").dataset.screen = "home";
  $("project").hidden = true;
  $("landing").hidden = false;
  $("studio-screen").dataset.state = "ready";
  document.title = "GenFacade Studio";
  await loadRuns();
}

async function loadRuns() {
  state.runs = await api("GET", "/api/runs");
  $("st-runs-count").textContent = String(state.runs.length);
  const cards = state.runs.map(runCard);
  $("st-runs").replaceChildren(...(cards.length ? cards
    : [el("li", { className: "st-empty" }, "Пока пусто — опишите первый дом выше.")]));
}

/** @param {Schemas["RunCard"]} run */
function runCard(run) {
  const link = el("a", {
    className: "st-pcard st-glass-strong",
    href: `#/run/${encodeURIComponent(run.id)}`,
  });
  const thumb = el("div", { className: "st-pcard-thumb" });
  if (run.thumb) {
    const img = el("img", { src: run.thumb, alt: "" });
    img.loading = "lazy";
    thumb.append(img);
  }
  const body = el("div", { className: "st-pcard-body" });
  body.append(el("h3", {}, runName(run.id)));
  const facts = [
    run.house?.roof ? state.options.roof[run.house.roof] : null,
    run.house?.floors ? `${run.house.floors} эт.` : null,
  ].filter(Boolean).join(" · ");
  body.append(el("div", { className: "st-pcard-meta" }, facts || "проект"));
  link.append(thumb, body);
  link.addEventListener("click", (e) => {
    e.preventDefault();
    openProject(run.id, "3d").catch((err) => toast(err.message, "error"));
  });
  const item = el("li");
  item.append(link);
  return item;
}

// ——— генерация ———

function buildModes() {
  const host = $("st-modes");
  host.replaceChildren(...state.options.modes.map((mode) => {
    const label = el("label", { title: mode.hint });
    const input = el("input", { type: "radio", name: "st-mode", value: mode.value });
    input.checked = mode.value === state.options.default_mode;
    label.append(input, el("span", {}, mode.title));
    return label;
  }));
}

function selectPlan(plan) {
  /** @type {HTMLInputElement} */ ($("st-plans")).value = plan.name;
  $("st-plan-label").textContent = plan.title || plan.name;
  state.uploadedSvg = state.uploadedName = state.uploadedFile = null;
  $("st-upload-name").textContent = "SVG · PNG · OBJ";
  for (const btn of $("st-plan-menu").querySelectorAll(".st-pop-item")) {
    btn.classList.toggle("active", btn.getAttribute("data-plan") === plan.name);
  }
}

async function buildPlans() {
  const plans = await api("GET", "/api/studio/plans");
  const menu = $("st-plan-menu");
  if (!plans.length) {
    $("st-plan-label").textContent = "Нет планов";
    /** @type {HTMLButtonElement} */ ($("st-go")).disabled = true;
    menu.replaceChildren();
    return;
  }
  menu.replaceChildren(...plans.map((plan) => {
    const thumb = el("img", { className: "st-plan-thumb", src: plan.url, alt: "" });
    thumb.loading = "lazy";
    const left = el("span", { className: "st-pop-left" });
    left.append(thumb, el("span", {}, plan.title || plan.name));
    const btn = el("button", { className: "st-pop-item", type: "button" });
    btn.dataset.plan = plan.name;
    btn.setAttribute("role", "option");
    btn.append(left);
    btn.addEventListener("click", () => {
      selectPlan(plan);
      closePops();
    });
    return btn;
  }));
  selectPlan(plans[0]);
}

function buildEnvMenu() {
  const house3d = state.options.house3d;
  const menu = $("st-env-menu");
  const items = [["auto", house3d.environment_auto],
    ...Object.entries(house3d.environments).map(([id, env]) => [id, env.title])];
  menu.replaceChildren(...items.map(([value, title]) => {
    const btn = el("button", { className: "st-pop-item", type: "button" }, title);
    btn.dataset.env = value;
    btn.addEventListener("click", () => {
      state.stage?.setEnvironment?.(value);
      syncEnvActive(value);
      const envCell = $("st-pass-env");
      if (envCell) envCell.textContent = title;
      closePops();
    });
    return btn;
  }));
}

function syncEnvActive(value) {
  for (const btn of $("st-env-menu").querySelectorAll(".st-pop-item")) {
    btn.classList.toggle("active", btn.getAttribute("data-env") === value);
  }
}

function startProgress() {
  let i = 0;
  $("st-progress").hidden = false;
  $("st-progress-text").textContent = PROGRESS[0];
  state.progress = setInterval(() => {
    i = Math.min(i + 1, PROGRESS.length - 1);
    $("st-progress-text").textContent = PROGRESS[i];
  }, 900);
}

function stopProgress() {
  clearInterval(state.progress);
  state.progress = null;
  $("st-progress").hidden = true;
}

function readFileAsDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error("Не удалось прочитать файл"));
    reader.readAsDataURL(file);
  });
}

async function generate() {
  const rawText = /** @type {HTMLTextAreaElement} */ ($("st-text")).value.trim();
  const hasRef = Boolean(state.startRefPhoto);
  if (!rawText && !hasRef) {
    toast("Опишите дом или прикрепите фото-референс", "error");
    /** @type {HTMLTextAreaElement} */ ($("st-text")).focus();
    return;
  }
  const text = rawText || (hasRef ? "" : "двухэтажный загородный дом");
  const selected = /** @type {HTMLInputElement} */ (document.querySelector('input[name="st-mode"]:checked'));
  const mode = state.options.modes.find((m) => m.value === selected?.value)?.value;
  const plan = /** @type {HTMLInputElement} */ ($("st-plans")).value;
  const button = /** @type {HTMLButtonElement} */ ($("st-go"));
  button.disabled = true;
  startProgress();
  if (hasRef) $("st-progress-text").textContent = "Снимаем стиль и палитру с фото-референса…";
  try {
    const refFields = state.startRefPhoto
      ? { ref_photo_b64: state.startRefPhoto.photo_b64, ref_filename: state.startRefPhoto.filename }
      : {};
    let runId;
    if (state.uploadedFile) {
      const { id } = await api("POST", "/api/runs/upload", { body: {
        filename: state.uploadedFile.filename,
        content_b64: state.uploadedFile.content_b64,
        text,
        mode,
        ...refFields,
      } });
      runId = id;
    } else {
      /** @type {Schemas["RunRequest"]} */
      const payload = { plan_run: { plan, text, mode }, ...refFields };
      if (state.uploadedSvg) payload.svg = state.uploadedSvg;
      const { id } = await api("POST", "/api/runs", { body: payload });
      runId = id;
    }
    state.uploadedSvg = state.uploadedName = state.uploadedFile = state.startRefPhoto = null;
    $("st-upload-name").textContent = "SVG · PNG · OBJ";
    const refLabel = $("st-ref-name");
    if (refLabel) refLabel.textContent = "Фото-референс";
    $("st-ref-label")?.classList.remove("active");
    await openProject(runId, "3d");
    toast(`Готово: ${runName(runId)}`);
  } catch (err) {
    toast(err.message, "error");
  } finally {
    stopProgress();
    button.disabled = false;
  }
}

// ——— проект и 2 вкладки ———

async function openProject(id, tab = "3d", { push = true } = {}) {
  const meta = await api("GET", "/api/runs/{run_id}", { params: { run_id: id } });
  Object.assign(state, { meta, runId: id, latestEdit: null, snapBtn: null });
  $("studio-screen").dataset.screen = "project";
  $("landing").hidden = true;
  $("project").hidden = false;
  $("studio-screen").dataset.state = "ready";
  renderHead();
  const safeTab = tab === "ar" ? "ar" : "3d";
  if (push) history.pushState(null, "", `#/run/${encodeURIComponent(id)}?tab=${safeTab}`);
  await showTab(safeTab, false);
  document.title = `${runName(id)} · GenFacade Studio`;
}

async function showTab(name, push = true) {
  state.tab = name;
  for (const button of document.querySelectorAll(".st-tab")) {
    button.setAttribute("aria-selected", String(button.getAttribute("data-tab") === name));
  }
  $("st-panel-3d").hidden = name !== "3d";
  $("st-panel-ar").hidden = name !== "ar";
  if (push && state.runId) {
    history.replaceState(null, "", `#/run/${encodeURIComponent(state.runId)}?tab=${name}`);
  }
  disposeStage();
  if (!state.meta) return;
  if (name === "3d") await render3d();
  else await renderAr();
}

function renderHead() {
  const meta = state.meta, id = state.runId;
  $("st-run-title").textContent = meta.sample ? meta.sample.id : runName(id);
  const sheet = meta.steps?.find((step) => step.n === 6)?.file;
  const svg = sheet ? staticFile(sheet) : null;
  const links = {
    pdf: fileUrl("sheet.pdf"),
    ifc: `${fileUrl("house.ifc")}?download=true`,
    obj: fileUrl("house.zip"),
    dxf: fileUrl("sheet.dxf"),
    svg,
    csv: fileUrl("schedule.csv"),
  };
  for (const [key, href] of Object.entries(links)) {
    const node = /** @type {HTMLAnchorElement} */ ($(`st-export-${key}`));
    node.href = href ?? "#";
    node.hidden = !href;
  }
}

async function downloadPdf(event) {
  event.preventDefault();
  closePops();
  try {
    const res = await fetch(fileUrl("sheet.pdf"));
    if (!res.ok) {
      toast("PDF на этом стенде не собран — открываю лист SVG", "error");
      const sheet = state.meta?.steps?.find((step) => step.n === 6)?.file;
      if (sheet) window.open(staticFile(sheet), "_blank", "noopener");
      return;
    }
    const blob = await res.blob();
    const link = el("a", { href: URL.createObjectURL(blob), download: `${state.runId}.pdf` });
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  } catch (err) {
    toast(err.message, "error");
  }
}

function disposeStage() {
  state.stage?.dispose?.();
  state.stage = null;
  state.snapBtn = null;
  $("st-bim-card").hidden = true;
  $("tooltip").hidden = true;
}

// ——— вкладка 1: 3D-модель + BIM-клик + паспорт + чат ———

async function render3d() {
  disposeStage();
  const scene = $("st-scene");
  scene.replaceChildren();
  $("st-snap-slot").replaceChildren();
  const hudReady = Promise.all([mountEditChat($("st-chat-host")), loadPassport()]);
  try {
    const stage = new HouseStage(scene, state.options.house3d);
    state.stage = stage;
    await stage.load(fileUrl("house3d"));
    if (state.tab !== "3d" || state.stage !== stage) return;
    stage.setMode("presentation");
    stage.setAtmosphere(state.light);
    const [, , snap] = stage.controls();
    state.snapBtn = snap;
    $("st-snap-slot").replaceChildren(snap);
    stage.setSelectHandler(renderBimCard);
    if (state.latestEdit?.house3d) await stage.show(state.latestEdit.house3d, stage.view);
    syncEnvActive(stage.envPick ?? "auto");
    await hudReady;
    await loadPassport();
  } catch (err) {
    scene.replaceChildren(el("p", { className: "st-empty" }, err.message));
    await hudReady;
  }
}

function renderBimCard(bim) {
  const card = $("st-bim-card");
  if (!bim) { card.hidden = true; return; }
  const { title, rows } = formatBimCard(bim, state.options);
  $("st-bim-title").textContent = title;
  $("st-bim-props").replaceChildren(...rows.map(([k, v]) => {
    const row = el("div", { className: "st-prop-row" });
    row.append(el("span", {}, k), el("b", {}, String(v)));
    return row;
  }));
  card.hidden = false;
}

async function loadPassport() {
  const host = $("st-passport");
  if (!state.meta?.sheet_json) { host.hidden = true; return; }
  host.hidden = false;
  try {
    const [sheet, sched] = await Promise.all([
      readJson(staticFile(state.meta.sheet_json)),
      api("GET", "/api/runs/{run_id}/schedule", { params: runParams() }).catch(() => null),
    ]);
    renderPassport(host, sheet, sched);
  } catch {
    host.hidden = true;
  }
}

/**
 * @param {{spec: Schemas["HouseSpec"], facades: {side: {length_m: number, orientation: number[]}, elements: {variant?: Schemas["OpeningVariant"]}[]}[]}} sheet
 * @param {Schemas["FacadeSchedule"]} sched
 */
function renderPassport(host, sheet, sched) {
  const spec = sheet.spec;
  const styleName = state.options.style?.[spec.style] ?? (spec.style || "Индивидуальный дом");
  const title = el("h3", { className: "st-hud-title" }, styleName);

  // Палитра (просто «Палитра», без OKLCH-балла)
  const palWrap = el("div");
  palWrap.append(el("div", { className: "st-hud-label" }, "Палитра"));
  const swGrid = el("div", { className: "st-swatch-grid" });
  for (const m of spec.materials ?? []) {
    const item = el("div", { className: "st-sw-item" });
    const sw = el("div", { className: "st-sw" });
    sw.style.background = m.color || "#d9d4cb";
    item.append(sw, el("span", {}, state.options.palette_role?.[m.id] ?? state.options.role?.[m.id] ?? m.id));
    swGrid.append(item);
  }
  palWrap.append(swGrid);

  // 4 показателя (габариты по обходу сторон: length_m + нормаль orientation)
  const facades = sheet.facades ?? [];
  let cx = 0, cy = 0;
  const xs = [0], ys = [0];
  for (const f of facades) {
    const len = Number(f.side?.length_m);
    const ori = f.side?.orientation;
    if (Number.isFinite(len) && Array.isArray(ori) && ori.length >= 2) {
      cx += -ori[1] * len;
      cy += ori[0] * len;
      xs.push(cx);
      ys.push(cy);
    }
  }
  const spanX = xs.length > 1 ? (Math.max(...xs) - Math.min(...xs)).toFixed(1) : "—";
  const spanY = ys.length > 1 ? (Math.max(...ys) - Math.min(...ys)).toFixed(1) : "—";
  const area = sched?.total_wall_area_m2 != null ? `${Number(sched.total_wall_area_m2).toFixed(1)} м²` : "—";
  const eaves = spec.eaves_m != null ? `${Number(spec.eaves_m).toFixed(1)} м` : "—";
  const openingsCount = sched?.openings?.reduce((s, r) => s + (r.count ?? 0), 0) ?? "—";

  const stats = el("div", { className: "st-hud-stats" });
  for (const [label, val] of [
    ["Фасады", area], ["Габариты", `${spanX} × ${spanY} м`],
    ["Карниз", eaves], ["Проёмы", String(openingsCount)],
  ]) {
    const box = el("div", { className: "st-stat" });
    box.append(el("small", {}, label), el("b", {}, val));
    stats.append(box);
  }

  // Подробная таблица (включая Этажность и Кровлю, без Валидации)
  const covering = spec.materials?.find(m => m.id === "roof")?.kind;
  const roofTitle = state.options.roof?.[spec.roof?.kind] ?? spec.roof?.kind ?? "—";
  const pitch = spec.roof?.pitch_deg ? ` · ${Math.round(spec.roof.pitch_deg)}°` : "";
  const casing = state.options.casing[spec.trim?.casing] ?? spec.trim?.casing ?? "—";
  const grids = new Set(facades.flatMap((f) => f.elements.map((e) => e.variant?.muntin)).filter(Boolean));
  if (!grids.size && spec.window_grid) grids.add(spec.window_grid);
  const grid = [...grids].map((key) => state.options.window_grid[key] ?? key).join(", ") || "—";
  const envId = state.stage?.data?.environment;
  const envTitle = state.options.house3d?.environments?.[envId]?.title ?? "По стилю";

  const list = el("div", { className: "st-prop-list" });
  for (const [k, v, id] of [
    ["Этажность", spec.floors ? `${spec.floors} ${plural(spec.floors, ["этаж", "этажа", "этажей"])}` : "—"],
    ["Кровля", `${roofTitle}${pitch}`],
    ["Покрытие", covering ? state.options.kind?.[covering] ?? covering : "—"],
    ["Контур", `${facades.length} ${plural(facades.length, ["стена", "стены", "стен"])}`],
    ["Наличники", casing],
    ["Переплёт", grid],
    ["Окружение", envTitle, "st-pass-env"],
  ]) {
    const row = el("div", { className: "st-prop-row" });
    const val = el("b", id ? { id } : {}, String(v));
    row.append(el("span", {}, k), val);
    list.append(row);
  }
  host.replaceChildren(title, palWrap, stats, list);
}

// ——— левая панель: версии + чат правок ———

async function mountEditChat(host) {
  if (!state.meta?.sheet_json) { host.hidden = true; return; }
  host.hidden = false;
  const verBar = el("div", { className: "st-ver-row", id: "st-versions" });
  const feed = el("div", { className: "st-chat-feed", id: "st-chat-feed" });
  const form = el("form", { className: "st-chat-form" });
  const refInput = el("input", { type: "file", accept: "image/*", hidden: true });
  const refBtn = el("button", {
    className: "st-icon-btn st-sq", type: "button", title: "Стиль по фото-референсу",
  });
  refBtn.innerHTML = '<svg class="st-ico" viewBox="0 0 24 24"><path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 18 8.84l-8.59 8.57a2 2 0 0 1-2.83-2.83l8.49-8.48"/></svg>';
  const input = el("input", {
    className: "st-chat-input", type: "text",
    placeholder: "Что изменить в доме?…", autocomplete: "off",
  });
  const submit = el("button", { className: "st-icon-btn st-sq st-primary", type: "submit", title: "Применить" });
  submit.innerHTML = '<svg class="st-ico" viewBox="0 0 24 24"><path d="M5 12h14"/><path d="m13 5 7 7-7 7"/></svg>';
  form.append(refBtn, refInput, input, submit);
  host.replaceChildren(verBar, feed, form);

  const restoreVersion = async (ver) => {
    const res = await api("POST", "/api/runs/{run_id}/versions/{version}/restore", {
      params: { ...runParams(), version: ver },
    });
    renderVersions(res.versions, res.version);
    applyEditBundle(res);
    toast(`Версия v${res.version}`);
  };

  const renderVersions = (versions, current) => {
    state.versions = versions ?? [];
    state.currentVer = current ?? 1;
    verBar.replaceChildren();
    for (const item of state.versions) {
      const btn = el("button", {
        className: `st-ver${item.version === current ? " active" : ""}`,
        type: "button", title: item.prompt || item.reply || `v${item.version}`,
      }, `v${item.version}`);
      btn.addEventListener("click", async () => {
        btn.disabled = true;
        try { await restoreVersion(item.version); }
        catch (err) { toast(err.message, "error"); }
        finally { btn.disabled = false; }
      });
      verBar.append(btn);
    }
    const undo = el("button", {
      className: "st-icon-btn st-sq st-undo-btn", type: "button", title: "Откатить версию",
    });
    undo.innerHTML = '<svg class="st-ico" style="width:13px;height:13px" viewBox="0 0 24 24"><path d="M9 14 4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/></svg>';
    undo.disabled = state.currentVer <= 1;
    undo.addEventListener("click", async () => {
      if (state.currentVer <= 1) return;
      undo.disabled = true;
      try { await restoreVersion(state.currentVer - 1); }
      catch (err) { toast(err.message, "error"); }
      finally { undo.disabled = state.currentVer <= 1; }
    });
    verBar.append(undo);
  };

  /**
   * @param {string | null | undefined} prompt
   * @param {string | null | undefined} reply
   * @param {string[] | null | undefined} unsupported
   * @param {string | null} [refFile]
   */
  const appendMessage = (prompt, reply, unsupported, refFile = null) => {
    if (prompt || refFile) {
      const bubble = el("div", { className: "st-chat-msg st-chat-user" });
      if (refFile) {
        const url = staticFile(encodeURIComponent(refFile));
        const link = el("a", {
          className: "st-chat-ref-link", href: url, target: "_blank", rel: "noopener",
          title: "Открыть фотореференс в полном размере",
        });
        link.append(el("img", {
          className: "st-chat-ref-img", src: url, alt: "Фотореференс", loading: "lazy",
        }));
        bubble.append(link);
      }
      if (prompt) bubble.append(el("span", { className: "st-chat-text" }, prompt));
      feed.append(bubble);
    }
    if (reply) feed.append(el("p", { className: "st-chat-msg st-chat-bot" }, reply));
    if (unsupported?.length) {
      feed.append(el("p", { className: "st-chat-msg st-chat-unsupported" },
        `Не поддерживается: ${unsupported.join(", ")}`));
    }
    feed.scrollTop = feed.scrollHeight;
  };

  /** @param {Schemas["EditBundleResponse"]} res */
  const applyChatResult = (label, res) => {
    input.value = "";
    const lastVer = res.versions?.[res.versions.length - 1];
    const refFile = res.changed ? (lastVer?.reference_file ?? null) : null;
    appendMessage(label, res.reply, res.unsupported, refFile);
    renderVersions(res.versions, res.version);
    if (res.changed) applyEditBundle(res);
  };

  const sendChatRef = async (file) => {
    const note = input.value.trim();
    input.disabled = submit.disabled = refBtn.disabled = true;
    try {
      const photoB64 = await readFileAsDataUrl(file);
      const res = await api("POST", "/api/runs/{run_id}/edit-reference", { params: runParams(), body: {
        photo_b64: photoB64, filename: file.name || "clipboard.png", prompt: note,
      } });
      applyChatResult(`📷 ${file.name || "clipboard.png"}${note ? `: ${note}` : ""}`, res);
    } catch (err) {
      toast(err.message, "error");
    } finally {
      refInput.value = "";
      input.disabled = submit.disabled = refBtn.disabled = false;
    }
  };
  state.pasteChatRef = sendChatRef;

  refBtn.addEventListener("click", () => refInput.click());
  refInput.addEventListener("change", async () => {
    const file = refInput.files?.[0];
    if (file) await sendChatRef(file);
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const prompt = input.value.trim();
    if (!prompt) return;
    input.disabled = submit.disabled = true;
    try {
      const res = await api("POST", "/api/runs/{run_id}/edit", { params: runParams(), body: { prompt } });
      applyChatResult(prompt, res);
    } catch (err) {
      toast(err.message, "error");
    } finally {
      input.disabled = submit.disabled = false;
      input.focus();
    }
  });

  try {
    const info = await api("GET", "/api/runs/{run_id}/versions", { params: runParams() });
    const list = info.versions ?? [];
    renderVersions(list, info.current);
    const hasVerRef = list.some((item) => Boolean(item.reference_file));
    const fallbackRef = !hasVerRef ? (state.meta?.reference_image ?? null) : null;
    if (!list[0]?.prompt) {
      const initPrompt = state.meta?.request?.text || state.meta?.text
        || `План: ${state.meta?.plan || runName(state.runId)}`;
      const rawReply = list[0]?.reply;
      const initReply = rawReply && rawReply !== "Исходная версия дома."
        ? rawReply
        : "Готово! Дом построен по вашему описанию и плану. Напишите, что изменить — обновлю 3D и чертёж.";
      appendMessage(initPrompt, initReply, list[0]?.unsupported,
        list[0]?.reference_file ?? fallbackRef);
    }
    for (const item of list.slice(-6)) {
      if (item.prompt || item.reference_file) {
        appendMessage(item.prompt, item.reply, item.unsupported, item.reference_file ?? null);
      }
    }
  } catch (err) {
    toast(err.message, "error");
  }
}

/** @param {Schemas["Restored"] | Schemas["EditBundleResponse"]} res */
function applyEditBundle(res) {
  state.latestEdit = { svg: res.svg, house3d: res.house3d };
  if (state.stage && res.house3d) {
    state.stage.show(res.house3d, state.stage.view)
      .then(() => {
        state.stage.setSelectHandler(renderBimCard);
        if ("environment" in res && res.environment) {
          state.stage.setEnvironment?.(res.environment);
          syncEnvActive(res.environment);
        }
        loadPassport();
      })
      .catch((err) => toast(err.message, "error"));
  }
}

// ——— вкладка 2: чертёж АР и ведомости ———

async function renderAr() {
  const canvas = $("st-ar-canvas"), scheduleHost = $("st-ar-schedule");
  canvas.replaceChildren();
  scheduleHost.replaceChildren();
  $("st-ar-zoom").textContent = "100%";
  const sheet = state.meta?.steps?.find((step) => step.n === 6)?.file;
  if (!sheet) {
    canvas.append(el("p", { className: "st-empty" }, "У прогона нет листа фасадов."));
    return;
  }
  const stage = new SvgStage(canvas, {
    tooltip: $("tooltip"), labels: state.options,
    onZoom: (percent) => { $("st-ar-zoom").textContent = `${percent}%`; },
  });
  state.stage = stage;
  try {
    await stage.load(staticFile(sheet));
    await preferAr(stage);
    if (state.latestEdit?.svg) stage.show(state.latestEdit.svg, { fit: false });
  } catch (err) {
    canvas.replaceChildren(el("p", { className: "st-empty" }, err.message));
  }
  $("st-ar-fit").onclick = () => stage.fit();
  $("st-ar-in").onclick = () => stage.zoomBy?.(1.2);
  $("st-ar-out").onclick = () => stage.zoomBy?.(1 / 1.2);
  try {
    const schedule = await api("GET", "/api/runs/{run_id}/schedule", { params: runParams() });
    scheduleHost.append(scheduleView(schedule, { csvUrl: fileUrl("schedule.csv"), labels: state.options }));
  } catch (err) {
    scheduleHost.append(el("p", { className: "st-empty" }, `Ведомости: ${err.message}`));
  }
}

async function preferAr(stage) {
  if (!state.arSvg) return;
  const res = await fetch(fileUrl("ar.svg"));
  if (res.ok) stage.show(await res.text());
}

// ——— события и запуск ———

function bindEvents() {
  $("st-form").addEventListener("submit", (e) => { e.preventDefault(); generate(); });
  const onPick = (id, fn) => $(id)?.addEventListener("change", async (e) => {
    const file = /** @type {HTMLInputElement} */ (e.target).files?.[0];
    if (file) await fn(file);
  });
  onPick("st-file", async (file) => {
    $("st-upload-name").textContent = file.name;
    if (file.name.toLowerCase().endsWith(".svg")) {
      state.uploadedSvg = await file.text();
      state.uploadedName = file.name;
      state.uploadedFile = null;
    } else {
      state.uploadedSvg = null;
      state.uploadedName = file.name;
      state.uploadedFile = { filename: file.name, content_b64: await readFileAsDataUrl(file) };
    }
  });
  const attachStartRef = async (file, fromClipboard = false) => {
    const ext = (file.type?.split("/")[1] || "png").replace("jpeg", "jpg");
    const name = file.name && file.name !== "image.png" ? file.name : `clipboard.${ext}`;
    const refName = $("st-ref-name");
    if (refName) refName.textContent = name;
    $("st-ref-label")?.classList.add("active");
    state.startRefPhoto = { filename: name, photo_b64: await readFileAsDataUrl(file) };
    if (fromClipboard) toast(`Фото-референс вставлен: ${name}`);
  };
  onPick("st-ref-file", (file) => attachStartRef(file, false));
  document.addEventListener("paste", (event) => {
    const items = event.clipboardData?.items;
    if (!items) return;
    const imgItem = [...items].find((item) => item.type.startsWith("image/"));
    const file = imgItem?.getAsFile();
    if (!file) return;
    event.preventDefault();
    if (!$("st-landing").hidden) {
      attachStartRef(file, true).catch((err) => toast(err.message, "error"));
    } else if (!$("st-project").hidden && state.runId && state.pasteChatRef) {
      toast("Применяем фото-референс из буфера…");
      state.pasteChatRef(file).catch((err) => toast(err.message, "error"));
    }
  });
  const goHome = () => {
    history.pushState(null, "", "#/");
    showLanding().catch((err) => toast(err.message, "error"));
  };
  $("st-back").addEventListener("click", goHome);
  $("st-brand-link").addEventListener("click", (e) => { e.preventDefault(); goHome(); });
  $("st-dl-btn").addEventListener("click", (e) => togglePop("st-dl-wrap", e));
  $("st-env-btn").addEventListener("click", (e) => togglePop("st-env-wrap", e));
  $("st-plan-btn").addEventListener("click", (e) => togglePop("st-plan-wrap", e));
  document.addEventListener("click", closePops);

  $("st-export-pdf").addEventListener("click", downloadPdf);
  $("st-export-png4").addEventListener("click", () => {
    closePops();
    if (state.snapBtn) state.snapBtn.click();
    else toast("Откройте вкладку «3D-модель» для выгрузки 4 ракурсов", "error");
  });
  for (const id of ["st-export-ifc", "st-export-dxf", "st-export-svg", "st-export-csv"]) {
    $(id).addEventListener("click", closePops);
  }

  for (const button of document.querySelectorAll(".st-tab")) {
    button.addEventListener("click", () => showTab(button.getAttribute("data-tab"))
      .catch((err) => toast(err.message, "error")));
  }
  for (const btn of document.querySelectorAll("[data-light]")) {
    btn.addEventListener("click", () => {
      state.light = btn.getAttribute("data-light");
      for (const b of document.querySelectorAll("[data-light]")) {
        b.classList.toggle("active", b.getAttribute("data-light") === state.light);
      }
      state.stage?.setAtmosphere?.(state.light);
    });
  }
  $("st-bim-close").addEventListener("click", () => {
    state.stage?.clearSelection?.();
    $("st-bim-card").hidden = true;
  });
  window.addEventListener("popstate", () => {
    route().catch((err) => toast(err.message, "error"));
  });
}

async function route() {
  const [path, query] = location.hash.replace(/^#\/?/, "").split("?");
  const match = /^run\/([^/?]+)$/.exec(path);
  if (!match) return showLanding();
  const tab = new URLSearchParams(query ?? "").get("tab") ?? "3d";
  return openProject(decodeURIComponent(match[1]), tab, { push: false });
}

async function init() {
  state.options = await api("GET", "/api/options");
  const studio = await api("GET", "/api/studio");
  state.arSvg = studio.ar_svg === true;
  buildModes();
  buildEnvMenu();
  await buildPlans();
  bindEvents();
  await route();
}

init().catch((err) => {
  $("studio-screen").dataset.state = "error";
  toast(err.message, "error");
});
