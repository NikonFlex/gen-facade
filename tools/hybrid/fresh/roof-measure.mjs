import assert from 'node:assert/strict';
export function checkWindows(expected,actual){
  assert.deepStrictEqual(actual,expected);
}
export const target=r=>r.id+'@'+(r.wall??'house');
const minus=(a,b)=>[...a.keys()].filter(k=>!b.has(k));
export function diff(left,right){
  const applied=log=>log.filter(r=>r.status==='applied');
  const keys=log=>new Map(applied(log).map(r=>[target(r),r.count]));
  const ids=log=>new Set(applied(log).map(r=>r.id));
  const l=keys(left),r=keys(right);
  return {lost:minus(l,r),gained:minus(r,l),
    resized:[...l.keys()].filter(k=>r.has(k)&&l.get(k)!==r.get(k)),
    idLost:minus(ids(left),ids(right)),idGained:minus(ids(right),ids(left))};
}

// Both drawings use metres with the same ground datum.
export function align(pair){
  const pattern=/viewBox="([^"]+)"/;
  const boxes=pair.map(svg=>svg.match(pattern)[1].split(' ').map(Number));
  const x=Math.min(...boxes.map(b=>b[0])),y=Math.min(...boxes.map(b=>b[1]));
  const w=Math.max(...boxes.map(b=>b[0]+b[2]))-x;
  const h=Math.max(...boxes.map(b=>b[1]+b[3]))-y;
  return pair.map(svg=>svg.replace(pattern,'viewBox="'+[x,y,w,h].join(' ')+'"'));
}
