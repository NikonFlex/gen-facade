import { pathToFileURL } from 'node:url';
import { briefs, makeHouse, slots as v1Slots } from '../panel.mjs';

export { briefs, makeHouse };

export const slots = v1Slots.slice(0, 12).map((s, i) => ({
  ...s,
  block: i % 4,
  seed: 1861000 + i * 100,
  id: 'q' + String(i + 1).padStart(2, '0'),
}));

export const trainSlots = [
  { ...v1Slots[0], block: 0, seed: 2861000, id: 'u01' },
  { ...v1Slots[8], block: 8 % 4, seed: 2861800, id: 'u02' },
];

const MAX_OFFSET = 64;

export function emitProposals(selectedSlots, maxOffset = MAX_OFFSET) {
  console.log(JSON.stringify({ briefs }));
  for (const slot of selectedSlots) {
    for (let i = 0; i < maxOffset; i += 1) {
      try {
        console.log(JSON.stringify(makeHouse(slot, i)));
      } catch (e) {
        if (e.constructor !== Error) throw e;
        console.log(JSON.stringify({ id: slot.id, seed: slot.seed + i, reason: e.message }));
      }
    }
  }
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  const isTrain = process.argv.includes('--train');
  emitProposals(isTrain ? trainSlots : slots);
}
