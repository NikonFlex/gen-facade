// DevBrowser, F24c. Проверяем соответствие выделения на плане и разрезе.
const p=await browser.getPage("module-check");
await p.setCacheEnabled(false);
for(const width of [390,960,1390]){
 await p.setViewport({width,height:900});
 await p.goto("http://127.0.0.1:18784/module.html");
 await p.waitForSelector("#markers rect");
 console.log(await p.evaluate(()=>{
  const id=k=>document.getElementById(k);
  if(!id('scene').querySelector('canvas')||id('error').textContent)throw Error('Сцена');
  const chosen=()=>id('markers').querySelector('[stroke-width="6"]');
  const source=id('source').getBoundingClientRect();
  const ids=new Set();
  for(let i=0;i<42;i++){
   id('next').click();
   const active=chosen(),area=active.getBoundingClientRect();
   ids.add(active.dataset.id);
   if(area.left<source.left-1||area.right>source.right+1)throw Error('Вне экрана '+active.dataset.id);
   const count=/top|bottom/.test(active.dataset.id)?43:42;
   if(id('markers').children.length!==count)throw Error('Отметка на разрезе');
  }
  if(ids.size!==42||document.body.scrollWidth>innerWidth)throw Error('Размер');
  id('hide').click();
  if(chosen())throw Error('Не скрыто');
  id('hide').click();
  for(const [key,expected] of [['standard','83,03'],['nominal','130'],['none','1,91']]){
   id('scale').value=key;id('scale').onchange();
   if(!id('values').textContent.includes(expected))throw Error(key);
  }
  id('markers').querySelector('[data-id="bottom1"]').dispatchEvent(new MouseEvent('click',{bubbles:true}));
  if(chosen().dataset.id!=='bottom1')throw Error('План');
  id('face').click();
  return {innerWidth,tests:ids.size};
 }));
 const box=await p.evaluate(()=>{
  const {x,y,width,height}=document.querySelector('canvas').getBoundingClientRect();
  return {x:x+width*(.5+.5/18.1/1.12),y:y+height/2};
 });
 await p.mouse.click(box.x,box.y);
 const key=await p.evaluate(()=>document.querySelector('#markers [stroke-width="6"]').dataset.id);
 if(key!=='bottom9')throw Error('Выбор на 3D '+key);
}
