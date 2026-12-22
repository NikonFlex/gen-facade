const ROLE_LABELS = Object.freeze({ street: 'Улица', garden: 'Сад', side: 'Бок' });
const EPS = 0.004;

function wallLengths(input) {
  const w = Number(input?.width || 10);
  const d = Number(input?.depth || 10);
  const pts = input?.points;
  if (!Array.isArray(pts) || pts.length < 3) {
    return [w, d, w, d];
  }
  return pts.map((p, i) => {
    const q = pts[(i + 1) % pts.length];
    return Math.hypot((q[0] - p[0]) * w, (q[1] - p[1]) * d);
  });
}

function openingChanged(a, b) {
  if (!a || !b) return true;
  return (
    Math.abs(a.width - b.width) > EPS ||
    Math.abs(a.u - b.u) > EPS ||
    Math.abs(a.b - b.b) > EPS ||
    Math.abs(a.t - b.t) > EPS
  );
}

function usesOnWall(rooms, wallIdx) {
  const uses = new Set((rooms || []).filter((r) => r.wall === wallIdx).map((r) => r.use));
  const out = [];
  if (uses.has('living')) out.push('гостиная');
  if (uses.has('bedroom')) out.push('спальня');
  if (uses.has('kitchen')) out.push('кухня');
  return out.join(', ');
}

export function computeWindowDiffs(baseProject, bestProject) {
  const baseInput = baseProject?.input || {};
  const bestInput = bestProject?.input || {};
  const baseFixed = baseInput.fixed || [];
  const bestFixed = bestInput.fixed || [];
  const lengths = wallLengths(baseInput);
  const roles = baseInput.roles || [];
  const rooms = baseInput.rooms || [];

  const wallCount = Math.max(baseFixed.length, bestFixed.length);
  const diffs = [];

  for (let i = 0; i < wallCount; i++) {
    const bList = baseFixed[i] || [];
    const nList = bestFixed[i] || [];
    const changes = [];
    const count = Math.max(bList.length, nList.length);
    for (let j = 0; j < count; j++) {
      const a = bList[j];
      const b = nList[j];
      if ((a?.kind || b?.kind) !== 'window') continue;
      if (!openingChanged(a, b)) continue;
      const sillBeforeCm = a ? Math.round(a.b * 100) : 0;
      const sillAfterCm = b ? Math.round(b.b * 100) : 0;
      const topBeforeCm = a ? Math.round(a.t * 100) : 0;
      const topAfterCm = b ? Math.round(b.t * 100) : 0;
      changes.push({
        index: j,
        base: a || null,
        best: b || null,
        widthBeforeCm: a ? Math.round(a.width * 100) : 0,
        widthAfterCm: b ? Math.round(b.width * 100) : 0,
        shiftCm: a && b ? Math.round((b.u - a.u) * 100) : 0,
        sillBeforeCm,
        sillAfterCm,
        sillChanged: sillBeforeCm !== sillAfterCm,
        topBeforeCm,
        topAfterCm,
        topChanged: topBeforeCm !== topAfterCm,
      });
    }
    if (!changes.length) continue;

    const allOpenings = [...bList, ...nList].filter(Boolean);
    const maxTop = allOpenings.reduce((acc, o) => Math.max(acc, Number(o.t || 0)), 2.5);
    const maxH = Number(Math.max(3.0, maxTop + 0.45).toFixed(2));
    diffs.push({
      wallIdx: i,
      role: roles[i] || 'side',
      usesLabel: usesOnWall(rooms, i),
      length: Number((lengths[i] ?? baseInput.width ?? 10).toFixed(2)),
      maxH,
      baseOpenings: bList,
      bestOpenings: nList,
      changes,
    });
  }
  return diffs;
}

function renderWallMiniSvg(wall) {
  const padX = 0.35;
  const vbW = wall.length + padX * 2;
  const vbH = wall.maxH + 0.35;
  const mapY = (y) => Number((wall.maxH - y + 0.15).toFixed(3));
  const changedIdx = new Set(wall.changes.map((c) => c.index));

  const rect = (o, cls) => {
    const x = Number((o.u - o.width / 2 + padX).toFixed(3));
    const y = mapY(o.t);
    const h = Number(Math.max(0.1, o.t - o.b).toFixed(3));
    return `<rect x="${x}" y="${y}" width="${o.width.toFixed(3)}" height="${h}" class="${cls}" rx="0.05"/>`;
  };

  const shapes = [
    `<rect x="${padX}" y="${mapY(wall.maxH - 0.1)}" width="${wall.length.toFixed(3)}" height="${(wall.maxH - 0.1).toFixed(3)}" class="wd-wall"/>`,
  ];

  wall.baseOpenings.forEach((o, j) => {
    if (o.kind === 'entry') shapes.push(rect(o, 'wd-entry'));
    else if (!changedIdx.has(j)) shapes.push(rect(o, 'wd-same'));
    else shapes.push(rect(o, 'wd-before'));
  });
  for (const c of wall.changes) {
    if (c.best) shapes.push(rect(c.best, 'wd-after'));
  }

  const notes = wall.changes.map((c) => {
    const parts = [`Окно ${c.index + 1}`];
    if (c.widthBeforeCm !== c.widthAfterCm) parts.push(`ширина ${c.widthBeforeCm} → ${c.widthAfterCm} см`);
    if (c.sillChanged) parts.push(`подоконник ${c.sillBeforeCm} → ${c.sillAfterCm} см`);
    if (c.topChanged) parts.push(`верх ${c.topBeforeCm} → ${c.topAfterCm} см`);
    if (c.shiftCm !== 0) parts.push(`сдвиг ${c.shiftCm > 0 ? '+' : ''}${c.shiftCm} см`);
    return parts.join(', ');
  });

  const roleText = ROLE_LABELS[wall.role] || wall.role;
  const sub = wall.usesLabel ? ` · ${wall.usesLabel}` : '';
  return `
    <div class="wd-card">
      <div class="wd-head"><strong>Стена ${wall.wallIdx + 1} · ${roleText}</strong><span>${sub}</span></div>
      <svg class="wd-svg" viewBox="0 0 ${vbW.toFixed(2)} ${vbH.toFixed(2)}" preserveAspectRatio="xMidYMid meet">
        ${shapes.join('')}
      </svg>
      <div class="wd-note">${notes.join(' · ')}</div>
    </div>
  `;
}

export function renderWindowDiffs(container, baseProject, bestProject) {
  const diffs = computeWindowDiffs(baseProject, bestProject);
  if (!diffs.length) {
    container.innerHTML = '<div class="wd-empty">Окна совпадают с исходным домом — принятых изменений пока нет.</div>';
    return;
  }
  container.innerHTML = diffs.map(renderWallMiniSvg).join('');
}
