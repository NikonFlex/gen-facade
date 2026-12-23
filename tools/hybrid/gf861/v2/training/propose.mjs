import { pathToFileURL } from 'node:url';
import { briefs, makeHouse, slots as v1Slots } from '../../panel.mjs';

export { briefs, makeHouse };

export const distillSlots = [
  { ...v1Slots[0], block: 0, seed: 2861000, id: 'u01', firstOffset: 0, maxOffset: 256 },
  { ...v1Slots[8], block: 0, seed: 2861800, id: 'u02', firstOffset: 1, maxOffset: 256 },
  { ...v1Slots[4], block: 0, seed: 2861400, id: 'u03', firstOffset: 0, maxOffset: 1536 },
  { ...v1Slots[9], block: 0, seed: 2861900, id: 'u04', firstOffset: 0, maxOffset: 256 },
];

const MAX_OFFSET = 256;

export function emitDistillProposals(selectedSlots = distillSlots, maxOffset = MAX_OFFSET) {
  console.log(JSON.stringify({ briefs }));
  for (const slot of selectedSlots) {
    const start = slot.firstOffset ?? 0;
    const limit = slot.maxOffset ?? maxOffset;
    for (let i = start; i < limit; i += 1) {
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
  emitDistillProposals();
}
