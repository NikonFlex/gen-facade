function showError(message) {
  const box = document.getElementById("error-box");
  box.textContent = message || "";
  box.style.display = message ? "block" : "none";
}

async function fetchJson(url, fallbackMessage) {
  showError("");
  let res;
  try {
    res = await fetch(url, { signal: AbortSignal.timeout(15000) });
  } catch (err) {
    const label = err && err.name === "TimeoutError" ? "Превышено время ожидания" : "Ошибка сети";
    showError(`${label}: ${fallbackMessage}.`);
    return null;
  }
  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (!res.ok) {
    const detail = data && data.detail;
    const msg = detail && detail.message ? `${detail.code}: ${detail.message}` : `${fallbackMessage} (${res.status}).`;
    showError(msg);
    return null;
  }
  return data;
}

function addLabeledLine(parent, label, value) {
  if (!value) return;
  const line = document.createElement("div");
  line.className = "field";
  const strong = document.createElement("strong");
  strong.textContent = `${label}: `;
  line.appendChild(strong);
  line.appendChild(document.createTextNode(value));
  parent.appendChild(line);
}

async function openSourceById(sourceId) {
  const data = await fetchJson(
    `/api/research-memory/source/${encodeURIComponent(sourceId)}`,
    "Не удалось открыть источник"
  );
  if (!data) return;
  document.getElementById("source-title").textContent = `${data.path} (${data.version})`;
  document.getElementById("source-body").textContent = data.body;
  document.getElementById("source-view").style.display = "block";
}

function renderHits(hits) {
  const container = document.getElementById("hits-section");
  container.replaceChildren();
  if (!hits.length) {
    const empty = document.createElement("p");
    empty.className = "meta";
    empty.textContent = "Совпадений не найдено.";
    container.appendChild(empty);
    return;
  }
  for (const hit of hits) {
    const card = document.createElement("article");
    card.className = "hit";

    const title = document.createElement("div");
    const strong = document.createElement("strong");
    strong.textContent = hit.title;
    title.appendChild(strong);
    card.appendChild(title);

    const meta = document.createElement("div");
    meta.className = "meta";
    meta.textContent = `${hit.path} · тема: ${hit.topic} · оценка: ${hit.score} · вид: ${hit.evidence_class}`;
    card.appendChild(meta);

    addLabeledLine(card, "Условия", hit.conditions);
    addLabeledLine(card, "Исход", hit.outcome);
    addLabeledLine(card, "Ограничения", hit.limitations);
    if (Array.isArray(hit.open_questions) && hit.open_questions.length) {
      addLabeledLine(card, "Открытые вопросы", hit.open_questions.join("; "));
    }
    addLabeledLine(card, "Фрагмент", hit.snippet);

    const actions = document.createElement("div");
    actions.className = "meta";
    const link = document.createElement("a");
    link.href = `#source-${hit.source_id}`;
    link.textContent = "Открыть первоисточник";
    link.addEventListener("click", (event) => {
      event.preventDefault();
      openSourceById(hit.source_id);
    });
    actions.appendChild(link);
    card.appendChild(actions);

    container.appendChild(card);
  }
}

async function runSearch(query) {
  const trimmed = query.trim();
  if (!trimmed) {
    document.getElementById("hits-section").replaceChildren();
    return;
  }
  const data = await fetchJson(
    `/api/research-memory/search?q=${encodeURIComponent(trimmed)}`,
    "Ошибка поиска"
  );
  renderHits(data && Array.isArray(data.hits) ? data.hits : []);
}

async function loadGaps() {
  const data = await fetchJson("/api/research-memory/gaps", "Ошибка загрузки карты пробелов");
  if (!data) return;
  const tbody = document.getElementById("gaps-body");
  tbody.replaceChildren();
  for (const row of Array.isArray(data.topics) ? data.topics : []) {
    const tr = document.createElement("tr");
    const values = [
      `P${row.priority}`,
      row.label,
      String(row.synthetic_count),
      String(row.real_count),
      String(row.norm_count),
      String(row.literature_count),
      String(row.unclassified_count ?? 0),
      String(row.open_questions),
      row.priority_reason,
    ];
    for (const val of values) {
      const td = document.createElement("td");
      td.textContent = val;
      tr.appendChild(td);
    }
    const srcTd = document.createElement("td");
    srcTd.className = "links";
    for (const srcPath of (Array.isArray(row.sources) ? row.sources : []).slice(0, 4)) {
      const btn = document.createElement("a");
      btn.href = "#search-form";
      btn.textContent = srcPath;
      btn.addEventListener("click", (event) => {
        event.preventDefault();
        document.getElementById("query-input").value = srcPath;
        runSearch(srcPath);
      });
      srcTd.appendChild(btn);
    }
    tr.appendChild(srcTd);
    tbody.appendChild(tr);
  }
}

document.getElementById("search-form").addEventListener("submit", (event) => {
  event.preventDefault();
  runSearch(document.getElementById("query-input").value);
});

loadGaps();
