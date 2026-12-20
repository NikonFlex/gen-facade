// DevBrowser, отдельная страница без пользовательских данных и реальных загрузок.
const page=await browser.getPage("workshop-check");
await page.setViewport({width:1366,height:900});
await page.setCacheEnabled(false);
await page.goto('http://127.0.0.1:18784/workshop.html');
await page.waitForFunction(()=>document.querySelector('#window')?.options.length>0);
console.log(await page.evaluate(async()=>{
 const $=id=>document.getElementById(id);
 const wait=()=>new Promise(r=>setTimeout(r,25));
 function check(v,why){if(!v)throw Error(why)}
 function set(id,value){
  $(id).value=value;
  for(const name of ['input','change'])$(id).dispatchEvent(new Event(name,{bubbles:true}));
 }
 async function ready(){
  for(let i=0;i<200&&document.body.classList.contains('pending');i++)await wait();
  check(!document.body.classList.contains('pending')&&$('error').hidden,$('error').textContent||'Загрузка');
 }
 let blob;
 const click=HTMLAnchorElement.prototype.click,create=URL.createObjectURL;
 URL.createObjectURL=b=>{blob=b;return create.call(URL,b)};
 HTMLAnchorElement.prototype.click=()=>{};
 async function content(id){
  blob=null;$(id).click();check(blob,'Нет выгрузки');return await blob.text();
 }
 async function upload(text){
  const transfer=new DataTransfer();
  transfer.items.add(new File([text],'edit.json',{type:'application/json'}));
  $('upload').files=transfer.files;
  await $('upload').onchange({target:$('upload')});
 }
 const counts=[];
 function verifySheet(svg,n){
  const doc=new DOMParser().parseFromString(svg,'image/svg+xml');
  check(!doc.querySelector('parsererror,script,foreignObject,[data-selected]'),'Неверный SVG');
  check(doc.documentElement.getAttribute('width')==='420mm','Лист');
  check(doc.querySelectorAll('[data-window]').length===n,'Потеря окна');
  check(!/NaN|undefined|Infinity/.test(svg),'Числа');
 }
 const view=id=>document.querySelector('[data-pose="'+id+'"]').click();
 async function run(key,mode){
  set('project',key);await ready();set('mode',mode);await ready();
  check($('model').querySelector('canvas')?.width>50,'Нет 3D');
  const raw=JSON.parse(await content('save')),n=$('window').options.length;
  check(raw.key===key&&raw.options.mode===mode&&!raw.record.changes.length,'Первичная схема');
  verifySheet(await content('svg'),n);
  view('plan');
  const upper=$('level').options.length-1;
  set('level',upper);
  check(+$('window').value[1]===upper+1,'План и выбранное окно на разных этажах');
  view('all');
  check($('paper').querySelectorAll('[data-window]').length===n,'Неполные фасады');
  set('scope','house');set('high',3300);
  check($('apply').disabled,'Отказ не остановил правку');
  $('fit').click();check(!$('apply').disabled,'Коррекция');
  $('apply').click();
  check($('apply').disabled&&$('scope').value==='one','Состояние после привязки');
  set('low',0);set('high',2000);$('apply').click();
  check($('detail').textContent.includes('без отделки'),'У пола остался наличник');
  set('trim','flat');
  const text=await content('save');
  const file=JSON.parse(text);
  check(file.record.changes.length===2,'История');
  verifySheet(await content('svg'),n);
  $('undo').click();$('reset').click();set('trim','wide');
  check(JSON.stringify(JSON.parse(await content('save')))===JSON.stringify(raw),'Не восстановилась исходная схема');
  await upload(text);await ready();
  check(await content('save')===text,'Не совпал повтор');
  file.rows[0].windows[0].offset=-.1;
  await upload(JSON.stringify(file));
  check(!$('error').hidden&&await content('save')===text,'Повреждённое состояние принято');
  counts.push([key,mode,n]);
 }
 try{
  await ready();
  for(const key of ['skr','kit','lev2','lev3'])for(const mode of ['given','blind'])await run(key,mode);
  return counts;
 }finally{
  HTMLAnchorElement.prototype.click=click;URL.createObjectURL=create;
 }
}));
