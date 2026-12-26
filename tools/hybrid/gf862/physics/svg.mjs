function escapeXml(text) {
  return String(text)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;');
}

export function renderHeightCurveSvg({ title, points, thresholds = [150, 250] }) {
  const width = 620;
  const height = 280;
  const padL = 56;
  const padR = 24;
  const padT = 36;
  const padB = 42;
  const values = [...points.map((p) => p.lux), ...thresholds, 0];
  const maxY = Math.max(100, Math.ceil(Math.max(...values) / 50) * 50);
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;
  const xAt = (i) => padL + (points.length <= 1 ? plotW / 2 : (i * plotW) / (points.length - 1));
  const yAt = (v) => padT + plotH - (v / maxY) * plotH;

  const threshLines = thresholds
    .map((th) => {
      const y = yAt(th).toFixed(1);
      return `<line x1="${padL}" y1="${y}" x2="${width - padR}" y2="${y}" stroke="#b84233" stroke-dasharray="5 4" stroke-width="1.2"/><text x="${padL + 4}" y="${y - 4}" font-size="10" fill="#7d2c22">${th} лк</text>`;
    })
    .join('');

  const poly = points.map((p, i) => `${xAt(i).toFixed(1)},${yAt(p.lux).toFixed(1)}`).join(' ');
  const dots = points
    .map((p, i) => {
      const x = xAt(i).toFixed(1);
      const y = yAt(p.lux).toFixed(1);
      return `<circle cx="${x}" cy="${y}" r="4.5" fill="#0b5e50"/><text x="${x}" y="${Number(y) - 9}" text-anchor="middle" font-size="10.5" fill="#152c2b">${p.lux.toFixed(1)}</text><text x="${x}" y="${height - 16}" text-anchor="middle" font-size="11" fill="#516663">${escapeXml(p.label)}</text>`;
    })
    .join('');

  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${height}" font-family="system-ui,sans-serif"><rect width="${width}" height="${height}" fill="#fafbf9"/><text x="${padL}" y="22" font-size="13" font-weight="700" fill="#152c2b">${escapeXml(title)}</text><line x1="${padL}" y1="${padT}" x2="${padL}" y2="${height - padB}" stroke="#9ab0a7"/><line x1="${padL}" y1="${height - padB}" x2="${width - padR}" y2="${height - padB}" stroke="#9ab0a7"/>${threshLines}<polyline fill="none" stroke="#0b5e50" stroke-width="2.5" points="${poly}"/>${dots}</svg>`;
}

export function renderOverlapDiagramSvg({ title, rays }) {
  const width = 580;
  const rowH = 34;
  const height = Math.max(120, 56 + rays.length * rowH);
  const rows = rays
    .map((r, i) => {
      const y = 48 + i * rowH;
      const blocked = r.blockers.length > 0;
      const fill = r.blockers.length >= 2 ? '#7d2c22' : blocked ? '#b86b2b' : '#0b5e50';
      const label = r.blockers.length ? r.blockers.join(' + ') : 'свободен';
      return `<rect x="20" y="${y}" width="540" height="24" rx="5" fill="#eef2ee"/><rect x="20" y="${y}" width="${Math.min(260, 80 + r.blockers.length * 60)}" height="24" rx="5" fill="${fill}" opacity="0.88"/><text x="30" y="${y + 16}" font-size="11" fill="#fff">Луч #${escapeXml(r.rayId)} (${escapeXml(r.weight.toFixed(1))} лк)</text><text x="295" y="${y + 16}" font-size="11" fill="#152c2b">Блокировщики (${r.blockers.length}): ${escapeXml(label)}</text>`;
    })
    .join('');
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${height}" font-family="system-ui,sans-serif"><rect width="${width}" height="${height}" fill="#fafbf9"/><text x="20" y="24" font-size="13" font-weight="700" fill="#152c2b">${escapeXml(title)}</text>${rows}</svg>`;
}

export function renderRayDensitySvg({ title, pairs }) {
  const width = 620;
  const barH = 26;
  const height = Math.max(130, 62 + pairs.length * barH);
  const maxVal = Math.max(10, ...pairs.flatMap((p) => [p.rays201, p.scaled801]));
  const rows = pairs
    .map((p, i) => {
      const y = 46 + i * barH;
      const w201 = ((p.rays201 / maxVal) * 380).toFixed(1);
      const w801 = ((p.scaled801 / maxVal) * 380).toFixed(1);
      return `<text x="16" y="${y + 13}" font-size="11" fill="#152c2b">${escapeXml(p.id)}</text><rect x="110" y="${y}" width="${w201}" height="9" rx="2" fill="#0b5e50"/><rect x="110" y="${y + 10}" width="${w801}" height="9" rx="2" fill="#528b7f"/><text x="500" y="${y + 13}" font-size="10.5" fill="#516663">${p.rays201} / ${p.scaled801.toFixed(1)}</text>`;
    })
    .join('');
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${height}" font-family="system-ui,sans-serif"><rect width="${width}" height="${height}" fill="#fafbf9"/><text x="16" y="22" font-size="13" font-weight="700" fill="#152c2b">${escapeXml(title)}</text><text x="110" y="37" font-size="10" fill="#0b5e50">■ 201 луч</text><text x="180" y="37" font-size="10" fill="#528b7f">■ 801 луч (норм. к 201)</text>${rows}</svg>`;
}
