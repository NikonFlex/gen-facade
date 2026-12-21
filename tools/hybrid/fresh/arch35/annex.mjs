import {mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {load} from '../world33/cases.mjs';
import {scene} from '../world33/scene.mjs';
import {check31} from '../synth/check31.mjs';
import {link25} from '../synth/project25.mjs';
import {conflicts} from '../arch34/audit.mjs';

export function extend(atlas){
 const read=name=>JSON.parse(readFileSync(atlas+'/houses/h04/'+name+'.json'));
 const project=read('project'),c=project.input;
 const wing={wall:3,from:.8,to:3.8,depth:4,floors:1,roof:'shed',rise:.55};
 const {wall,from,to,depth}=wing;
 const host=c.rooms.find(z=>z.floor===1&&z.wall===wall&&z.use==='living');
 if(!host||host.from>=from||host.to<=to)throw Error('Пристройка вне гостиной');
 c.wings=[wing];
 c.rooms=c.rooms.flatMap(z=>z===host?[{...z,to:from},{...z,from:to}]:[z]);
 c.rooms.push(...[depth,to-from,depth].map((span,i)=>({wall:4+i,from:0,to:span,id:'1-annex',
  floor:1,use:'living',floorArea:depth*(to-from),optional:true})));
 c.roles.push('garden','side','street');
 c.sightlines={floor:1,tolerance:.1,goal:'observe',partitions:read('plan').floors[0].partitions,
  joins:[{wall,doors:[{from:1,to:2,bottom:0,top:2.1}]}]};
 project.camera=[-1.85,.44,.88];
 return project;
}

export function checkWing({geometry:h,garden}){
 const review=check31(h),block=h.blocks[0],pass=h.metrics.wingLinks.floors[0];
 if(!garden||!block||block.floors!==1||h.c.floors!==2)throw Error('Нужны сад и низкое крыло');
 if(pass.count!==1||pass.windows.length)throw Error('Проверьте проход в крыло');
 if(conflicts(h,h.c.rooms).length)throw Error('Проём вне комнаты');
 const area=h.storeys[0].area-h.storeys[1].area;
 const rooms=h.metrics.rooms.filter(r=>r.id==='1-annex');
 if(rooms.length!==1||!rooms[0].windows)throw Error('Нет окна в крыле');
 return {source:'h04',training:false,area,passages:pass.count,passage:pass.passages[0],
  wing:block,windows:rooms[0].windows,allOpenings:review.openings,garden:garden.style};
}

function publish(studio,atlas,out){
 const {lib}=load(studio),project=extend(atlas);
 const {svg,observed}=scene(lib,lib.houses,'G1',project);
 const summary=checkWing(observed);
 const html=`<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>GenFacade 3.5 · Пристройка со стороны сада</title>
<style>body{margin:4vw auto;padding:0 5%;max-width:1060px;background:#f6f5ee;color:#153837;font:17px/1.5 system-ui}
a{color:#076858}h1{font:2em Georgia}b{color:#a44925}img{width:100%;margin-top:24px}
nav{display:flex;align-items:center;gap:18px;flex-wrap:wrap}
nav a:first-child{background:#076858;color:white;padding:10px 18px;border-radius:8px;text-decoration:none}</style>
<a href="../">← К галерее 3.5</a>
<h1>Пристройка со стороны сада</h1>
<p><b>Отдельный опыт · вне серии 48.</b> Взяли двухэтажный барнхаус № 04 из атласа 3.4.
К гостиной добавили одноэтажное крыло площадью ${summary.area} м². У него три окна и собственный скат,
который понижается от дома на 55 см. Вход из гостиной через проём 1 × 2,1 м.</p>
<nav><a href="../studio/${link25(project)}">Открыть в 3D ↗</a>
<a href="project.json" download>Проект 2.5</a><a href="summary.json">Проверка</a></nav>
<a href="sheet.svg"><img src="sheet.svg" alt="Развёртки семи стен дома с пристройкой"></a></html>`;
 mkdirSync(out);
 for(const [name,value] of Object.entries({'project.json':project,'summary.json':summary,'sheet.svg':svg,'index.html':html}))
  writeFileSync(out+'/'+name,typeof value==='string'?value:JSON.stringify(value,null,2));
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url)publish(...process.argv.slice(2));
