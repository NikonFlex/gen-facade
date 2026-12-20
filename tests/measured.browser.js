const p=await browser.getPage('measured-check');
await p.setCacheEnabled(false);
for(const width of [390,820,1390]){
 await p.setViewport({width,height:900});
 await p.goto('http://127.0.0.1:18785/');
 await p.waitForSelector('#marks button',{timeout:5000});
 console.log(await p.evaluate(async()=>{
  const el=id=>document.getElementById(id);
  const assert=(x,n)=>{if(!x)throw Error(n)};
  const marks=()=>[...el('marks').querySelectorAll('button')];
  let total=0;
  for(const key of ['lev3','lev2','lev3']){
   el(key).click();
   assert(marks().length===(key==='lev2'?13:7),'число проёмов');
   for(const b of marks()){
    b.click();
    assert(el('current').textContent.includes(b.textContent),'марка');
    assert(el('schedule').textContent.includes('мм'),'размер');
    assert(document.body.scrollWidth<=innerWidth,'обрезка');
    if(b.textContent==='W104')assert(el('room').textContent.includes('ванная'),'комната');
    if(b.textContent==='D101')assert(el('gap').textContent.includes('880')&&el('schedule').textContent.includes('860'),'дверь');
    assert(el('sample').value===b.textContent,'выбранная марка');
    assert(el('compare').querySelectorAll('rect').length===3,'контуры');
    if(b.textContent.startsWith('W')){
     for(const fixed of [true,false]){
      el(fixed?'fixed':'actual').click();
      const test=(field,n)=>assert(el(field).dataset.count===String(n),field+' '+n);
      test('inside',15);test('outside',fixed?1:15);
      el('threshold').value='90';el('threshold').dispatchEvent(new Event('change'));
      test('inside',fixed?0:15);test('outside',0);
      el('threshold').value='50';el('threshold').dispatchEvent(new Event('change'));
     }
    }
    total++;
   }
   el('zero').click();
   const canvas=document.querySelector('canvas'),gl=canvas.getContext('webgl2');
   const {width:w,height:h}=canvas,pixels=new Uint8Array(w*h*4);
   gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,pixels);
   let min=w,max=-1;
   for(let i=3;i<pixels.length;i+=4)if(pixels[i]>240){
    const x=(i>>2)%w;min=Math.min(min,x);max=Math.max(max,x);
   }
   assert((max-min)/w>.68&&min>0&&max<w-1,'слишком мелкий или обрезанный вид '+key+' '+(max-min)/w);
   const link=el('download');
   const file=await fetch(link.href);
   assert(link.href.endsWith(key+'.glb')&&file.ok,'файл');
   if(key==='lev3'){
    el('draft').click();
    assert(el('download').href.endsWith('cottage.glb')&&el('detail').hidden,'эскиз');
    el('measured').click();
    assert(!el('detail').hidden,'ведомость');
   }
  }
  return {innerWidth,total};
 }));
}
