import {start} from './server.mjs';
import {chromium} from 'playwright-core';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const browser=await chromium.launch({channel:'chrome'});
const key='a'.repeat(64);
const sample=await browser.newPage();
await sample.setContent('<main><div data-chatgpt-assistant-response><div data-response-body><svg width="600" height="110" viewBox="0 0 600 110" onload="void 0"><defs><marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto"><path d="M0,0 L0,6 L9,3 z"/></marker></defs><rect width="100" height="100" fill="red"/><path d="M100 50H390" stroke="black" marker-end="url(#arrow)"/><text x="400" y="55">完成</text></svg><canvas width="80" height="80"></canvas><button><img width="80" height="80"></button><pre><code>flowchart TD\n A[准备] --> B[完成]</code></pre><pre><code class="language-mermaid">bad input</code></pre><svg width="90" height="90"><foreignObject>private</foreignObject></svg></div></div></main>');
await sample.evaluate(async()=>{
 const canvas=document.querySelector('canvas');canvas.getContext('2d').fillRect(0,0,40,40);
 const img=document.querySelector('img');img.src=canvas.toDataURL();await img.decode()
});
const extract=readFileSync('research/measure.js','utf8');
await sample.locator('main').evaluate(el=>el.style.visibility='hidden');
assert.equal(await sample.evaluate(extract),null);
await sample.locator('main').evaluate(el=>el.style.visibility='visible');
const data=await sample.evaluate(extract);
await sample.close();
const {server,url}=await start(async k=>k==='index'?{items:[{key,title:'图形'}]}:{key,revision:'1',data});
try{
 assert(!JSON.stringify(data).match(/private|onload/));
 for(const width of [390,1280]){
  const p=await browser.newPage({viewport:{width,height:700}});
  p.setDefaultTimeout(6000);
  p.on('console',m=>{if(m.type()==='error')console.log(m.text().slice(0,160))});
  await p.goto(url);
  if(width===390)await p.click('#toggle');
  await p.click('#list button');
  await p.waitForSelector('main details summary');
  await p.getByText('图表未能绘制，已保留源码。').waitFor();
  assert.equal(await p.locator('main .graphic img').count(),3);
  assert.equal(await p.frameLocator('iframe').locator('svg .node').count(),2);
  assert(await p.evaluate(()=>document.body.scrollWidth<=innerWidth));
  const [download]=await Promise.all([p.waitForEvent('download'),p.locator('main .graphic button').first().click()]);
  const png=readFileSync(await download.path());
  assert.equal(png.readUInt32BE(16),600);
  assert(await p.evaluate(async src=>{
   const img=new Image();img.src=src;await img.decode();
   const c=document.createElement('canvas');c.width=600;c.height=110;const ctx=c.getContext('2d');ctx.drawImage(img,0,0);
   return ctx.getImageData(40,40,1,1).data[0]===255&&ctx.getImageData(380,47,18,6).data.some(x=>x>0)&&ctx.getImageData(400,30,100,40).data.some(x=>x>0)
  },'data:image/png;base64,'+png.toString('base64')));
  console.log(width,'media, PNG, Mermaid and fallback OK');await p.close()
 }
}finally{await browser.close();server.close();server.closeAllConnections()}
