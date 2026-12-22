const ROLE_LABELS = Object.freeze({ street: 'Улица', garden: 'Сад', side: 'Бок' });

function wallLengths(input) {
  const pts = input.points || [];
  const w = Number(input.width || 10);
  const d = Number(input.depth || 10);
  if (pts.length < 3) return [];
  return pts.map((p, i) => {
    const q = pts[(i + 1) % pts.length];
    return Math.hypot((q[0] - p[0]) * w, (q[1] - p[1]) * d);
  });
}

function roomsOnWall(rooms, wallIdx) {
  return (rooms || []).filter((r) => r.wall === wallIdx);
}

function wallUsesLabel(rooms) {
  const uses = new Set(rooms.map((r) => r.use));
  const labels = [];
  if (uses.has('living')) labels.push('гостиная');
  if (uses.has('bedroom')) labels.push('спальня');
  if (uses.has('kitchen')) labels.push('кухня');
  return labels.join(', ');
}

function selectRelevantWalls(baseProject, side) {
  const input = baseProject.input || {};
  const fixed = input.fixed || [];
  const roles = input.roles || [];
  const rooms = input.rooms || [];
  const lengths = wallLengths(input);
  const targetRole = side === 'garden' ? 'garden' : 'street';

  const result = [];
  for (let i = 0; i < fixed.length; i++) {
    const wallRooms = roomsOnWall(rooms, i);
    const hasLiving = wallRooms.some((r) => r.use === 'living');
    const role = roles[i] || 'side';
    const hasWindows = (fixed[i] || []).some((o) => o.kind === 'window');
    if (!hasWindows) continue;
    if (role === targetRole || hasLiving) {
      result.push({
        wallIdx: i,
        role,
        hasLiving,
        length: lengths[i] || 10,
        usesLabel: wallUsesLabel(wallRooms),
      });
    }
  }
  return result.slice(0, 4);
}

function formatDeltaCm(a, b) {
  const dw = Math.round((b.width - a.width) * 100);
  const du = Math.round((b.u - a.u) * 100);
  const parts = [];
  if (dw !== 0) parts.push(`шир ${dw > 0 ? '+' : ''}${dw} см`);
  if (du !== 0) parts.push(`сдвиг ${du > 0 ? '+' : ''}${du} см`);
  return parts.join(', ');
}

function renderWallSvg(wall, baseWins, netWins, progWins, compareLabel) {
  const maxH = Math.max(3.1, ...baseWins.map((o) => o.t + 0.5));
  const padX = 0.4;
  const vbW = wall.length + padX * 2;
  const vbH = maxH + 0.5;
  const mapY = (y) => Number((maxH - y + 0.2).toFixed(3));

  const rect = (o, cls) => {
    const x = Number((o.u - o.width / 2 + padX).toFixed(3));
    const y = mapY(o.t);
    const h = Number((o.t - o.b).toFixed(3));
    return `<rect x="${x}" y="${y}" width="${o.width.toFixed(3)}" height="${h}" class="${cls}" rx="0.05"/>`;
  };

  const parts = [
    `<rect x="${padX}" y="${mapY(maxH - 0.15)}" width="${wall.length.toFixed(3)}" height="${(maxH - 0.15).toFixed(3)}" class="diff-wall"/>`,
  ];
  for (const o of baseWins) parts.push(rect(o, o.kind === 'entry' ? 'diff-entry' : 'diff-base'));
  for (const o of progWins) {
    if (o.kind === 'window') parts.push(rect(o, 'diff-prog'));
  }
  for (const o of netWins) {
    if (o.kind === 'window') parts.push(rect(o, 'diff-net'));
  }

  const diffs = [];
  for (let i = 0; i < baseWins.length; i++) {
    const b = baseWins[i];
    if (b.kind !== 'window') continue;
    const n = netWins[i];
    const p = progWins[i];
    const dn = n ? formatDeltaCm(b, n) : '';
    const dp = p ? formatDeltaCm(b, p) : '';
    if (dn || dp) {
      const segs = [];
      if (dn) segs.push(`Сеть: ${dn}`);
      if (dp) segs.push(`${compareLabel}: ${dp}`);
      diffs.push(`Окно ${i + 1} (${Math.round(b.width * 100)} см): ${segs.join(' · ')}`);
    }
  }

  const roleTag = ROLE_LABELS[wall.role] || wall.role;
  const livingTag = wall.hasLiving ? '<span class="pill">Гостиная</span>' : '';
  const summary = diffs.length ? diffs.join(' · ') : 'На этой стене окна не менялись';

  return `
    <div class="diff-wall-card">
      <div class="diff-wall-head">
        <strong>Стена ${wall.wallIdx + 1} · ${roleTag}</strong>
        <span class="diff-uses">${wall.usesLabel || 'фасад'}</span>
        ${livingTag}
      </div>
      <svg class="diff-svg" viewBox="0 0 ${vbW.toFixed(2)} ${vbH.toFixed(2)}" preserveAspectRatio="xMidYMid meet">
        ${parts.join('')}
      </svg>
      <div class="diff-wall-note">${summary}</div>
    </div>
  `;
}

export function renderWindowDiffPanel(container, projects, side, compareLabel = 'Сравнение') {
  const { baseProject, netProject, progProject } = projects;
  const walls = selectRelevantWalls(baseProject, side);
  if (!walls.length) {
    container.innerHTML = '<div class="diff-empty">На выбранной стороне нет окон для сравнения.</div>';
    return;
  }
  const baseFixed = baseProject.input?.fixed || [];
  const netFixed = netProject.input?.fixed || [];
  const progFixed = progProject.input?.fixed || [];
  container.innerHTML = walls
    .map((w) => renderWallSvg(w, baseFixed[w.wallIdx] || [], netFixed[w.wallIdx] || [], progFixed[w.wallIdx] || [], compareLabel))
    .join('');
}
