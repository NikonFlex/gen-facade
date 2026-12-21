import assert from 'node:assert/strict';
const api=await import(process.env.PLAYWRIGHT_MODULE||'playwright');
const browser=await (api.default??api).chromium.launch();
try{
 const page=await browser.newPage();
 const [, ,url,path,count="120"]=process.argv;
 await page.goto(url+'?print');
 await page.waitForSelector('article');
 assert.equal(await page.locator('article').count(),Number(count));
 await page.evaluate(async()=>{
  const images=[...document.images];
  for(let i=0;i<images.length;i+=4){
   await Promise.all(images.slice(i,i+4).map(async image=>{
    if(image.dataset.file)image.src=image.dataset.file;
    try{await image.decode()}catch{throw Error('Missing image '+image.src)}
   }));
  }
 });
 await page.pdf({path,printBackground:true,preferCSSPageSize:true});
}finally{
 await browser.close();
}
