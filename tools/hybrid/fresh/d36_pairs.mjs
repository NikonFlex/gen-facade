const local=[['top','middle'],['middle','low'],['top','low']];
const whole=[
 ['frames','sparse','dense'],['tone','chalk','timber'],['house','source','bottom'],
 ['house','center','free'],['frames','sparse','dense'],['tone','chalk','timber']
];
function shuffle(items,random){
 const copy=items.slice();
 for(let i=items.length-1;i>0;i--){
  const j=Math.floor(random()*(i+1));
  [copy[i],copy[j]]=[copy[j],copy[i]];
 }
 return copy;
}
function conditions(random,list){
 const rows=shuffle([0,1,2,...shuffle([0,1,2],random).slice(0,2)],random);
 const groups=rows.map(k=>['row',...local[k]]).concat([['house','source','free']],shuffle(whole,random));
 const gray=new Set();
 const grayRows=random()<.5?2:3;
 for(const [factor,count] of [['row',grayRows],['frames',1],['house',4-grayRows]]){
  const indices=groups.flatMap(([k],i)=>k===factor?[i]:[]);
  for(const id of shuffle(indices,random).slice(0,count))gray.add(id);
 }
 const sides=shuffle([...list,...list.map(i=>i+6)],random);
 return groups.map(([factor,left,right],id)=>{
  const flip=sides[id]<6,home=id%6+1;
  return {id,home,factor,a:flip?right:left,b:flip?left:right,flip,white:gray.has(id)};
 });
}
export function schedule(seed){
 let state=seed>>>0;
 function random(){
  state=(Math.imul(state,1664525)+1013904223)>>>0;
  return state/2**32;
 }
 const list=[0,1,2,3,4,5];
 const all=conditions(random,list);
 const ids=shuffle(list,random);
 const rest=shuffle(list,random);
 if(rest[0]===ids[5])rest.push(rest.shift());
 return ids.concat(rest.map(i=>i+6)).map(i=>{
  const id=i%6+6*((Number(i>=6)+Math.floor(seed/(2**(i%6)))%2)%2);
  return all[id];
 });
}
export function result(pair,code){
 if(['a','b'].includes(code))return pair[code];
 if(['tie','reject','skip'].includes(code))return null;
 throw Error('неизвестный ответ');
}
