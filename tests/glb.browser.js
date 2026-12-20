// DevBrowser. Импорт из экспортированного GLB после сборки модели обмера.
const p=await browser.getPage('glb-check');
await p.setViewport({width:980,height:740});
await p.setCacheEnabled(false);
await p.goto('http://127.0.0.1:18784/trace.html');
await p.waitForSelector('.entry');await p.click('#build');
await p.waitForFunction(()=>location.pathname.endsWith('workshop.html')&&document.querySelector('#window')?.options.length>0);
console.log(await p.evaluate(async()=>{
 const T=await import('./three.module.js');
 const {GLTFLoader}=await import('./GLTFLoader.js');
 const prev=URL.createObjectURL,click=HTMLAnchorElement.prototype.click;
 let blob;
 try{
  URL.createObjectURL=b=>{blob=b;return prev.call(URL,b)};
  HTMLAnchorElement.prototype.click=()=>{};
  await document.querySelector('#glb').onclick();
 }finally{URL.createObjectURL=prev;HTMLAnchorElement.prototype.click=click}
 const bytes=await blob.arrayBuffer();
 const node=await(await fetch('cottage.glb')).arrayBuffer();
 const a=new Uint8Array(node),b=new Uint8Array(bytes);
 if(a.length!==b.length||a.some((v,i)=>v!==b[i]))throw Error('Разные байты GLB');
 const {scene}=await new GLTFLoader().parseAsync(bytes,'');
 const box=new T.Box3().setFromObject(scene);
 const size=box.getSize(new T.Vector3()).toArray();
 const delta=size.map((x,i)=>Math.abs(x-[7,5.353+.125+.21,11][i]));
 if(Math.max(...delta)>2e-6)throw Error('Размер GLB '+size);
 if(!scene.userData.author.includes('Jiri Lev'))throw Error('Нет атрибуции');
 const center=box.getCenter(new T.Vector3());
 const camera=new T.OrthographicCamera(-7.8,7.8,5.89,-5.89,.1,90);
 camera.position.copy(center).add(new T.Vector3(22,9,-14));camera.lookAt(center);
 const sun=new T.DirectionalLight(0xfffaf3,2.1);
 sun.position.set(6,12,-7);
 scene.add(sun,new T.HemisphereLight(0xfffbf4,0xe2e4ff,1.9));
 scene.background=new T.Color('#f5f4ed');
 const out=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});
 out.setSize(980,740);
 document.body.replaceChildren(out.domElement);document.body.style='padding:0;margin:0';
 out.render(scene,camera);
 const digest=await crypto.subtle.digest('SHA-256',bytes);
 const hash=[...new Uint8Array(digest)].map(n=>n.toString(16).padStart(2,'0')).join('');
 sessionStorage.removeItem('gf783-trace-v1');
 return {size,bytes:bytes.byteLength,hash};
}));
