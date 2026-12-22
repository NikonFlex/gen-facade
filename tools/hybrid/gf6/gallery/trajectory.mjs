import { STEP_OUTCOMES, classifyStepOutcome } from './schema.mjs';

const PALETTE = ['#145e52', '#b27b1c', '#5b6d8a', '#8c527a', '#3b7a57', '#a6431c'];

function seriesForMethod(house, methodId) {
  const steps = house.runs?.[methodId] || [];
  const pts = [{ step: 0, score: house.base.score, outcome: STEP_OUTCOMES.BASE }];
  for (let i = 0; i < steps.length; i++) {
    pts.push({ step: i + 1, score: steps[i].score, outcome: classifyStepOutcome(steps[i]) });
  }
  return pts;
}

export function renderTrajectorySvg(container, house, methods, activeMethod, activeStep, onStepClick) {
  const width = 560;
  const height = 160;
  const pad = { l: 42, r: 22, t: 18, b: 30 };
  const plotW = width - pad.l - pad.r;
  const plotH = height - pad.t - pad.b;

  const allSeries = methods.map((m, idx) => ({
    id: m.id,
    label: m.label,
    color: m.id === activeMethod ? '#145e52' : PALETTE[(idx + 1) % PALETTE.length],
    pts: seriesForMethod(house, m.id),
  }));

  const maxStep = Math.max(3, ...allSeries.map((s) => s.pts.length - 1));
  const scores = allSeries.flatMap((s) => s.pts.map((p) => p.score));
  const minY = Math.min(0, ...scores);
  const maxY = Math.max(10, ...scores) * 1.12;
  const spanY = Math.max(1, maxY - minY);

  const mapX = (step) => pad.l + (step / maxStep) * plotW;
  const mapY = (val) => pad.t + plotH - ((val - minY) / spanY) * plotH;

  const gridLines = [0, 0.5, 1].map((t) => {
    const val = minY + spanY * t;
    const y = mapY(val).toFixed(1);
    return `
      <line x1="${pad.l}" y1="${y}" x2="${width - pad.r}" y2="${y}" class="traj-grid"/>
      <text x="${pad.l - 6}" y="${Number(y) + 4}" class="traj-axis-y">${val.toFixed(0)}</text>
    `;
  });

  const xTicks = [];
  for (let s = 0; s <= maxStep; s++) {
    const x = mapX(s).toFixed(1);
    xTicks.push(`<text x="${x}" y="${height - 8}" class="traj-axis-x">${s === 0 ? 'Старт' : `Шаг ${s}`}</text>`);
  }

  const lines = [];
  for (const s of allSeries) {
    if (s.id === activeMethod) continue;
    const d = s.pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${mapX(p.step).toFixed(1)},${mapY(p.score).toFixed(1)}`).join(' ');
    lines.push(`<path d="${d}" class="traj-line-bg" stroke="${s.color}"/>`);
  }

  const active = allSeries.find((s) => s.id === activeMethod) || allSeries[0];
  const activePath = active.pts
    .map((p, i) => `${i === 0 ? 'M' : 'L'}${mapX(p.step).toFixed(1)},${mapY(p.score).toFixed(1)}`)
    .join(' ');
  lines.push(`<path d="${activePath}" class="traj-line-active"/>`);

  const dots = active.pts.map((p) => {
    const x = mapX(p.step).toFixed(1);
    const y = mapY(p.score).toFixed(1);
    const isSel = p.step === activeStep ? ' is-selected' : '';
    return `
      <g class="traj-point outcome-${p.outcome}${isSel}" data-step="${p.step}" role="button" tabindex="0">
        <circle cx="${x}" cy="${y}" r="${p.step === activeStep ? 7 : 5}"/>
        <text x="${x}" y="${Number(y) - 10}" class="traj-val">${p.score.toFixed(1)}</text>
      </g>
    `;
  });

  container.innerHTML = `
    <svg class="traj-svg" viewBox="0 0 ${width} ${height}" preserveAspectRatio="xMidYMid meet">
      ${gridLines.join('')}
      ${xTicks.join('')}
      ${lines.join('')}
      ${dots.join('')}
    </svg>
  `;

  for (const pt of container.querySelectorAll('.traj-point')) {
    const stepNum = Number(pt.dataset.step);
    pt.addEventListener('click', () => onStepClick(stepNum));
  }
}
