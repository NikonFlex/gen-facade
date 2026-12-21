import assert from 'node:assert/strict';
const api=await import(process.env.PLAYWRIGHT_MODULE||'playwright');
const browser=await (api.default??api).chromium.launch();
try{
 const page=await browser.newPage();
 const [, ,url,path]=process.argv;
 await page.goto(url+'?print');
 await page.waitForSelector('article');
 assert.equal(await page.locator('article').count(),120);
 await page.evaluate(()=>Promise.all([...document.images].map(image=>image.decode())));
 await page.pdf({path,printBackground:true,preferCSSPageSize:true});
}finally{
 await browser.close();
}
