import {execFileSync} from 'node:child_process';
import {test,assert} from './gf21-fixtures.mjs';
import inputs from './functional28.json' with {type:'json'};

const {GF24,THREE28}=process.env;
const studio=`
import json
from pathlib import Path
from os import environ
from tools.hybrid.fresh.synthetic import assemble, integrated_catalog
base = Path(environ['GF24'])
lib = integrated_catalog(json.loads((base/'catalog.json').read_text()), base/'houses.json')
print(assemble(lib, Path(environ['THREE28']), studio25=True))
`;

async function exportHouse([name,input]){
 const {T,model,generate,lib,GLTFExporter,release}=window.test28;
 const h=generate(lib,input),group=await model(T,h,{ground:false});
 const data=await new GLTFExporter().parseAsync(group,{binary:true});
 const size=new DataView(data).getUint32(12,true);
 const json=JSON.parse(new TextDecoder().decode(new Uint8Array(data,20,size)));
 const glass=json.nodes.filter(n=>n.extras?.decor?.glass).map(n=>n.name);
 const hits=[];
 if(name==='secondLight'){
  group.updateMatrixWorld(true);
  for(const y of [1,h.c.level,5]){
   const ray=new T.Raycaster(new T.Vector3(.5,y,-10),new T.Vector3(0,0,1),0,7);
   hits.push(ray.intersectObjects(group.children).map(x=>x.object.name));
  }
 }
 release(group);
 return {meshes:json.meshes.length,glass,hits};
}

test('Сборка студии, GLB и луч через стекло на обоих этажах и между ними',
 {skip:!GF24||!THREE28},async()=>{
 const {chromium}=await import(process.env.PLAYWRIGHT28??'playwright');
 const html=execFileSync('python3',['-c',studio],{encoding:'utf8',maxBuffer:10*1024*1024});
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM28,args:['--enable-unsafe-swiftshader']});
 try{
  const page=await browser.newPage();
  const api='window.test28={T,model,generate,lib,GLTFExporter,release};';
  await page.setContent(html.replace('import {editor21}',api+'\nimport {editor21}'),{timeout:90000});
  await page.waitForFunction(()=>window.test28!==undefined);
  for(const entry of Object.entries(inputs)){
   const result=await page.evaluate(exportHouse,entry);
   assert.ok(result.meshes>0,entry[0]);
   if(entry[0]!=='secondLight')continue;
   assert.equal(result.glass.length,2);
   for(const hit of result.hits)assert.deepEqual(hit,[result.glass[0]]);
  }
 }finally{await browser.close()}
});
