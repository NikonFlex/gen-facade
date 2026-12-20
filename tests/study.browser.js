const p=await browser.getPage('study-check');
await p.setCacheEnabled(false);
for(const width of [390,640,1390]){
 await p.setViewport({width,height:900});
 await p.goto('http://127.0.0.1:18784/study.html');
 await p.waitForSelector('#view svg');
 console.log(await p.evaluate(async()=>{
  const views=[];
  document.querySelector('#view').scrollIntoView({block:'center'});
  for(const key of ['base','edit']){
   document.getElementById(key).click();
   const pieces=[...document.querySelectorAll('#view polygon[fill="#416963"]')];
   if(pieces.length!==12||document.body.scrollWidth>innerWidth)throw Error('Размер или комплект');
   for(const p of pieces){
    const b=p.getBoundingClientRect();
    const top=document.elementFromPoint(b.x+b.width*.5,b.y+b.height*.5);
    if(top?.getAttribute('fill')!=='#416963')throw Error('Ставня закрыта');
   }
   views.push(document.querySelector('#view [data-window]').getAttribute('points'));
  }
  if(views[0]===views[1])throw Error('Не изменилась высота');
  const links=[...document.links].filter(a=>a.origin===location.origin);
  for(const a of links){
   const f=await fetch(a.href,{method:'HEAD'});
   if(!f.ok)throw Error(a.href);
  }
  return {innerWidth,links:links.length};
 }));
}
