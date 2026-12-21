import source from '../tools/hybrid/fresh/synth/library.json' with {type:'json'};
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {generate,geometryOnly} from '../tools/hybrid/fresh/synth/core.mjs';
import {restyle,styleDiff,STYLE_KEYS} from '../tools/hybrid/fresh/synth/restyle.mjs';
const lib=structuredClone(source);
lib.materials=Object.fromEntries(["brick","slats","wood","plaster"].map(name=>[name,{title:name}]));
lib.themes=[
 {colors:{main:'#ffffff',roof:'#000000',trim:'#ff0000',accent:'#555555',plinth:'#999999'},accent_trim:'#994411'},
 {colors:{main:'#e8e0d0',roof:'#334455',trim:'#224466',accent:'#776655',plinth:'#888888'},accent_trim:'#663311'},
 {colors:{main:'#dddddd',roof:'#112233',trim:'#445566',accent:'#998877',plinth:'#777777'},accent_trim:'#552200'}
];
const bar=generate(lib,{plan:'bar',theme:0,material:'brick',deck:'none'});
const house=generate(lib,{...lib.roomExample,theme:0,material:'brick',deck:'none'});
const rows=h=>h.walls.map(w=>w.openings);
const zone={wall:0,from:0,to:7.5,bottom:0,top:3.2,role:'accent',material:'brick'};
const reverseKeys=value=>{
 if(Array.isArray(value))return value.map(reverseKeys);
 if(value&&typeof value==='object'){
  const out={};
  for(const k of Object.keys(value).reverse())out[k]=reverseKeys(value[k]);
  return out;
 }
 return value;
};
test('D95 · restyle применяет белый список отделки и сохраняет дом',()=>{
 const style={theme:1,colors:{main:'#123456'},material:'plaster',secondary:'wood',texture:false,finish:'plain',bands:[zone],casing:'board'};
 const settings=restyle(house,style);
 for(const k of STYLE_KEYS)assert.ok(Object.hasOwn(settings,k),k);
 assert.equal(settings.theme,1);
 assert.deepEqual(settings.colors,{...house.c.colors,main:'#123456'});
 assert.equal(settings.material,'plaster');
 assert.equal(settings.secondary,'wood');
 assert.equal(settings.texture,false);
 assert.equal(settings.finish,'plain');
 assert.deepEqual(settings.bands,[zone]);
 assert.equal(settings.casing,'board');
 assert.equal(house.c.theme,0);
 assert.deepEqual(house.c.colors,{});
 assert.equal(house.c.fixed,null);
 const after=generate(lib,settings);
 assert.deepEqual(rows(after),rows(house));
 assert.deepEqual(after.brief.roles,house.brief.roles);
 assert.deepEqual(after.c.bands,[zone]);
 assert.equal(after.c.theme,1);
 assert.equal(after.colors.main,'#123456');
 assert.equal(after.c.material,'plaster');
 const diff=styleDiff(house,after);
 assert.equal(diff.ok,true);
 assert.deepEqual(diff.deviations,[]);
 assert.equal(diff.summary.total,0);
});
test('D95 · restyle отклоняет размеры, окна, переплёт и роли',()=>{
 const style={width:19,depth:14,floors:1,level:4,roof:'flat',rise:4,profile:'band',pitch:1.9,plan:'cut',seed:999,
  fixed:[],keep:[],grid:'thirds',roles:['street','street','street','street'],rooms:[],target:.5,coverRatio:.3,
  ridgeAt:.3,composition:'legacy',order:'gable',entryAt:.2,theme:1,material:'plaster'};
 for(const key of Object.keys(style))if(!STYLE_KEYS.includes(key))assert.throws(()=>restyle(bar,{[key]:style[key]}),/оформлен/);
 const settings=restyle(bar,{theme:1,material:'plaster'});
 assert.equal(settings.fixed.length,bar.walls.length);
 assert.deepEqual(settings.fixed,rows(bar));
 assert.notDeepEqual(settings.fixed,[]);
 assert.deepEqual(settings.roles,bar.brief.roles);
 assert.notDeepEqual(settings.roles,style.roles);
 assert.equal(settings.theme,1);
 assert.equal(settings.material,'plaster');
 const after=generate(lib,settings);
 assert.deepEqual(rows(after),rows(bar));
 assert.deepEqual(after.brief.roles,bar.brief.roles);
 assert.ok(bar.brief.roles.includes('blank'));
 assert.equal(after.c.grid,bar.c.grid);
 assert.equal(after.c.fixed.length,after.walls.length);
 assert.equal(styleDiff(bar,after).ok,true);
});
test('D95 · paletteTarget не подменяется темой и цветами стиля',()=>{
 const h=generate(lib,{theme:0,finish:'base',floors:1,roof:'flat',deck:'none',paletteTarget:{trim:0}});
 const selected=h.metrics.finishes.palette.selected;
 assert.notEqual(selected,h.c.theme);
 const settings=restyle(h,{theme:2,colors:{main:'#ff00ff',trim:'#00ff00'},material:'plaster'});
 assert.equal(settings.theme,h.c.theme);
 assert.deepEqual(settings.colors,h.c.colors);
 assert.equal(settings.material,'plaster');
 assert.deepEqual(settings.paletteTarget,{trim:0});
 const after=generate(lib,settings);
 assert.equal(after.c.theme,h.c.theme);
 assert.equal(after.metrics.finishes.palette.selected,selected);
 assert.equal(after.colors.main,h.colors.main);
 assert.equal(after.colors.trim,h.colors.trim);
 assert.notEqual(after.colors.main,'#ff00ff');
 assert.equal(styleDiff(h,after).ok,true);
});
test('D95 · casingFit и lightGoal сохраняют выбранные параметры',()=>{
 const fit=generate(lib,{...bar.c,fixed:rows(bar),roles:bar.brief.roles,rhythm:bar.brief.rhythm,casingFit:{scope:'window'}});
 assert.ok(fit.metrics.casingFit);
 const trimmed=restyle(fit,{casing:'crown',material:'plaster'});
 assert.equal(trimmed.casing,fit.c.casing);
 assert.deepEqual(trimmed.casingFit,fit.c.casingFit);
 assert.equal(trimmed.material,'plaster');
 const fitted=generate(lib,trimmed);
 assert.deepEqual(fitted.metrics.casingFit.items.map(i=>i.casing),fit.metrics.casingFit.items.map(i=>i.casing));
 assert.equal(styleDiff(fit,fitted).ok,true);
 const example=lib.lightExample;
 const light=geometryOnly(lib,{...example,theme:0,material:'brick',canopy:true,
  lightGoal:{ratios:[.3,1,.6],minimum:Object.fromEntries(example.daylight.points.map((p,i)=>[p.id,[125,10,20][i]]))}});
 assert.ok(light.c.coverRatio<1);
 const tuned=restyle(light,{theme:1,material:'plaster'});
 for(const k of ['coverRatio','lightGoal','daylight','rise','ridgeAt'])assert.deepEqual(tuned[k],light.c[k],k);
 assert.equal(tuned.theme,1);
 assert.equal(tuned.material,'plaster');
 const relit=generate(lib,tuned);
 assert.equal(relit.c.coverRatio,light.c.coverRatio);
 assert.equal(styleDiff(light,relit).ok,true);
});
test('D95 · styleDiff ловит отклонения инвариантов и не зависит от порядка ключей',()=>{
 const styled=generate(lib,restyle(bar,{theme:1,texture:false}));
 const clean=styleDiff(bar,styled);
 assert.equal(clean.ok,true);
 assert.equal(clean.summary.ok,true);
 assert.equal(clean.summary.total,0);
 assert.deepEqual(clean.summary.categories,{task:0,geometry:0,openings:0,roles:0,glass:0,rooms:0});
 assert.equal(styleDiff(bar,reverseKeys(styled)).ok,true);
 const wide=generate(lib,{...bar.c,width:14,depth:10});
 const d1=styleDiff(bar,wide);
 assert.equal(d1.ok,false);
 assert.equal(d1.summary.ok,false);
 assert.equal(d1.summary.total,d1.deviations.length);
 for(const cat of ['task','geometry','openings'])assert.ok(d1.summary.categories[cat]>0,cat);
 const byPath=Object.fromEntries(d1.deviations.map(x=>[x.path,x]));
 assert.equal(byPath['task.width'].before,12);
 assert.equal(byPath['task.width'].after,14);
 assert.equal(byPath['task.depth'].after,10);
 assert.ok(d1.deviations.some(x=>x.category==='geometry'&&x.path.startsWith('geometry.')));
 assert.ok(d1.deviations.some(x=>x.category==='openings'&&x.path.startsWith('openings[')));
 const wall=0,index=house.walls[wall].openings.findIndex(o=>o.kind==='window');
 const rowsWithMorePanes=h=>h.walls.map((w,wi)=>wi===wall?w.openings.map((o,oi)=>oi===index?{...o,panes:o.panes+1}:o):w.openings);
 const paned=generate(lib,{...restyle(house,{theme:1}),fixed:rowsWithMorePanes(house)});
 const d2=styleDiff(house,paned);
 assert.ok(d2.summary.categories.glass>0);
 assert.ok(d2.deviations.some(x=>x.path===`glass.panes[${wall}][${index}]`&&
  x.before===house.walls[wall].openings[index].panes&&x.after===house.walls[wall].openings[index].panes+1));
 assert.equal(d2.summary.categories.openings,0);
 assert.equal(d2.summary.categories.geometry,0);
 const other=generate(lib,{...restyle(bar,{theme:1}),roles:['street','side','garden','side']});
 const d3=styleDiff(bar,other);
 assert.ok(d3.summary.categories.roles>0);
 assert.ok(d3.deviations.some(x=>x.path==='roles.walls[1]'&&x.before==='blank'&&x.after==='side'));
 const fake=reverseKeys(house);
 fake.c.rooms[0].use='bedroom';
 fake.c.rooms[0].glassTarget=.3;
 const d4=styleDiff(house,fake);
 assert.equal(d4.ok,false);
 assert.ok(d4.deviations.some(x=>x.path==='rooms.rooms[0].use'&&x.after==='bedroom'));
 assert.ok(d4.deviations.some(x=>x.path==='rooms.rooms[0].glassTarget'&&x.after===.3));
 assert.equal(d4.summary.categories.task,0);
});
test('D95 · закрепление стены переходит в полное, неизвестный план отличается от пустого',()=>{
 const partial=generate(lib,{...bar.c,keep:[{wall:0,openings:bar.walls[0].openings}],sightlines:{floor:1,partitions:null,tolerance:.1}});
 const settings=restyle(partial,{texture:false});
 assert.deepEqual(settings.keep,[]);
 const after=generate(lib,settings);
 assert.equal(styleDiff(partial,after).ok,true);
 after.c.sightlines.partitions=[];
 assert.equal(styleDiff(partial,after).ok,false);
 assert.equal(partial.c.sightlines.partitions,null);
});
test('D95 · сброс ручных цветов, автоподбор и неизменная тема при смене рамы',()=>{
 const h=generate(lib,{...bar.c,colors:{main:'#abcdef'}});
 assert.deepEqual(restyle(h,{theme:1}).colors,{});
 assert.deepEqual(restyle(h,{colors:{}}).colors,{});
 assert.deepEqual(restyle(h,{casing:'board'}).colors,h.c.colors);
 const x=generate(lib,{...h.c,balanceGoal:{wall:0,offset:0,minContrast:0}});
 assert.equal(restyle(x,{theme:1}).theme,h.c.theme);
 assert.throws(()=>restyle(x,{themes:1}),/оформлен/);
});
