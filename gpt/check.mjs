import {start,source} from './server.mjs';
import {chromium} from 'playwright-core';
import assert from 'node:assert/strict';
const real=process.argv.includes('--real');
const index=real?Number(process.env.GPT_SAMPLE_INDEX??1):1;
let fail=false,hold;
function pause(){let resume;hold=new Promise(r=>resume=r);return resume}
async function fixture(key){
 await hold;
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
  const indexReady=pause();
  await page.goto(url);
  const draft=page.locator('#draft');
  if(!real)await draft.fill('未绑定');
  indexReady();
  if(width===390)await page.click('#toggle');
  await page.locator('#list button').nth(index).waitFor();
  const historyReady=pause();
  await page.locator('#list button').nth(index).click();
  if(!real){
   assert.equal(await draft.inputValue(),'');
   await draft.fill('先写草稿');await draft.press('Enter');await draft.pressSequentially('abc');
   await draft.press('ArrowLeft');
   if(width===390)await page.setViewportSize({width,height:360})
  }
  historyReady();
  await page.waitForSelector('main [data-role=assistant]');
  const measure=()=>page.evaluate(()=>({turns:document.querySelectorAll('main [data-role]').length,graphics:document.querySelectorAll('main .graphic img').length,tables:document.querySelectorAll('main table').length,overflow:document.body.scrollWidth>innerWidth,hash:!!location.hash}));
  const m=await measure();console.log(width,m);assert(!m.overflow&&!m.hash);
  if(!real){
   assert(await draft.evaluate(el=>el===document.activeElement&&el.selectionStart===el.value.length-1&&el.getBoundingClientRect().bottom<=innerHeight));
   assert.equal(await draft.inputValue(),'先写草稿\nabc');
   if(width===390)await page.setViewportSize({width,height:720});
   await page.locator('main').evaluate(el=>el.scrollTop=370);
   const select=async i=>{
    if(width===390)await page.click('#toggle');
    await page.locator('#list button').nth(i).click()
   };
   await select(0);await page.getByText('Question a',{exact:true}).waitFor();
   assert.equal(await draft.inputValue(),'');await draft.fill('另一条');
   fail=true;await select(1);await page.getByText('Question b',{exact:true}).waitFor();
   await page.waitForFunction(()=>document.querySelector('#notice').textContent.includes('保留缓存'));
   assert.equal(await page.locator('main').evaluate(el=>el.scrollTop),370);fail=false;
   assert.equal(await page.locator('button.copy').count(),1);
   assert.equal(await draft.inputValue(),'先写草稿\nabc');
   if(width===390)await page.click('#toggle');
   await page.click('#home');assert.equal(await draft.inputValue(),'未绑定')
  }
  if(width===390)await page.click('#toggle');
  await page.click('#leave');
  assert.equal((await measure()).turns,0);
  assert.equal(await draft.inputValue(),'');assert(await draft.isHidden());
  assert.deepEqual(errors,[]);
  await page.close()
 }
}finally{await browser.close();server.close();server.closeAllConnections()}
