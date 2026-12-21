import library from '../synth/library.json' with {type:'json'};
import {compound27} from '../synth/roof27.mjs';
import * as previous from '../arch34/roof.mjs';

const radians=Math.PI/180;
const [minRise,maxRise]=library.limits.rise;
const names={cross:'Перекрёстная',half:'Полувальмовая',shift:'Асимметричная двускатная'};
const reasons={
 cross:'Два конька одинаковой высоты пересекаются над центром дома.',
 half:'Верхушки обоих щипцов срезаны торцевыми скатами.',
 shift:'Конёк смещён от середины фасада. У скатов разный уклон.'
};

function priority(style,c){
 if([1,2,14,24].includes(style))return ['flat','shed','hip'];
 if([3,5,6,7,12].includes(style)&&c.plan!=='bar'||style===3)return ['shed','flat','hip'];
 if([21,23].includes(style)&&c.plan==='court')return ['flat','hip'];
 if([9,15].includes(style))return ['half','gable','hip'];
 if([12,18].includes(style))return ['cross','gable','hip'];
 if(style===10)return ['shift','gable','hip'];
 if([11,16,20,23].includes(style))return ['hip','gable'];
 return ['gable','hip','shed'];
}

function target(style,roof){
 if(roof==='flat')return 0;
 if(roof==='shed')return 8;
 if(style===20)return 15;
 if([8,19,21,22,23].includes(style))return 21;
 return [4,7,9,15].includes(style)?33:27;
}

function allowed(c,key){
 if(['flat','shed','hip'].includes(key))return true;
 if(c.plan!=='bar'||c.width>c.depth)return false;
 if(key==='half'&&c.decor?.forbid?.includes(123))return false;
 if(key==='cross'&&c.depth>1.2*c.width)return false;
 return !['cross','half'].includes(key)||!c.points;
}

// With a unit rise the slope of each facet is the reciprocal of its horizontal run.
function distance(c,key){
 if(key==='flat')return 0;
 if(key==='shed')return c.depth;
 if(key==='shift')return c.width*.56;
 if(key!=='hip')return c.width/2;
 if(c.plan==='bar')return Math.min(c.width,c.depth)/2;
 const pts=(c.points??library.plans[c.plan].points).map(([x,y])=>[x*c.width,y*c.depth]);
 const {groups}=compound27(pts,{...c,rise:1},0);
 const [a,b]=groups[0][0];
 return 1/Math.hypot(a,b);
}

export function roofChoices(c,style){
 return priority(style,c).filter(k=>allowed(c,k)).map(key=>{
  const roof=['cross','shift','half'].includes(key)?'gable':key;
  const form=['half','cross'].includes(key)?key:roof==='hip'&&c.plan!=='bar'?'compound':null;
  const run=distance(c,key),pitch=target(style,roof);
  const height=run*Math.tan(pitch*radians);
  const rise=Math.max(minRise,Math.min(maxRise,+height.toFixed(3)));
  const oversize=height>maxRise||roof==='shed'&&height>(c.level??library.defaults.level)/2;
  return {key,roof,form,pitch,run,rise,oversize};
 }).sort((a,b)=>Number(a.oversize)-Number(b.oversize));
}

export function roofInput(input,style){
 const c=structuredClone(input),pick=roofChoices(c,style)[0];
 c.roof=pick.roof;
 c.rise=pick.rise;
 c.ridgeAt=pick.key==='shift'?.44:.5;
 c.fold=0;
 delete c.gableForm;
 if(pick.form)c.gableForm=pick.form;
 const trim=c.roof==='flat'?[127,128]:[109,111,116,117,118,119,120];
 if(c.roof==='gable')trim.push(110,112,113);
 if(pick.form==='half')trim.push(123);
 c.decor??={};
 const omit=[122,123,...(pick.form?[124,125,126,131,132]:[])];
 c.decor.items=[...new Set([...trim,...(c.decor.items??[]).filter(id=>!omit.includes(id))])];
 return c;
}

export function roofReport(h,style){
 const report=previous.roofReport(h),{c}=h;
 const key=c.gableForm??(c.roof==='gable'&&c.ridgeAt!==.5?'shift':c.roof);
 if(names[key]){
  report.label=names[key];
  report.explanation=report.label+' кровля. '+reasons[key];
 }
 if(key==='cross')report.valleys=4;
 const range=[Math.min(...report.angles),Math.max(...report.angles)].map(v=>v.toFixed(1));
 report.pitchText=[...new Set(range)].join('–');
 if(c.roof!=='flat')report.explanation+=' Подъём '+c.rise.toFixed(2)+' м, уклон '+report.pitchText+'°.';
 if(style)report.choices=roofChoices(c,style);
 return report;
}

export function roofSvg(h){
 if(h.roofForm?.kind==='cross'){
  const middle=[h.c.width/2,h.eaves+h.c.rise,-h.c.depth/2];
  const valleys=h.pts.map(([x,y])=>[[x,h.eaves,-y],middle]);
  h={...h,roofForm:{...h.roofForm,valleys}};
 }
 return previous.roofSvg(h,roofReport(h));
}
