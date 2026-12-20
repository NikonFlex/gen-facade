// DevBrowser, с диска при отключённой сети. Сигнатуры из measured-gallery.json.
const page=await browser.getPage('offline-files');
const expected={
 lev2:'e7d3721819bad14ee633cf1fff11db7bf22e8f23128e3084e921df41d319de43',
 lev3:'da12307666f2fdd8c5893a65b7f4420fc7665f590accb65e5d248c5ddab813c5',
 cottage:'5a4370f99f4d371eb337c2270f14f24521c8d7c465b9656303f9a1012b56f228'
};
await page.setCacheEnabled(false);
await page.setOfflineMode(true);
try{
 for(const width of [390,1390]){
  await page.setViewport({width,height:900});
  await page.goto('file:///root/dev/gen-facade-hybrid/tmp/hybrid/fresh/portable/models.html');
  await page.waitForSelector('#marks button',{timeout:10000});
  console.log(await page.evaluate(async expected=>{
   const el=id=>document.getElementById(id);
   const ok=(v,msg)=>{if(!v)throw Error(msg)};
   const checkFile=async name=>{
    const url=el('download').href;
    ok(url.startsWith('data:model/gltf-binary;base64,'),'встроенная модель');
    const blob=await(await fetch(url)).arrayBuffer();
    const hash=await crypto.subtle.digest('SHA-256',blob);
    const hex=Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,'0')).join('');
    ok(hex===expected[name],name);
   };
   let checked=0;
   for(const name of ['lev2','lev3']){
    el(name).click();await checkFile(name);
    for(const mark of el('marks').children){
     mark.click();
     ok(el('current').textContent.includes(mark.textContent),'связь с ведомостью');
     ok(el('sample').value===mark.textContent,'марка');
     ok(document.body.scrollWidth<=innerWidth,'ширина');
     checked++;
    }
    const canvas=el('canvas').querySelector('canvas');
    ok(canvas.width>0&&canvas.height>0&&canvas.getContext('webgl2'),'WebGL');
   }
   ok(checked===20,'число блоков');
   el('sample').value='W101';el('sample').dispatchEvent(new Event('change'));
   for(const [threshold,outer,inner] of [['50','1','15'],['75','0','0']]){
    el('fixed').click();el('threshold').value=threshold;el('threshold').dispatchEvent(new Event('change'));
    ok(el('outside').dataset.count===outer&&el('inside').dataset.count===inner,'условные высоты');
    el('actual').click();
    ok(el('outside').dataset.count==='15'&&el('inside').dataset.count==='15','ведомость');
   }
   el('draft').click();await checkFile('cottage');
   ok(!performance.getEntriesByType('resource').some(r=>/^https?:/.test(r.name)),'сеть');
   return {innerWidth,checked,models:Object.keys(expected)};
  },expected));
 }
}finally{await page.setOfflineMode(false)}
