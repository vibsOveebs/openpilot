const {chromium}=require('playwright'), path=require('path'),{pathToFileURL}=require('url'),assert=require('node:assert/strict');
(async()=>{
const browser=await chromium.launch({headless:true});
try{
const output=path.resolve(process.argv[2] || __dirname);
for (const [width,height] of [[960,880],[390,844]]) {
 const page=await browser.newPage({viewport:{width,height},offline:true});
 const errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 page.on('request',r=>{if(!r.url().startsWith('file:'))errors.push(r.url())});
 await page.goto(pathToFileURL(path.join(output,'Traditional-ACC.html')).href);
 assert.equal(await page.locator('#leads tr').count(),4);
 const finalSpeeds=await page.locator('#leads tr td:last-child').allTextContents();
 for (const [i,s] of finalSpeeds.entries()) assert.ok(Math.abs(Number(s)-(i<2?78:79))<.5);
 const sw=page.getByRole('switch',{name:'Traditional ACC'});
 assert.equal(await sw.getAttribute('aria-checked'),'true');
 assert.equal(await page.innerText('#flag'),'On');
 for (const value of ['traffic','bend','caution','cutin','release','interrupt','unknown']) {
  await page.selectOption('#case',value);
  assert.equal(await page.locator('polyline').count(),2);
  assert.equal(await page.locator('#mode').innerText(),'Traditional ACC prototype');
  if(value==='traffic')assert.match(await page.innerText('#end'),/80\.0/);
  assert.match(await page.innerText('#safety'),/original DragonPilot/);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  if(value==='traffic')await page.screenshot({path:path.join(output,'preview-'+width+'.png'),fullPage:true});
  await sw.click();
  assert.equal(await sw.getAttribute('aria-checked'),'false');
  assert.equal(await page.innerText('#flag'),'Off');
  assert.equal(await page.locator('#mode').innerText(),'1.0 review');
  if(value==='traffic')assert.match(await page.innerText('#end'),/73\.0/);
  await sw.press('Space');
  assert.equal(await sw.getAttribute('aria-checked'),'true');
 }
 await sw.click();
 await page.reload();
 assert.equal(await sw.getAttribute('aria-checked'),'true');
 assert.equal(await page.innerText('#mode'),'Traditional ACC prototype');
 assert.deepEqual(errors,[]); console.log(width, 'pass, 7 scenarios both states, offline');
 await page.close();
}
}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
