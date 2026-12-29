import {start,source} from './server.mjs';
import {chromium} from 'playwright-core';
import assert from 'node:assert/strict';
const real=process.argv.includes('--real');
let fail=false;
async function fixture(key){
 if(key==='index')return {items:['a','b'].map(k=>({key:k.repeat(64),title:k==='a'?'项目进度':'长对话测试'}))};
 if(fail)throw Error();
 const root=['section',0,[['div',0,['Question '+key[0]]],['div',0,[['pre',0,['example()']],...Array.from({length:40},(_,i)=>['p',0,['Line '+i]])]]]];
 return {key,revision:'1',data:{root,roles:['user','assistant'],styles:[[]],properties:[]}}
}
const {server,url,origin}=await start(real?source:fixture);
const browser=await chromium.launch({channel:'chrome'});
try{
 assert.equal((await fetch(origin+'/history/index')).status,401);
 for(const width of real?[390]:[390,1366]){
  const page=await browser.newPage({viewport:{width,height:720},hasTouch:width===390,isMobile:width===390});
  const errors=[];page.on('pageerror',e=>errors.push(e.name));
  page.setDefaultTimeout(real?58000:4000);
  await page.goto(url);
  await page.locator('#list button').nth(1).click();
  await page.waitForSelector('main [data-role=assistant]');
  const measure=()=>page.evaluate(()=>({turns:document.querySelectorAll('main [data-role]').length,tables:document.querySelectorAll('main table').length,overflow:document.body.scrollWidth>innerWidth,hash:!!location.hash}));
  const m=await measure();console.log(width,m);assert(!m.overflow&&!m.hash);
  if(!real){
   await page.locator('main').evaluate(el=>el.scrollTop=370);
   const select=async i=>{
    if(width===390)await page.click('#toggle');
    await page.locator('#list button').nth(i).click()
   };
   await select(0);await page.getByText('Question a',{exact:true}).waitFor();
   fail=true;await select(1);await page.getByText('Question b',{exact:true}).waitFor();
   await page.waitForFunction(()=>document.querySelector('#notice').textContent.includes('保留缓存'));
   assert.equal(await page.locator('main').evaluate(el=>el.scrollTop),370);fail=false;
   assert.equal(await page.locator('button.copy').count(),1)
  }
  if(width===390)await page.click('#toggle');
  await page.click('#leave');
  assert.equal((await measure()).turns,0);
  assert.deepEqual(errors,[]);
  await page.close()
 }
}finally{await browser.close();server.close();server.closeAllConnections()}
