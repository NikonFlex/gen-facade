const groups=[[1,2,3,12],[4,5,6,7],[8,9,10,11],[13,14,15,16],[17,18,19,20],[21,22,23,24]];
const seed=35177;

function shuffled(){
 let state=seed;
 return values=>{
  const a=[...values];
  for(let i=a.length-1;i>0;i--){
   state=(Math.imul(state,1664525)+1013904223)>>>0;
   const j=Math.floor(state/2**32*(i+1));
   [a[i],a[j]]=[a[j],a[i]];
  }
  return a;
 };
}

export function schedule(rows){
 if(rows.length!==48||['id','hash','image'].some(k=>new Set(rows.map(r=>r[k])).size!==48))
  throw Error('Нужны 48 разных домов');
 const shuffle=shuffled(),positions=shuffle(Array.from({length:24},(_,i)=>i%4));
 const questions=groups.flatMap(group=>shuffle(group).map((style,i)=>{
  const floors=i<2?1:2;
  const row=rows.find(r=>r.style===style&&r.floors===floors);
  if(!row||!/^h\d{2}$/.test(row.id)||row.image!=='images/'+row.id+'.webp')throw Error('Неполная серия');
  const {id,hash,image}=row,options=shuffle(group.filter(n=>n!==style));
  options.splice(positions.pop(),0,style);
  return {id,hash,image,style,floors,options};
 }));
 return shuffle(questions);
}

export function valid(qs,picks){
 return Array.isArray(picks)&&picks.length<=qs.length&&
  picks.every((value,i)=>value===null||qs[i].options.includes(value));
}

export function report(qs,picks){
 if(!valid(qs,picks)||picks.length!==24)throw Error('Нужны ответы на все 24 вопроса');
 const answers=qs.map(({id,hash,imageHash,style,floors,options},i)=>
  ({id,hash,imageHash,style,floors,options,choice:picks[i]}));
 return {version:'gf35-blind-v1',seed,answers,
  matches:answers.filter(a=>a.choice===a.style).length,
  unknown:answers.filter(a=>a.choice===null).length};
}
