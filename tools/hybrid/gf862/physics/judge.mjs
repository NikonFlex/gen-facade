export const INTERVAL_STATUS = Object.freeze({
  PASS: 'PASS',
  FAIL: 'FAIL',
  QUERY: 'QUERY',
});

export const THRESHOLDS = Object.freeze({
  livingMin: 150,
  otherMin: 100,
  livingBrief: 250,
  streetGate: 47,
  privateBrief: 20,
});

const DEFAULT_EPS = 1e-8;
const DEFAULT_MIN_GAIN = 10;

export function normalizeRayCount(clearCount, sourceCount, targetCount = 201) {
  if (!Number.isFinite(clearCount) || !Number.isFinite(sourceCount) || sourceCount <= 0) {
    throw new Error(`Invalid ray counts: clear=${clearCount}, source=${sourceCount}`);
  }
  return (clearCount / sourceCount) * targetCount;
}

export function classifyIntervalThreshold(luxLow, luxHigh, threshold) {
  if (!Number.isFinite(luxLow) || !Number.isFinite(luxHigh) || !Number.isFinite(threshold)) {
    throw new Error(`Non-finite interval threshold check: [${luxLow}, ${luxHigh}] vs ${threshold}`);
  }
  if (luxLow >= threshold) return INTERVAL_STATUS.PASS;
  if (luxHigh < threshold) return INTERVAL_STATUS.FAIL;
  return INTERVAL_STATUS.QUERY;
}

function recommendedTrial(task) {
  if (!task || !Array.isArray(task.portfolio) || task.portfolio.length === 0) return null;
  const slot = task.portfolio[0];
  return (task.trials ?? []).find((t) => t.slot === slot) ?? null;
}

function hasFullTrial(task) {
  return Boolean(task && Array.isArray(task.trials) && task.trials.some((t) => t.full === true));
}

// Legacy gf#861 physical switch (analysis/report.py:49-55): requires BOTH light and privacy deltas >= 10.
export function evaluateLegacyPhysicalSwitch(lightRec, privRec, changed) {
  return Boolean(
    changed &&
      lightRec &&
      privRec &&
      lightRec.full === true &&
      privRec.full === true &&
      lightRec.light - privRec.light >= DEFAULT_MIN_GAIN &&
      lightRec.privacy - privRec.privacy >= DEFAULT_MIN_GAIN,
  );
}

// Fixed gf#862 reaction criterion: requires both recommendations to be full,
// no sacrifice in either metric, and >= 10 gain in privacy OR >= 10 lx gain in light.
export function evaluatePhysicalReaction(
  lightRec,
  privRec,
  { minGain = DEFAULT_MIN_GAIN, eps = DEFAULT_EPS } = {},
) {
  if (!lightRec || !privRec || lightRec.full !== true || privRec.full !== true) {
    return {
      reacted: false,
      mode: 'not_both_full',
      lightGain: null,
      privacyGain: null,
      noSacrifice: false,
    };
  }
  const lightGain = Number((lightRec.light - privRec.light).toFixed(8));
  const privacyGain = Number((lightRec.privacy - privRec.privacy).toFixed(8));
  const noSacrifice = lightGain >= -eps && privacyGain >= -eps;
  const bigLight = lightGain >= minGain - eps;
  const bigPrivacy = privacyGain >= minGain - eps;
  let mode = 'none';
  if (noSacrifice && bigLight && bigPrivacy) mode = 'both_gains';
  else if (noSacrifice && bigPrivacy) mode = 'privacy_gain_no_sacrifice';
  else if (noSacrifice && bigLight) mode = 'light_gain_no_sacrifice';
  return {
    reacted: mode !== 'none',
    mode,
    lightGain,
    privacyGain,
    noSacrifice,
  };
}

// Separates fulfillment (shared project allowed), reaction (non-sacrificing gain),
// portfolio alternatives (>=2 on both briefs), and the legacy criterion.
export function evaluatePhysicalOutcomes(lightTask, privTask, changed) {
  const lightRec = recommendedTrial(lightTask);
  const privRec = recommendedTrial(privTask);
  const lightFull = hasFullTrial(lightTask);
  const privFull = hasFullTrial(privTask);
  const fulfilled = lightFull && privFull;
  const lightHash = lightRec?.result?.hash ?? null;
  const privHash = privRec?.result?.hash ?? null;
  const sharedProject = Boolean(fulfilled && lightHash && privHash && lightHash === privHash);
  const reaction = evaluatePhysicalReaction(lightRec, privRec);
  const hasPairs =
    (lightTask?.portfolio?.length ?? 0) >= 2 && (privTask?.portfolio?.length ?? 0) >= 2;
  const legacyPhysical = evaluateLegacyPhysicalSwitch(lightRec, privRec, changed);
  return {
    fulfilled,
    sharedProject,
    reacted: reaction.reacted,
    reactionMode: reaction.mode,
    lightGain: reaction.lightGain,
    privacyGain: reaction.privacyGain,
    hasPairs,
    legacyPhysical,
  };
}
