// Explicit study faces in D35, zero-based indices. No matching row in house 6.
export const targets={
 1:[0,3,0],2:[0,2,0],3:[0,0,0],4:[0,0,3.2],5:[2,0,0]
};
export const rowLabels={top:'Верх ряда',middle:'Центр ряда',low:'Низ ряда'};
const toMm=x=>Math.round(x*1000);
function select(h,[part,face,base]){
 return h.parts[part].rows[face].filter(o=>o[5]==='window'&&o[2]>=base&&o[2]<base+3.2)
  .sort((a,b)=>a[0]-b[0]);
}
export function observe(h,target){
 const base=target[2];
 return select(h,target).map(o=>[o[2]-base,o[3]-base]);
}
function reshape(h,key,amplitude){
 const target=targets[h.id],x=structuredClone(h),row=select(x,target);
 const pattern={3:[1,-2,1],4:[1,-1,-1,1],5:[1,-1.5,1,-1.5,1]}[row.length];
 if(!pattern||row.some(o=>o[1]!==row[0][1]))throw Error('нужен ряд равной ширины');
 const center=toMm(target[2])+1500;
 row.forEach((o,i)=>{
  const change=pattern[i]*amplitude;
  const height=toMm(o[3]-o[2])+change;
  const offset={top:-1,middle:0,low:1}[key]*change/2;
  o[2]=(center+offset-height/2)/1000;
  o[3]=(center+offset+height/2)/1000;
 });
 delete x.cards;
 delete x.idea;
 return x;
}
export function series(h,amplitude=140){
 if(!targets[h.id])return {};
 return Object.fromEntries(Object.keys(rowLabels).map(key=>[key,reshape(h,key,amplitude)]));
}
export function diagnose(row,tolerance=0){
 if(row.length<2)return {choice:'few'};
 const range=a=>Math.round((Math.max(...a)-Math.min(...a))*1e6)/1000;
 const spans={top:range(row.map(o=>o[1])),middle:range(row.map(([b,t])=>(b+t)/2)),
  low:range(row.map(o=>o[0]))};
 const matches=Object.keys(spans).filter(key=>spans[key]<=tolerance);
 const choice=matches.length>1?'ambiguous':matches[0]??'other';
 return {...spans,choice};
}
