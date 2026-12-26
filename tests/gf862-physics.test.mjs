import assert from 'node:assert/strict';
import test from 'node:test';
import {
  INTERVAL_STATUS,
  THRESHOLDS,
  classifyIntervalThreshold,
  evaluateLegacyPhysicalSwitch,
  evaluatePhysicalOutcomes,
  evaluatePhysicalReaction,
  normalizeRayCount,
} from '../tools/hybrid/gf862/physics/judge.mjs';
import {
  renderHeightCurveSvg,
  renderOverlapDiagramSvg,
  renderRayDensitySvg,
} from '../tools/hybrid/gf862/physics/svg.mjs';

function trial(slot, { full = true, eligible = true, light = 300, privacy = 20, hash = `h${slot}` } = {}) {
  return {
    slot,
    full,
    eligible,
    light,
    privacy,
    result: { ok: true, hash },
  };
}

test('q04-style improvement without sacrificing light counts as reaction, while legacy rejects it', () => {
  const lightRec = trial(1, { light: 352.4, privacy: 38, hash: 'a' });
  const privRec = trial(2, { light: 352.4, privacy: 0, hash: 'b' });

  const reaction = evaluatePhysicalReaction(lightRec, privRec);
  assert.equal(reaction.reacted, true);
  assert.equal(reaction.mode, 'privacy_gain_no_sacrifice');
  assert.equal(reaction.privacyGain, 38);
  assert.equal(reaction.lightGain, 0);

  // Old criterion required BOTH light - priv >= 10 AND privGain >= 10.
  assert.equal(evaluateLegacyPhysicalSwitch(lightRec, privRec, true), false);
});

test('light gain >= 10 without sacrificing privacy counts as reaction', () => {
  const lightRec = trial(1, { light: 275, privacy: 12 });
  const privRec = trial(2, { light: 260, privacy: 12 });

  const reaction = evaluatePhysicalReaction(lightRec, privRec);
  assert.equal(reaction.reacted, true);
  assert.equal(reaction.mode, 'light_gain_no_sacrifice');
  assert.equal(reaction.lightGain, 15);
  assert.equal(reaction.privacyGain, 0);
  assert.equal(evaluateLegacyPhysicalSwitch(lightRec, privRec, true), false);
});

test('classic trade-off satisfies both new reaction and legacy criterion', () => {
  const lightRec = trial(1, { light: 310, privacy: 18 });
  const privRec = trial(2, { light: 265, privacy: 5 });

  assert.equal(evaluatePhysicalReaction(lightRec, privRec).reacted, true);
  assert.equal(evaluatePhysicalReaction(lightRec, privRec).mode, 'both_gains');
  assert.equal(evaluateLegacyPhysicalSwitch(lightRec, privRec, true), true);
});

test('non-full recommendations never count as fulfillment or reaction (q11 bug guard)', () => {
  const lightRec = trial(1, { full: false, light: 215.7, privacy: 35 });
  const privRec = trial(2, { full: false, light: 180.0, privacy: 10 });

  assert.equal(evaluatePhysicalReaction(lightRec, privRec).reacted, false);
  const outcomes = evaluatePhysicalOutcomes(
    { trials: [lightRec], portfolio: [1] },
    { trials: [privRec], portfolio: [2] },
    true,
  );
  assert.equal(outcomes.fulfilled, false);
  assert.equal(outcomes.reacted, false);
  assert.equal(outcomes.hasPairs, false);
  assert.equal(outcomes.legacyPhysical, false);
});

test('shared project fulfilling both briefs counts as fulfilled without forcing fake sacrifice', () => {
  const shared = trial(1, { full: true, light: 300, privacy: 10, hash: 'same' });
  const outcomes = evaluatePhysicalOutcomes(
    { trials: [shared], portfolio: [1] },
    { trials: [shared], portfolio: [1] },
    false,
  );
  assert.equal(outcomes.fulfilled, true);
  assert.equal(outcomes.sharedProject, true);
  assert.equal(outcomes.reacted, false);
  assert.equal(outcomes.hasPairs, false);
});

test('interval threshold classifies PASS / FAIL / QUERY strictly', () => {
  assert.equal(THRESHOLDS.livingMin, 150);
  assert.equal(THRESHOLDS.otherMin, 100);
  assert.equal(THRESHOLDS.livingBrief, 250);

  assert.equal(classifyIntervalThreshold(260, 310, 250), INTERVAL_STATUS.PASS);
  assert.equal(classifyIntervalThreshold(250, 280, 250), INTERVAL_STATUS.PASS);
  assert.equal(classifyIntervalThreshold(180, 249.9, 250), INTERVAL_STATUS.FAIL);
  assert.equal(classifyIntervalThreshold(210, 270, 250), INTERVAL_STATUS.QUERY);
  assert.equal(classifyIntervalThreshold(210, 250, 250), INTERVAL_STATUS.QUERY);
});

test('ray normalization scales 801 samples accurately to 201 scale', () => {
  assert.equal(normalizeRayCount(0, 801, 201), 0);
  assert.equal(normalizeRayCount(801, 801, 201), 201);
  assert.ok(Math.abs(normalizeRayCount(80, 801, 201) - (80 / 801) * 201) < 1e-12);
});

test('SVG helpers produce valid standalone SVG strings', () => {
  const curve = renderHeightCurveSvg({
    title: 'q04 test',
    points: [
      { label: 'bare', lux: 380 },
      { label: 'base', lux: 352.4 },
      { label: '+1.5m', lux: 300 },
      { label: '+3.0m', lux: 234.3 },
    ],
    thresholds: [150, 250],
  });
  assert.match(curve, /^<svg xmlns="http:\/\/www\.w3\.org\/2000\/svg"/);
  assert.match(curve, /q04 test/);

  const overlap = renderOverlapDiagramSvg({
    title: 'Overlap',
    rays: [
      { rayId: 0, blockers: ['n1', 'n2'], weight: 12.5 },
      { rayId: 1, blockers: ['n1'], weight: 10 },
    ],
  });
  assert.match(overlap, /Overlap/);

  const density = renderRayDensitySvg({
    title: '201 vs 801',
    pairs: [{ id: 'q04', rays201: 38, scaled801: 37.8 }],
  });
  assert.match(density, /201 vs 801/);
});
