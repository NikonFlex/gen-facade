// DevBrowser, F22. Обе ширины и весь набор граничных переходов.
const p=await browser.getPage("grouping-check");
await p.setCacheEnabled(false);
for(const width of [390,1024,1390]){
 await p.setViewport({width,height:900});
 await p.goto("http://127.0.0.1:18784/grouping.html");await p.waitForSelector("#ranking tr.best");
 console.log(await p.evaluate(async()=>{
const id=k=>document.getElementById(k);
const data=await(await fetch('grouping.json')).json();
let tests=0;
for(const height of ['outer','inner','equal'])for(const room of ['outer','inner']){
 id('height').value=height;id('room').value=room;id('room').onchange();
 for(const visible of [false,true]){
  id('paint').checked=visible;id('paint').onchange();
  const [a,b]=document.querySelectorAll('#pair svg');
  if((a.outerHTML===b.outerHTML)===visible)throw Error('Не та геометрия');
  for(const entry of data.examples[height].cases[room].ranges){
   for(const amount of new Set([entry.from,entry.to,Math.floor((entry.from+entry.to)/2)])){
    id('penalty').value=amount;id('penalty').oninput();
    if(document.querySelectorAll('#ranking .best').length!==entry.best.length)throw Error('Ничьи');
    if(document.querySelectorAll('#ranking tr').length!==6)throw Error('Ранжирование');
    if(document.body.scrollWidth>innerWidth||document.querySelector('table').getBoundingClientRect().right>innerWidth-12)
     throw Error('Размер таблицы');
    tests++;
   }
  }
 }
}
id('height').value='inner';id('room').value='outer';id('room').onchange();
id('ranges').children[2].click();window.scrollTo(0,document.documentElement.scrollHeight);
return {tests,innerWidth};}));
}
