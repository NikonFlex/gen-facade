// Render actual studio meshes in a temporary local copy. No network resources.
import {readFileSync,writeFileSync,mkdtempSync,rmSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {tmpdir} from 'node:os';
import {join} from 'node:path';

async function photograph({input,applied,study}){
 const {lib,generate,model,T,release}=window.study;
 const h=generate(lib,input);
 const group=await model(T,study?window.unpainted(lib,h):h);
 const actual=[...new Set(h.decor.log.filter(r=>r.status==='applied').map(r=>r.id))];
 if(JSON.stringify(actual)!==JSON.stringify(applied))throw Error('Studio and catalogue differ');
 const renderer=window.photo??=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});
 renderer.setSize(960,680);
 renderer.setClearColor(study?0xeeeeee:0xe4ebe8);
 Object.assign(renderer.shadowMap,{enabled:true,type:T.PCFSoftShadowMap});
 const scene=new T.Scene(),sun=new T.DirectionalLight(study?0xffffff:0xffefd9,2.4);
 sun.position.set(-12,23,15);
 sun.castShadow=true;
 Object.assign(sun.shadow.camera,{left:-22,right:22,top:22,bottom:-22,far:90});
 sun.shadow.mapSize.set(1536,1536);
 sun.shadow.normalBias=.018;
 scene.add(group,sun,new T.HemisphereLight(study?0xffffff:0xfffcf7,study?0xdddddd:0xdddddf,1.66));
 const camera=frame(T,group);
 renderer.render(scene,camera);
 const encoded=renderer.domElement.toDataURL('image/webp',.94).split(',')[1];
 release(group);
 sun.shadow.dispose();
 return encoded;
}
function unpainted(lib,h){
 const colors={main:'#ededed',accent:'#dedede',roof:'#777777',trim:'#555555',plinth:'#999999',glass:'#444444',door:'#777777'};
 const input={...h.c,colors,finish:'plain',texture:false,decor:null};
 const copy=window.study.generate(lib,input);
 if(JSON.stringify(h.walls.map(w=>w.openings))!==JSON.stringify(copy.walls.map(w=>w.openings)))throw Error('Study changed openings');
 copy.r={...copy.r,ground:'#c6c6c6'};
 return copy;
}
function frame(T,group){
 const camera=new T.OrthographicCamera(-1,1,1,-1,.1,250);
 camera.position.set(33,24,64);
 camera.lookAt(0,0,0);
 camera.updateMatrixWorld();
 group.updateMatrixWorld(true);
 const bounds=new T.Box3(),point=new T.Vector3(),matrix=new T.Matrix4();
 group.traverse(o=>{
  // The terrain patch extends beyond the facade. Frame only the architecture.
  if(!o.isMesh||o===group.children[1])return;
  matrix.multiplyMatrices(camera.matrixWorldInverse,o.matrixWorld);
  const a=o.geometry.getAttribute('position');
  for(let i=0;i<a.count;i++)bounds.expandByPoint(point.fromBufferAttribute(a,i).applyMatrix4(matrix));
 });
 const {x,y}=bounds.getCenter(point);
 const size=bounds.getSize(new T.Vector3()),aspect=960/680;
 const r=Math.max(size.y,size.x/aspect)*.58;
 Object.assign(camera,{left:x-r*aspect,right:x+r*aspect,bottom:y-r,top:y+r});
 camera.updateProjectionMatrix();
 return camera;
}
async function capture(browser,path,out,ids){
 const page=await browser.newPage();
 await page.route(/^https?:/,r=>r.abort());
 await page.goto(pathToFileURL(path).href);
 await page.waitForFunction(()=>window.study!==undefined);
 await page.evaluate('window.frame='+frame.toString());
 await page.evaluate('window.unpainted='+unpainted.toString());
 const {cards,study}=JSON.parse(readFileSync(join(out,'houses.json')));
 if(study)cards.push(...cards.map(r=>({...r,study:true,id:r.id+'-study'})));
 for(const row of cards){
  if(ids.length&&!ids.includes(row.id))continue;
  const bytes=Buffer.from(await page.evaluate(photograph,row),'base64');
  if(bytes.subarray(8,12).toString()!=='WEBP')throw Error(row.id);
  writeFileSync(join(out,row.id+'.webp'),bytes);
  console.log(row.id,bytes.length);
 }
}
const [, ,studio,out,...ids]=process.argv;
const playwright=await import(process.env.PLAYWRIGHT_MODULE||'playwright');
const {chromium}=playwright.default??playwright;
const browser=await chromium.launch({args:['--enable-unsafe-swiftshader']});
const dir=mkdtempSync(join(tmpdir(),'showcase-'));
try{
 const path=join(dir,'index.html'),marker='const showEditor21=';
 const html=readFileSync(studio,'utf8');
 if(!html.includes(marker))throw Error('Expected editor21 in studio bundle');
 writeFileSync(path,html.replace(marker,'window.study={lib,generate,model,T,release};'+marker));
 await capture(browser,path,out,ids);
}finally{
 await browser.close();
 rmSync(dir,{recursive:true,force:true});
}
