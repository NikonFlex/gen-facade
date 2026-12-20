// DevBrowser, F23c. Технический экспорт в памяти и открытие в отдельной вкладке.
const p=await browser.getPage('steps-check');
await p.setViewport({width:1320,height:910});
await p.setCacheEnabled(false);
await p.goto('http://127.0.0.1:18784/steps.html');
await p.waitForSelector('#bar button');
const files=await p.evaluate(async()=>{
 const $=key=>document.getElementById(key);
 const assert=(ok,why)=>{if(!ok)throw Error(why)};
 const deck=await(await fetch('edit-steps.json')).json();
 let count=0,current;
 const link=HTMLAnchorElement.prototype.click,create=URL.createObjectURL;
 const samples=[];
 URL.createObjectURL=blob=>{current=blob;return create.call(URL,blob)};
 HTMLAnchorElement.prototype.click=()=>{};
 try{
  for(const [k,d] of Object.entries(deck)){
   $('key').value=k;
   for(const trial of d.trials){
    for(const id of ['rule','depth','tol','step'])$(id).value=trial[id];
    $('controls').onchange();
    const length=Math.max(...Object.keys(trial.points));
    assert($('bar').children.length===length+1,'Неполная шкала');
    for(const mode of ['path','best']){
     $('history').value=mode;$('history').onchange();
     for(let i=0;i<=length;i++){
      $('bar').children[i].click();
      assert(!$('error').textContent,$('error').textContent);
      const n=Number($('count').value.split(' ')[0]);
      const best=Math.max(...Object.entries(trial.points).map(([m,p])=>+m<=i?p.hits:0));
      assert(n<=best&&(n===best||mode==='path'&&i<length),'Попадания');
      assert($('views').children.length===4,'Виды');
      assert(new Set([...$('views').children].map(svg=>svg.viewBox.baseVal.width)).size===1,'Масштаб');
      count++;
     }
    }
   }
   $('save').click();
   samples.push(await current.text());
  }
 }finally{URL.createObjectURL=create;HTMLAnchorElement.prototype.click=link}
 return {count,samples};
});
const w=await browser.getPage('steps-import');
await w.setCacheEnabled(false);
await w.goto('http://127.0.0.1:18784/workshop.html');
await w.waitForFunction(()=>document.querySelector('#window')?.options.length>0);
for(const data of files.samples){
 await w.evaluate(data=>{
  const input=document.getElementById('upload');
  const transfer=new DataTransfer();
  transfer.items.add(new File([data],'steps.json',{type:'application/json'}));
  input.files=transfer.files;
  input.dispatchEvent(new Event('change'));
 },data);
 await w.waitForFunction(k=>document.getElementById('project').value===k&&
   !document.body.classList.contains('pending')&&document.getElementById('error').hidden,{},JSON.parse(data).key);
}
console.log({rendered:files.count,imported:files.samples.length});
