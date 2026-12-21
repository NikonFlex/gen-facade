import {test,assert,lib as base} from './gf21-fixtures.mjs';
import {generate} from '../tools/hybrid/fresh/synth/core.mjs';
import {pin21} from '../tools/hybrid/fresh/synth/decor21.mjs';
import {recommend28} from '../tools/hybrid/fresh/synth/compat28.mjs';

const lib={...base,materials:{stone:{},slats:{}},themes:[{colors:{
 main:'#eeeeee',trim:'#221122',accent:'#994422',plinth:'#443333',roof:'#333333'}}]};
const house=(items,extra={})=>({plan:'bar',floors:1,width:12,depth:9,seed:783,grade:0,
 deck:'terrace',theme:0,grid:'fan',profile:'tall',composition:'balanced',rhythm:'regular',
 roof:'hip',rise:1.376,casing:'plain',secondary:'stone',entryAt:.5,canopy:true,span:4.56,
 projection:1.8,level:3.2,decor:{items},...extra});

function check(input,id,removed=[]){
 const before=structuredClone(input);
 const rows=recommend28(lib,input);
 assert.deepEqual(input,before);
 assert.deepEqual(rows,recommend28(lib,input));
 const row=rows.find(r=>r.id===id);
 assert.deepEqual(row.skips,generate(lib,input).decor.log.filter(r=>r.id===id));
 assert.deepEqual(row.removed,removed);
 assert.ok(row.patch,JSON.stringify(row));
 const next=generate(lib,{...input,...row.patch});
 assert.ok(next.decor.log.some(r=>r.id===id&&r.status==='applied'));
 return row;
}
test('переплёт, крыша и навес проверяются по отдельности',()=>{
 for(const id of [49,53])assert.deepEqual(check(house([id]),id).patch,{grid:'clear'});
 assert.deepEqual(check(house([127]),127).patch,{roof:'flat'});
 assert.deepEqual(check(house([70]),70).patch,{canopy:false});
 assert.deepEqual(recommend28(lib,house([49],{grid:'clear'})),[]);
});
test('ширина учитывает раму, после расширения мешает полотно 60',()=>{
 const row=check(house([60,62]),62,[60]);
 assert.equal(row.patch.keep[0].openings.find(o=>o.kind==='entry').width,1.56);
 assert.match(row.reason,/1.22.*1.56/);
});
test('все последовательные конфликты, без удаления соседних деталей',()=>{
 check(house([91,95,94],{floors:2,deck:'both',roof:'gable',casing:'board',span:5.52,canopy:false}),94,[91,95]);
 check(house([93,97]),97,[93]);
 check(house([90,98]),98,[90]);
 check(house([65,90,98,30,36,140,144]),140,[90,98]);
 check(house([75,70],{canopy:false,deck:'none'}),70,[75]);
});
test('защищённые проёмы, запреты и фиксации сохраняются',()=>{
 const input=house([62]),fixed=generate(lib,input).walls.map(w=>w.openings);
 for(const extra of [{fixed},{keep:[{wall:0,openings:fixed[0]}]}]){
  const [row]=recommend28(lib,{...input,...extra});
  assert.equal(row.patch,null);
  assert.match(row.reason,/закреп/i);
 }
 const conflict=house([93,97]);
 conflict.decor.locks=pin21(generate(lib,conflict),93);
 assert.equal(recommend28(lib,conflict)[0].patch,null);
 delete conflict.decor.locks;
 conflict.decor.required=[93];
 assert.equal(recommend28(lib,conflict)[0].patch,null);
 input.decor.forbid=[62];
 assert.equal(recommend28(lib,input)[0].reason,'Явный запрет');
});
