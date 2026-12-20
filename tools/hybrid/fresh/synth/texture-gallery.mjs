import {readFileSync,writeFileSync} from 'node:fs';
import {generate,wallImage} from './core.mjs';
import assert from 'node:assert/strict';
const lib=JSON.parse(readFileSync(process.argv[2]));
const data=[];
const image=h=>'data:image/svg+xml;base64,'+Buffer.from(wallImage(h,h.walls[0])).toString('base64');
for(const material of Object.keys(lib.materials)){
 for(const composition of ['quiet','legacy']){
  const c={plan:'bar',roof:'flat',deck:'none',grade:0,composition,material,theme:15};
  const a=generate(lib,c),b=generate(lib,{...c,texture:false});
  assert.deepEqual(a.walls,b.walls);
  assert.deepEqual(a.colors,b.colors);
  const drawn=!!a.material.svg;
  const flat=image(b),pattern=image(a);
  assert.equal(pattern!==flat,drawn);
  const name=lib.materials[material].title??lib.materialNames[material]??material;
  data.push({material,name,composition,drawn,flat,pattern,count:a.walls[0].openings.length});
 }
}
const template=readFileSync(new URL('./textures.html',import.meta.url),'utf8');
writeFileSync(process.argv[3],template.replace('/*DATA*/',JSON.stringify(data)));
