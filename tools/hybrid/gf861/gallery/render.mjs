import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { elevation21, generate, sheet } from '../../fresh/synth/core.mjs';
import { planSvg } from '../../fresh/arch34/planDraw.mjs';
import { plotImage } from '../../fresh/synth/orientation.mjs';
import { load } from '../../fresh/world33/cases.mjs';
import { DEFAULT_SITE } from '../../gf5/measure.mjs';

let cachedLib = null;

export function getStudioLib() {
  if (!cachedLib) {
    cachedLib = load(DEFAULT_SITE).lib;
  }
  return cachedLib;
}

export function sha256(text) {
  return createHash('sha256').update(text).digest('hex');
}

function writeOnce(filePath, content) {
  if (!existsSync(filePath)) {
    writeFileSync(filePath, content, 'utf8');
  }
}

function fallbackPlanSvg(house) {
  const pts = house?.plan?.pts;
  if (!Array.isArray(pts) || pts.length < 3) {
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 160"><rect width="240" height="160" fill="#f5f7f4"/><text x="120" y="84" text-anchor="middle" font-family="system-ui" font-size="13" fill="#556a66">План недоступен</text></svg>';
  }
  const xs = pts.map((p) => p[0]);
  const ys = pts.map((p) => p[1]);
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys);
  const pad = Math.max(maxX - minX, maxY - minY, 4) * 0.18;
  const vb = `${minX - pad} ${-(maxY + pad)} ${maxX - minX + pad * 2} ${maxY - minY + pad * 2}`;
  const poly = pts.map(([x, y]) => `${x},${-y}`).join(' ');
  const labels = pts
    .map(([x, y], i) => {
      const [nx, ny] = pts[(i + 1) % pts.length];
      return `<text x="${(x + nx) / 2}" y="${-(y + ny) / 2}" font-size="${pad * 0.55}" text-anchor="middle" dominant-baseline="central" fill="#006655">${i + 1}</text>`;
    })
    .join('');
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${vb}"><polygon points="${poly}" fill="#e1ede6" stroke="#284b47" stroke-width="${pad * 0.05}"/>${labels}</svg>`;
}

export function renderPlanSvg(h, house) {
  if (h && h.c && h.c.plot) {
    return plotImage(h);
  }
  return fallbackPlanSvg(house);
}

export function createSvgCache(svgDir) {
  mkdirSync(svgDir, { recursive: true });
  // Two-level cache: inputKey avoids repeating expensive generate() for identical inputs;
  // hashCache deduplicates files when distinct inputs render identical SVG bytes.
  const inputCache = new Map();
  const hashCache = new Map();
  let written = 0;
  let generatedCount = 0;
  let cacheHits = 0;

  function renderProject(project, house) {
    const inputKey = JSON.stringify(project.input);
    if (inputCache.has(inputKey)) {
      cacheHits += 1;
      return inputCache.get(inputKey);
    }

    const lib = getStudioLib();
    const h = generate(lib, structuredClone(project.input));
    generatedCount += 1;
    const sheetSvg = sheet(h);
    const hash = sha256(sheetSvg);
    if (hashCache.has(hash)) {
      const existing = hashCache.get(hash);
      inputCache.set(inputKey, existing);
      return existing;
    }

    const shortHash = hash.slice(0, 16);
    const sheetRel = `svg/${shortHash}-sheet.svg`;
    const planRel = `svg/${shortHash}-plan.svg`;
    const sheetPath = join(svgDir, `${shortHash}-sheet.svg`);
    const planPath = join(svgDir, `${shortHash}-plan.svg`);
    if (!existsSync(sheetPath)) written += 1;
    writeOnce(sheetPath, sheetSvg);
    if (!existsSync(planPath)) written += 1;
    writeOnce(planPath, renderPlanSvg(h, house));

    const walls = h.walls.map((wall, idx) => {
      const rel = `svg/${shortHash}-w${idx}.svg`;
      const path = join(svgDir, `${shortHash}-w${idx}.svg`);
      if (!existsSync(path)) written += 1;
      writeOnce(path, elevation21(h, wall));
      return rel;
    });

    const floors = (house.plan?.floors ?? []).map(({floor}) => {
      const file = shortHash + '-floor-' + floor + '.svg';
      writeOnce(join(svgDir, file), planSvg(house.plan, h, floor));
      written += 1;
      return 'svg/' + file;
    });
    const entry = { hash, shortHash, sheet: sheetRel, plan: planRel, walls, floors, wallCount: h.walls.length };
    hashCache.set(hash, entry);
    inputCache.set(inputKey, entry);
    return entry;
  }

  function renderDefaultPlan(house, slug) {
    const rel = `svg/plan-${slug}.svg`;
    const path = join(svgDir, `plan-${slug}.svg`);
    if (!existsSync(path)) {
      let svg = '';
      if (house?.project?.input) {
        try {
          const lib = getStudioLib();
          const h = generate(lib, structuredClone(house.project.input));
          svg = renderPlanSvg(h, house);
        } catch {
          svg = fallbackPlanSvg(house);
        }
      } else {
        svg = fallbackPlanSvg(house);
      }
      writeOnce(path, svg);
      written += 1;
    }
    return rel;
  }

  return {
    renderProject,
    renderDefaultPlan,
    stats: () => ({
      uniqueSheets: hashCache.size,
      generatedCount,
      cacheHits,
      filesWritten: written,
    }),
  };
}
