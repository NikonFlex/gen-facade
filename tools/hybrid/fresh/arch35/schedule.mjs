// Shift the entire validated 3.5 schedule, keeping the per-slot attempt budget.
export function schedule(slots,start){
 const first=Number(start);
 if(!Number.isSafeInteger(first)||first<1||first>2**31-1-100*slots.length)throw Error('Неверное зерно');
 return slots.map(slot=>({...slot,seed:first+slot.seed-slots[0].seed}));
}
