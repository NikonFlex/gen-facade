// Plan rectangles [left, back, right, front], metres. The opening faces +Z.
import {writeFileSync,readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';

const bar=[-5,-4,5,0];
export const plans=[
 {id:'bar',name:'Прямой фасад',walls:[bar]},
 {id:'L',name:'Г-образный дом',walls:[bar,[-5,0,-1.25,4]]},
 {id:'U',name:'Двор между крыльями',walls:[bar,[-5,0,-2,4],[2,0,5,4]]},
 {id:'recess',name:'Ниша у выхода',walls:[bar,[-5,0,-1.5,1.5],[1.5,0,5,1.5]]},
 {id:'step',name:'Уступ этажа',walls:[bar],below:[[-5,-4,5,1.5]]},
 {id:'bridge',name:'Жилой мост',walls:[bar],below:[[-5,-4,-2,2],[2,-4,5,2]]}
];
function rotate(rect,turn){
 let [a,b,c,d]=rect;
 for(let i=0;i<turn;i++) [a,b,c,d]=[-d,a,-b,c];
 return [a,b,c,d];
}
function area([a,b,c,d],[x,y,X,Y]){
 return Math.max(0,Math.min(c,X)-Math.max(a,x))*Math.max(0,Math.min(d,Y)-Math.max(b,y));
}
export function decide(h,kind,width,depth,turn=0,offset=0){
 if(kind!=='exit')return 'noExit';
 const deck=rotate([offset-width/2,0,offset+width/2,depth],turn);
 const overlap=r=>area(deck,rotate(r,turn));
 if(h.walls.some(overlap))return 'collision';
 if(!h.below)return 'terrace';
 // Lower footprints in this fixture do not overlap one another.
 const sum=h.below.reduce((n,r)=>n+overlap(r),0);
 if(!sum)return 'balcony';
 return sum===width*depth?'roofDeck':'partial';
}

// Reference in the local frame. World rotation must not affect the answer.
export function oracle({id,kind,width,depth,offset=0}){
 const h=plans.find(p=>p.id===id);
 if(kind==='window')return 'noExit';
 const cells=new Set();
 const contains=(boxes,x,y)=>boxes.some(([a,b,c,d])=>a<x&&x<c&&b<y&&y<d);
 for(let x=-width/2+.125;x<width/2;x+=.25)for(let y=.125;y<depth;y+=.25){
  if(contains(h.walls,x+offset,y))return 'collision';
  cells.add(contains(h.below??[],x+offset,y));
 }
 if(!h.below)return 'terrace';
 if(cells.size===2)return 'partial';
 return cells.has(true)?'roofDeck':'balcony';
}
export function* cases(){
 for(const h of plans)for(const kind of ['exit','window'])for(const width of [2,3,4])
 for(const depth of [1,2])for(let turn=0;turn<4;turn++)
  yield {id:h.id,kind,width,depth,turn,result:decide(h,kind,width,depth,turn)};
}

export function* shifted(){
 for(const h of plans)for(const width of [2,3,4])for(const depth of [1,2])
 for(let offset=1-width/2;offset<=width/2-1;offset+=.25)
  yield {id:h.id,kind:'exit',width,depth,offset,result:decide(h,'exit',width,depth,0,offset)};
}

// A single plan, opening and orientation. Equal areas prefer the wider option.
export function choose(rows,type,request){
 if(!['terrace','balcony','roofDeck'].includes(type))return null;
 const direction=request==='large'?-1:1;
 return rows.filter(r=>r.result===type).sort((a,b)=>
  direction*(a.width*a.depth-b.width*b.depth)||b.width-a.width||Math.abs(a.offset??0)-Math.abs(b.offset??0))[0]??null;
}

function selections(rows){
 return plans.flatMap(h=>['exit','window'].flatMap(kind=>{
  const options=rows.filter(r=>r.id===h.id&&r.kind===kind&&!r.turn);
  return ['terrace','balcony','roofDeck'].flatMap(type=>['small','large'].map(request=>{
   const r=choose(options,type,request);
   return [h.id,kind,type,request,r?.width??'-',r?.depth??'-'].join('\t');
  }));
 }));
}

function writeTables(){
 const rows=[...cases()];
 const more=[...shifted()];
 writeFileSync('docs/hybrid/d38-shift.tsv',[Object.keys(more[0]),...more.map(Object.values)]
  .map(r=>r.join('\t')).join('\n')+'\n');
 const keys=Object.keys(rows[0]);
 writeFileSync('docs/hybrid/d38.tsv',[keys,...rows.map(r=>keys.map(k=>r[k]))]
  .map(r=>r.join('\t')).join('\n')+'\n');
 writeFileSync('docs/hybrid/d38-choice.tsv',
  ['id\tkind\ttype\trequest\twidth\tdepth',...selections(rows)].join('\n')+'\n');
 const template=readFileSync(new URL('d38.html',import.meta.url),'utf8');
 writeFileSync('tmp/hybrid/fresh/D38.html',template.replace('/*DATA*/',
  JSON.stringify({plans,more,rows:rows.filter(r=>!r.turn)})));
}

if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href)writeTables();
