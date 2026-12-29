/** Isolated rendering check. Defaults to synthetic content, no logged-in browser required. */
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {chromium} from 'playwright-core';
import stream from './stream.mjs';
import restore from './replay.mjs';
import {gzipSync} from 'node:zlib';

const browser=await chromium.launch({channel:'chrome'});
try{
 const page=await browser.newPage();
 await page.context().setOffline(true);
 const csp='<meta http-equiv="Content-Security-Policy" content="default-src \'none\';style-src \'unsafe-inline\'">';
 let packet;
 if(process.argv.includes('--stdin')){
   // Private test harness supplies a single sampled tree via memory, never logs body text.
   const data=readFileSync(0);
   assert(data.length>0&&data.length<4_000_000);
   try{packet=JSON.parse(data)}catch{throw Error('invalid sample')}
 }else{
   await page.setContent(csp+'<main><div data-dil-response><p style="color: teal">Example</p><table>'+
     '<tr><td>cell</td><td>sample</td></tr>'.repeat(16)+
     '</table><a href="https://example.invalid">read</a><iframe></iframe><button>action</button></div></main>');
   packet=await page.evaluate(readFileSync('research/measure.js','utf8'));
 }
 const raw=JSON.stringify(packet);
 console.log('bytes',Buffer.byteLength(raw),'gzip',gzipSync(raw).length,'tables',packet.sourceTables,'omitted',packet.unsupported);
 for(const width of [1280,390]){
   await page.setContent(csp+'<main style="max-width:740px;overflow:auto;margin:auto"></main>');
   await page.setViewportSize({width,height:720});
   const layout=await page.evaluate(restore,packet);
   assert.equal(layout.tables,packet.sourceTables);
   assert(layout.chars&&!layout.overflow);
   assert.equal(await page.locator('main a,main script,main button,main iframe,main input').count(),0);
   const result=await page.evaluate(stream);
   assert.deepEqual(result,{deltas:4,content:true,sameHistory:true,selected:true,stable:true});
   console.log(width,layout,'stream checks passed');
 }
}finally{await browser.close()}
