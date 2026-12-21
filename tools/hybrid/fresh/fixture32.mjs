import assert from 'node:assert/strict';
import {mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {catalog} from './pool32.mjs';
import {generate,sheet} from './synth/core.mjs';

const [site,source,out]=process.argv.slice(2);
if(!out)throw Error('node fixture32.mjs SITE31 SOURCE OUT');
const {input}=JSON.parse(readFileSync(source+'/parameters.json'));
const windowAt=u=>({kind:'window',u,width:1.5,b:.9,t:2.4,panes:2});
const fixed=[14,10,14,10].map(length=>[windowAt(2.5),windowAt(length-2.5)]);
fixed[0].splice(1,0,{kind:'entry',u:7,width:.9,b:0,t:2.3,panes:1});
const options={...input,entryAt:.5,decor:null,decks:[],deck:'none',fixed};
const house=generate(catalog(site),options);
assert.deepEqual(house.walls.map(w=>w.openings),fixed);
assert.equal(house.c.material,'plaster');
assert.deepEqual([house.c.width,house.c.depth,house.c.level,house.c.base],[14,10,3,.45]);
const brief={plinth:'plaster',main:'plaster',fixed};
const text='Одноэтажный дом. Односкатная крыша. Всего окон 8.';
mkdirSync(out,{recursive:true});
for(const [name,value] of Object.entries({house,brief}))
 writeFileSync(out+'/'+name+'.json',JSON.stringify(value)+'\n');
writeFileSync(out+'/studio.svg',sheet(house));
writeFileSync(out+'/description.txt',text+'\n');
