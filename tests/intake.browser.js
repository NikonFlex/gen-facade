// DevBrowser. Два технических сеанса, без опроса людей и переноса их материалов.
const p=await browser.getPage('intake-check');
await p.setCacheEnabled(false);
for(const width of [390,1390]){
 await p.setViewport({width,height:900});
 const cards=[];
 for(const role of ['owner','architect']){
  await p.goto('http://127.0.0.1:18786/');
  cards.push(await p.evaluate(async role=>{
   const el=id=>document.getElementById(id);
   const check=(v,msg)=>{if(!v)throw Error(msg+' '+el('error').textContent)};
   function measure(){check(document.body.scrollWidth<=innerWidth,'ширина')}
   function field(name,value){document.querySelector('[name="'+name+'"]').value=value}
   const select=async(id,files)=>{
    const transfer=new DataTransfer();
    for(const f of files)transfer.items.add(f);
    const input=el(id);input.files=transfer.files;
    await input.onchange({target:input});
   };
   const sheet=async color=>{
    const canvas=document.createElement('canvas');canvas.width=900;canvas.height=600;
    const c=canvas.getContext('2d');c.fillStyle=color;c.fillRect(0,0,900,600);
    c.fillStyle='#135f57';c.fillRect(200,100,450,400);
    return new File([await new Promise(r=>canvas.toBlob(r))],'private.png',{type:'image/png'});
   };
   const first=await sheet('#eee'),one=await sheet('#def'),two=await sheet('#fdf4d0'),three=await sheet('#acb');
   measure();
   el('role').value=role;
   await select('neutral',[new File(['test'],'bad.png')]);
   check(!!el('error').textContent&&!el('intro').hidden,'неверный файл');
   await select('neutral',[first]);
   await el('image').decode();
   for(const stage of [0,1]){
    check(!el('observation').hidden,'открыть');measure();
    el('plus').click();measure();
    if(stage){
     el('page').value='1';el('page').dispatchEvent(new Event('change'));
     await el('image').decode();
    }
    const edit=role==='owner'&&stage===1;
    for(let i=0;i<5;i++){
     document.querySelectorAll('[name="rating"]')[i].value=edit&&i===0?'edit':'accept';
     document.querySelectorAll('[name="note"]')[i].value='Контроль <img src=x> '+i;
     if(i===0){
      if(edit){el('next').click();check(el('error').textContent.includes('метку'),'место ошибки')}
      const rect=el('image').getBoundingClientRect();
      el('image').dispatchEvent(new MouseEvent('click',{clientX:rect.left+.25*rect.width,clientY:rect.top+.4*rect.height}));
      check(!el('pin').hidden,'маркер');
     }
     el('next').click();measure();
    }
    if(stage){
     el('next').click();check(el('error').textContent.includes('открыть'),'непросмотренный лист');
     el('page').value='2';el('page').dispatchEvent(new Event('change'));
     await el('image').decode();
    }
    if(!stage)field('known','no');
    else{
     field('defect','clear');field('document','Технический тест');
     for(const box of document.querySelectorAll('[type=checkbox]'))box.checked=true;
    }
    field('confidence','mid');field('decision',edit?'edit':'keep');
    field('reason','Тест');field('weak','Вид 3');
    if(edit){
     el('next').click();check(!!el('error').textContent,'забыли переделку');
     field('repair','Исправить окно');
    }
    el('next').click();
    if(!stage){
     check(!el('pause').hidden,'второй просмотр');
     await select('originals',[first]);check(!!el('error').textContent,'повтор первой схемы');
     await select('originals',[one,two,three]);await el('image').decode();
    }
   }
   measure();check(!el('done').hidden,'финал');
   let blob;
   URL.createObjectURL=b=>{blob=b;return 'blob:test'};
   HTMLAnchorElement.prototype.click=()=>{};
   el('save').click();
   const text=await blob.text(),card=JSON.parse(text);
   check(!text.includes('private.png')&&!text.includes('data:image')&&!text.includes('blob:'),'приватность');
   check(card.answers[1].sheets.length===3&&card.stage==='done'&&card.train===false,'выход');
   check(Math.abs(card.answers[0].pins[0].x-.25)<.005,'абсцисса метки');
   check(performance.getEntriesByType('resource').every(e=>e.name.startsWith('blob:')||e.name.endsWith('favicon.ico')),'сеть');
   return text;
  },role));
 }
 await p.goto('http://127.0.0.1:18786/');
 console.log(await p.evaluate(async texts=>{
  const el=id=>document.getElementById(id);
  async function send(a,b){
   const data=new DataTransfer();
   for(const [i,t] of [a,b].entries())data.items.add(new File([t],i+'.json'));
   const input=el('reviews');input.files=data.files;await input.onchange({target:input});
  }
  await send(texts[0],texts[0]);
  if(!el('error').textContent)throw Error('Повтор сеанса');
  await send(...texts);
  const msg=el('summary').textContent;
  if(el('done').hidden||!msg.includes('После сверки — 1.')||!msg.includes('Разные итоговые'))throw Error(el('error').textContent||msg);
  if(el('results').querySelector('img')||document.body.scrollWidth>innerWidth)throw Error('Разметка');
  const show=async color=>{
   const canvas=document.createElement('canvas');canvas.width=900;canvas.height=600;
   const c=canvas.getContext('2d');c.fillStyle=color;c.fillRect(0,0,900,600);
   c.fillStyle='#135f57';c.fillRect(200,100,450,400);
   const file=new File([await new Promise(r=>canvas.toBlob(r))],'renamed.png');
   const data=new DataTransfer();data.items.add(file);
   const input=el('overlayFile');input.files=data.files;await input.onchange({target:input});
  };
  await show('#fff');
  if(!el('error').textContent.includes('другой'))throw Error('Иной лист');
  await show('#eee');
  if(el('evidence').hidden||el('dots').children.length!==2)throw Error('Нет двух меток');
  if(document.body.scrollWidth>innerWidth)throw Error('Сравнение обрезано');
  return [innerWidth,msg];
 },cards));
}
