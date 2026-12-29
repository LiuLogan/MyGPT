import {chromium} from 'playwright-core';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const browser=await chromium.launch({channel:'chrome'});
const source=readFileSync('live.html','utf8'),key='a'.repeat(64),older='1'.repeat(32);
const rows=(start,count)=>Array.from({length:count},(_,index)=>{
 const i=index+start;
 return {role:i%2?'assistant':'user',anchor:'msg'+i,text:'Entry '+i+' '+(i%2?'阅读长对话和切换页面。'.repeat(26):'问题')};
});
try{
 const page=await browser.newPage({isMobile:true,hasTouch:true,viewport:{width:390,height:780}});
 page.setDefaultTimeout(4000);
 let newMessages=0,olderRequests=0;
 const errors=[];
 page.on('pageerror',err=>errors.push(err.message));
 await page.route('**/*',route=>{
  const path=new URL(route.request().url()).pathname.slice('/codex-lab/'.length);
  if(!path)return route.fulfill({contentType:'text/html',body:source});
  if(path==='history/'+key+'/'+older)olderRequests++;
  return route.fulfill({json:({models:{demo:{name:'Demo',levels:['medium']}},'history/index':{items:[{key,title:'History'}]},
   ['history/'+key]:{revision:'v'+newMessages,rows:rows(40,40+newMessages),older},
   ['history/'+key+'/'+older]:{rows:rows(0,40)},nodes:[]})[path]||{}});
 });
 await page.addInitScript(()=>{
  const real=window.fetch;
  window.fetch=(url,options)=>{
   if(!url.endsWith('/work'))return real(url,options);
   return Promise.resolve(new Response(new ReadableStream({start(ctrl){
    window.line=m=>ctrl.enqueue(new TextEncoder().encode(JSON.stringify(m)+'\n'));
    window.finish=()=>ctrl.close();
   }})))
  }
 });
 await page.goto('https://home.example.ts.net/codex-lab/');
 await page.click('#history button');
 const entry=i=>page.locator('#messages article').filter({hasText:'Entry '+i+' '}).first();
 await entry(79).waitFor();
 const scrollTo=async i=>entry(i).evaluate(el=>el.scrollIntoView({block:'start'}));
 const y=i=>entry(i).evaluate(el=>Math.round(el.getBoundingClientRect().top));
 await scrollTo(57);
 const start=await y(57);
 newMessages=2;
 await page.reload();await entry(81).waitFor();
 const refresh=await y(57)-start;
 await page.locator('main').evaluate(el=>el.scrollTop=0);
 const previous=await y(40);
 await page.getByText('加载更早的消息 ↑').click();
 await entry(0).waitFor();
 const prepend=await y(40)-previous;
 await scrollTo(17);
 const oldTop=await y(17);
 await page.reload();await entry(81).waitFor();
 await entry(17).waitFor({timeout:1100}).catch(()=>{});
 const restored=await entry(17).count()?await y(17)-oldTop:null;
 console.log({refresh,prepend,restored,olderRequests,errors});
 assert(Math.abs(refresh)<=2&&Math.abs(prepend)<=2&&restored!==null&&Math.abs(restored)<=2);
 await page.click('#jump');
 await page.fill('#box','stream test');await page.click('#send');
 await page.waitForFunction(()=>!!window.line);
 const line='Long output. '.repeat(240);
 await page.evaluate(delta=>window.line({delta}),line);
 await page.waitForFunction(()=>document.querySelector('#messages').innerText.includes('Long output.'));
 const before=await page.evaluate(()=>{
   const feed=document.querySelector('main');
   feed.scrollTop=feed.scrollHeight-feed.clientHeight-60;
   return feed.scrollTop
 });
 await page.evaluate(()=>window.line({delta:' More text. '.repeat(20)}));
 await page.waitForFunction(()=>document.querySelector('#messages').innerText.includes('More text.'));
 const shift=await page.evaluate(()=>document.querySelector('main').scrollTop)-before;
 await page.evaluate(answer=>{
  const walker=document.createTreeWalker(document.querySelector('#messages'),NodeFilter.SHOW_TEXT);
  let t;while((t=walker.nextNode())&&!t.data.includes('Long output.')){}
  getSelection().setBaseAndExtent(t,0,t,12);
  window.line({answer,model:'demo',effort:'medium',revision:'v3'});window.finish()
 },line+' More text. '.repeat(20));
 await page.waitForFunction(()=>!sessionStorage.getItem('labPending'));
 const copied=await page.evaluate(()=>String(getSelection()));
 console.log({shift,copied});
 assert.equal(shift,0);assert.equal(copied,'Long output.');
 await page.evaluate(()=>getSelection().removeAllRanges());
 await page.waitForFunction(()=>[...document.querySelectorAll('#messages article.assistant')].some(el=>el.textContent.includes('Long output.')&&!el.style.whiteSpace));
 assert.deepEqual(errors,[]);
}finally{await browser.close()}
