// DevBrowser. Файлы только в памяти, искусственный рисунок, запрет сетевых отправок.
const page=await browser.getPage("trace-check");
await page.setViewport({width:1390,height:940});
await page.setCacheEnabled(false);
await page.goto('http://127.0.0.1:18784/trace.html');
await page.waitForSelector('.entry');
console.log(await page.evaluate(async()=>{
 const $=id=>document.getElementById(id);
 function check(v,msg){if(!v)throw Error(msg)}
 const value=(el,v)=>{el.value=v;el.dispatchEvent(new Event('change',{bubbles:true}))};
 function count(n){check(document.querySelectorAll('.entry').length===n,'Число проёмов '+n)}
 count(7);
 check(getComputedStyle($('upload')).display==='none','Двойная загрузка');
 let blob;
 const create=URL.createObjectURL;
 URL.createObjectURL=b=>{blob=b;return create.call(URL,b)};
 HTMLAnchorElement.prototype.click=()=>{};
 $('save').click();
 const saved=blob;
 const upload=async(id,file)=>{
  const t=new DataTransfer();
  t.items.add(file);$(id).files=t.files;await $(id).onchange({target:$(id)});
 };
 const canvas=document.createElement('canvas');
 canvas.width=1100;canvas.height=700;
 canvas.getContext('2d').strokeRect(50,50,1000,600);
 const img=await new Promise(r=>canvas.toBlob(r));
 await upload('upload',new File([img],'blank.png',{type:'image/png'}));
 await $('image').decode();count(0);
 await upload('json',new File([saved],'wrong.json'));
 check(!$('error').hidden,'Другой рисунок принят');
 const hit=(x,y)=>{
  const b=$('board').getBoundingClientRect();
  $('board').dispatchEvent(new MouseEvent('click',{clientX:b.x+x*b.width/1100,clientY:b.y+y*b.height/700}));
 };
 hit(50,50);hit(1050,650);
 hit(450,360);
 check(!$('error').hidden,'Не показана ошибка первого края');
 hit(150,50);hit(250,50);count(1);
 hit(220,50);hit(310,50);count(1);
 check(!$('error').hidden,'Не проверено пересечение');
 $('undo').click();
 $('more').click();hit(1050,250);hit(1050,350);count(2);
 $('kinds').children[1].click();hit(300,650);hit(400,650);count(3);
 value(document.querySelector('.entry input'),920);
 value($('top'),'W');value($('roof'),'vertical');
 $('save').click();
 const trace=await blob.text();
 $('clear').click();count(0);
 await upload('json',new File([trace],'right.json'));count(3);
 check($('error').hidden,'Ошибка загрузки');
 return [JSON.parse(trace).gaps.length,$('count').textContent];
}));
await page.click('#build');
await page.waitForFunction(()=>location.pathname.endsWith('workshop.html')&&document.querySelector('#window')?.options.length>0,{timeout:5000});
console.log(await page.evaluate(async()=>{
 const $=id=>document.getElementById(id);
 function check(v,msg){if(!v)throw Error(msg)}
 check($('project').value==='trace'&&$('mode').disabled,'Потерян обмер');
 check($('window').options.length===2&&$('model').querySelector('canvas'),'Нет объёма');
 let blob;
 const create=URL.createObjectURL;
 URL.createObjectURL=b=>{blob=b;return create.call(URL,b)};
 HTMLAnchorElement.prototype.click=()=>{};
 const save=async id=>{blob=null;$(id).click();return await blob.text()};
 $('scope').value='house';document.querySelector('[data-low="500"]').click();$('apply').click();
 const file=JSON.parse(await save('save'));
 check(file.trace.dimensions[0]===920&&!JSON.stringify(file).includes('data:image/'),'Рисунок или размер');
 check(file.project.record.changes.length===1,'Правка потеряна');
 const windows=file.project.rows.flatMap(r=>r.windows);
 check(windows.every(w=>w.low===.5)&&windows.some(w=>w.width===.92),'Отметки');
 const svg=await save('svg');
 check(!/NaN|undefined|Infinity/.test(svg)&&svg.includes('420mm'),'Лист');
 blob=null;
 await $('glb').onclick();
 check(blob?.type==='model/gltf-binary','Выгрузка GLB');
 const data=await blob.arrayBuffer();
 const n=new DataView(data).getUint32(12,true);
 const doc=JSON.parse(new TextDecoder().decode(data.slice(20,n+20)));
 check(!doc.images&&!doc.textures&&doc.scenes[0].extras.source_hash===file.project.hash,'Происхождение');
 const t=new DataTransfer();
 t.items.add(new File([JSON.stringify(file)],'again.json'));
 $('upload').files=t.files;$('reset').click();
 await $('upload').onchange({target:$('upload')});
 check($('error').hidden&&JSON.stringify(file)===JSON.stringify(JSON.parse(await save('save'))),'Восстановление');
 sessionStorage.removeItem('gf783-trace-v1');
 return {key:file.project.key,windows:windows.length,changes:file.project.record.changes.length};
}));
