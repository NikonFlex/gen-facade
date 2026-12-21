import {frame,glassArea} from './details.mjs';
import {requireRule as check} from './rules.mjs';
const keys=['wall','floor','u','ratio','shift','centerHeight','preserve'];
const eps=1e-6;
// Analytic counterfactual: one window, opening or clean-glass area fixed, frame of the house kept.
export function proportions(h,opts){
 check(h&&h.c&&Array.isArray(h.walls),'Нужен результат geometryOnly');
 check(opts&&typeof opts==='object'&&!Array.isArray(opts),'Нужен объект пропорций');
 for(const k of Object.keys(opts))check(keys.includes(k),'Неизвестный параметр '+k);
 const {wall,floor,u,ratio,preserve='opening'}=opts,c=h.c;
 const shift=opts.shift??0;
 check(['opening','glass'].includes(preserve),'preserve: только opening или glass');
 check(Number.isFinite(ratio)&&ratio>0,'ratio должно быть положительным числом');
 check(Number.isFinite(shift),'shift должно быть конечным числом');
 check(Number.isInteger(wall)&&wall>=0&&wall<h.walls.length,'Нет стены '+wall);
 const w=h.walls[wall];
 check(Number.isInteger(floor)&&floor>=1&&floor<=(w.floors??c.floors),'Нет этажа '+floor);
 check(Number.isFinite(u),'u должно быть конечным числом');
 const base=(floor-1)*c.level,matches=[];
 for(const [i,o] of w.openings.entries())
  if(o.kind==='window'&&Math.floor(o.b/c.level)===floor-1&&Math.abs(o.u-u)<=eps)matches.push(i);
 check(matches.length===1,'Нужно ровно одно окно на стене, этаже и оси u');
 const index=matches[0],o=w.openings[index];
 const centerHeight=opts.centerHeight??((o.b+o.t)/2-base);
 check(Number.isFinite(centerHeight),'centerHeight должно быть конечным числом');
 let width,height;
 if(preserve==='opening'){
  const area=o.width*(o.t-o.b);
  width=Math.sqrt(area/ratio);
  height=ratio*width;
 }else{
  const {edge,bar}=frame,cuts=h.detail.cuts.length;
  const cw=2*edge+(o.panes-1)*bar,ch=2*edge+cuts*bar,glass=glassArea(o,h.detail);
  const sum=ch+ratio*cw;
  width=(sum+Math.sqrt(sum*sum-4*ratio*(cw*ch-glass)))/(2*ratio);
  height=ratio*width;
 }
 const opening={...o,u:o.u+shift,b:base+centerHeight-height/2,t:base+centerHeight+height/2,width};
 const fixed=h.walls.map(x=>structuredClone(x.openings));
 fixed[wall][index]=opening;
 check(!c.casingFit,'Перед опытом снимите подбор наличников');
 const theme=h.metrics.finishes?.palette.selected??c.theme;
 check(h.metrics.finishes||!(c.paletteTarget||c.balanceGoal),'Для фиксации темы нужен каталог');
 check(!c.lightGoal&&!(c.roofView&&Object.hasOwn(c.roofView,'target')),'Перед опытом снимите подбор навеса и высоты крыши');
 check([width,height,opening.u,opening.b,opening.t].every(Number.isFinite)&&width>0&&height>0,'Недопустимый размер окна');
 return {...structuredClone(c),theme,paletteTarget:null,balanceGoal:null,roles:[...h.brief.roles],rhythm:h.brief.rhythm,keep:[],fixed};
}
