import {readFileSync} from 'node:fs';
import {project24} from '../synth/project24.mjs';
import {catalog21} from '../synth/registry21.mjs';
import {example21} from '../synth/examples21.mjs';
import {samples30} from '../synth/samples30.mjs';
import {plots,styles} from '../synth/yard.mjs';
import {generate,pin21} from '../synth/core.mjs';

export function load(site){
 const html=readFileSync(site+'/index.html','utf8');
 const start='const lib=',i=html.indexOf(start),j=html.indexOf('};\n',i);
 if(i<0||j<0)throw Error('Не найдена библиотека студии 3.1');
 const lib=JSON.parse(html.slice(i+start.length,j+1));
 return {lib,cards:lib.houses};
}

function extra(lib){
 const bar={plan:'bar',grade:0,deck:'none',roof:'gable',width:12,depth:9,floors:2};
 const a=example21(109),locks=pin21(generate(lib,a),109);
 const minimum=Object.fromEntries(lib.lightExample.daylight.points.map(p=>[p.id,10]));
 return {
  light:{...lib.lightExample,canopy:true,lightGoal:{ratios:[.2,.5,.75],minimum}},
  ridge:{...bar,entryAt:.4,ridgeLock:{wall:0,anchor:'door'}},
  palette:{...lib.finishExample,paletteTarget:{roof:.35,trim:.15}},
  balance:{...lib.balanceExample,balanceGoal:{wall:0,offset:0,minContrast:.05}},
  roofTarget:{...bar,roofView:{azimuth:0,elevation:15,target:.25}},
  locks:{...a,decor:{locks,items:[120,145,146],roofPattern:'shingle_roof',forbid:[145]}},
  casing:{...bar,fixed:generate(lib,bar).walls.map(w=>w.openings),casing:'crown',casingFit:{scope:'window'}},
  line:{...lib.detailExample,grade:0,lineStudy:{wall:0,hide:['hatch']}},
  target:{...bar,entryGap:.3,order:'gable',rhythm:'paired',target:.17},
  wings:{...lib.wingExample,base:.6,passageSize:{minWidth:.7,minHeight:2},ridgeAt:.42},
  third:{...bar,floors:3},
  override:{...bar,decor:{density:2,items:[116,117,118,119,120,147,148],required:[109],
   forbid:[119],overrides:{109:{color:'#fedcba',wall:1}},families:{roof:4},
   kelvin:2700,intensity:2,roofPattern:'metal_roof'}}
 };
}

function demos(lib){
 const p=lib.context29['8-4'];
 const {input, yard}=p;
 const adjacent={id:'C',bounds:[21,0,26,10],top:6};
 const more={...input,plot:{...input.plot,streets:{front:[0],right:[1]}},
  sightlines:{floor:1,tolerance:.1,partitions:[]},
  daylight:{floor:1,step:.1,outdoor:10000,transmission:.7,sky:'overcast',
   points:[{id:'A',x:6,y:7,height:.85},{id:'B',x:6,y:4.5,height:.85}]},
  sunStudy:{latitude:60,longitude:30,utc:3,day:80,hours:[10,13,16],front:0,wall:2,deck:0,part:'none',step:.1},
  viewStudy:{wall:0,floor:1,eye:[3,2,1.55],deck:0,observers:lib.viewExample.viewStudy.observers}};
 return [
  ['neighbour','Сосед на юге · площадка № 3',input,{row:2}],
  ['clear','Та же площадка без соседа',{...input,neighbours:[]},{row:2}],
  ['pair','Две улицы и два соседа',{...more,neighbours:[...input.neighbours,adjacent]},{}],
  ['up','Сад с подъёмом',more,{grade:1}],
  ['down','Сад со спуском',more,{grade:-1}],
  ['road','Подход с препятствиями',lib.siteExample,{house:'bar-2-0-1'}],
 ].map(([id,title,body,y])=>({id,title,group:'Окружение',kind:'G1',data:{...p,input:body,yard:{...yard,...y}}}));
}

export function cases(site,{lib,cards}){
 const rows=demos(lib);
 const add=(series,id,data,kind='I1',title=id)=>rows.push({id:series+'-'+id,group:series,kind,title,data});
 for(const row of JSON.parse(readFileSync(site+'/gallery/projects.json'))){
  const p=JSON.parse(decodeURIComponent(row.href.split('#gf25=')[1]));
  add('gallery',row.id,p,'G1',row.label+' · '+row.id);
 }
 for(const [id,p] of Object.entries(lib.context29))add('context29',id,p,'G1');
 add('support','27',lib.support27,'G1','Крыло и четыре стойки');
 const house=cards.find(c=>c.input.plan==='bar'&&c.input.floors===1&&!c.locked).id;
 const base=project24(cards,new URLSearchParams({house}));
 for(const [i,p] of plots.entries())for(const [j,g] of styles.entries())for(const grade of [0,1,-1]){
  const input={plan:'bar',width:12,depth:8,grade:0,deck:'none',floors:1};
  const yard={...base,garden:String(j),plot:i,grade};
  add('matrix',[i,j,grade].join('-'),{version:'2.5',input,yard,camera:[.52,.8,1],focus:false},
   'G1',p.name+' · '+g.name+' · '+grade);
 }
 for(const [id,v] of Object.entries(lib.functional28))add('functional28',id,v);
 for(const [i,[name,v]] of samples30.entries())add('samples30',String(i),v,'I1',name);
 for(const [k,v] of Object.entries(lib))if(k.endsWith('Example'))add('catalog',k,v);
 for(const [id,,,label] of catalog21)add('decor',String(id),example21(id),'I1',id+' · '+label);
 for(const [id,v] of Object.entries(extra(lib)))add('extra',id,v);
 return JSON.parse(JSON.stringify({rows,defaults:lib.defaults,plots:plots.map(p=>p.name),
  gardens:styles.map(s=>s.name),catalog:catalog21,limits:lib.limits}));
}
