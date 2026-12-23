import {createHash} from 'node:crypto';
import {profiles21} from '../fresh/synth/styles21.mjs';
import {proposals} from '../fresh/synth/looks31.mjs';
import {ids as cuts} from '../fresh/synth/aperture21.mjs';

// Each production describes a family of three programs. No engine call here.
const rules=[
 ['свет, широкие окна',[3,5,20],'open','split'],
 ['тихие спальни, убрать окно к улице',[7,12,17],'quiet','remove'],
 ['минимализм, плоская крыша',[1,2,3],'open','shift'],
 ['классика, пилястры, карниз',[13,14,11],'balanced','shift'],
 ['дерево, много света',[4,6,8],'open','shift'],
 ['кирпич, укрыть спальни',[15,16,19],'quiet','shift'],
 ['строгий современный, односкатная',[2,1,18],'quiet','remove'],
 ['усадьба, камень и пилястры',[23,22,13],'open','split'],
 ['вилла, парный ритм',[21,24,9],'balanced','shift'],
];
const modern=new Set([1,2,3]);
const classic=new Set([11,13,14,22,23]);
const three=['wide','tall','narrow'];
const roofKits={flat:[127,128],shed:[109,110,111,116,117,118,119,120],
 hip:[109,111,116,117,118,119,120],gable:[109,110,111,112,113,116,117,118,119,120]};
const digits=rules.map((_,i)=>i+1);
const key=s=>createHash('sha256').update(s).digest('hex');
function shuffle(house,salt){
 const rank=i=>key('861/'+salt+'/'+house.id+'/'+i);
 return digits.slice().sort((a,b)=>rank(a).localeCompare(rank(b)));
}
export const randomDigits=house=>shuffle(house,'random').slice(0,3);

function operator(house,mode,op,index){
 const quiet=mode==='quiet',use=quiet?'bedroom':'living';
 const zones=house.plan.zones.filter(z=>z.use===use);
 const span=z=>z.to-z.from;
 const weight=z=>(quiet&&z.wall===0?10:0)+span(z);
 const z=zones.sort((a,b)=>weight(b)-weight(a))[0];
 const target={floor:z.floor,room:z.id,wall:z.wall,ordinal:0};
 if(op==='remove'&&zones.filter(v=>v.id===z.id).length>1)return {...target,op};
 if(op==='split'&&span(z)>=4)return {...target,op};
 return {...target,op:'shift',dx:index%2===0?.4:-.4};
}

function roofFor(c,id,index,j){
 const type=modern.has(id)?(index===6||j===1?'shed':'flat')
  :c.plan==='bar'&&j!==1?'gable':j===1&&!classic.has(id)?'shed':'hip';
 const form=type==='hip'&&c.plan!=='bar'?'compound':null;
 const rise={flat:.4,shed:1.15,hip:1.9,gable:2.6}[type];
 return {type,form,rise,ridgeAt:type==='gable'&&j===2?.44:.5};
}

function decoration(id,roof,j){
 const signature=classic.has(id)?[5,11,6,7,41,62,89]:modern.has(id)?[37,57,143]:[9,37,42,45];
 const kit=[...signature,...roofKits[roof.type],68,71+j,85+j,98+j,133+j,137+j,179+j];
 return {items:[...new Set(kit)],forbid:modern.has(id)?[...cuts,5,6,7,89]:[...cuts],
  density:4,roofPattern:modern.has(id)?'metal_roof':'tile_roof'};
}

function surfaces(c,id,j,look){
 const material=modern.has(id)?['plaster','concrete','slats'][j]
  :classic.has(id)?['plaster','ashlar','stone'][j]:look.material;
 const secondary=classic.has(id)?'stone':'wood';
 const finish=['plain','entry','base'][j];
 const bands=modern.has(id)&&!j?[{wall:0,from:0,to:c.width,bottom:0,top:.25,
  role:'plinth',material:'stone'}]:[];
 return {material,secondary,finish,bands,theme:look.theme};
}

function program(house,index,j){
 const [,styles,mode,op]=rules[index],id=styles[j],c=house.project.input;
 const look=proposals(profiles21[id-1])[index*3+j];
 const roof=roofFor(c,id,index,j);
 const composition=j===1?'balanced':mode;
 const rhythm=j===1||index===8?'paired':'regular';
 return {style:{id,variant:null},profile:three[j],...surfaces(c,id,j,look),roof,
  decor:decoration(id,roof,j),composition,rhythm,
  order:j===0?'observe':roof.type==='gable'?'gable':'entry',
  ops:j===2?[operator(house,mode,op,index)]:[]};
}

export function grammar(house){
 return shuffle(house,'menu').map((code,i)=>({digit:i+1,code,label:rules[code-1][0],
  programs:three.map((_,j)=>program(house,code-1,j))}));
}

export function choose(logits,used,count){
 if(logits.length!==10||!logits.every(Number.isFinite))throw Error('Нужны логиты десяти цифр');
 return digits.filter(i=>!used.includes(i)).sort((a,b)=>logits[b]-logits[a]||a-b).slice(0,count);
}

const labels=['bright','private','minimal','classic','sunny wood','private brick','modern','pillars','villa'];
export function promptFor(house,text,menu,feedback){
 const c=house.project.input;
 const frontBeds=c.rooms.filter(z=>z.use==='bedroom'&&z.wall===0).length;
 const context=house.outline+' '+c.floors+'F, street '+c.plot.front+'°, '+frontBeds+' bedrooms facing street, '+
  c.neighbours.length+' neighbors.';
 const options=menu.filter(m=>!feedback.some(f=>f.digit===m.digit));
 return [context,text,...feedback.map(f=>f.text),
  options.map(m=>m.digit+' '+labels[m.code-1]).join(' '),'Best facade? Digit:'].join('\n');
}
