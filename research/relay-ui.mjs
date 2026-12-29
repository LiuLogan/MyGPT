import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {chromium} from 'playwright-core';
const browser=await chromium.launch({channel:'chrome'});
const html=readFileSync('live.html','utf8');
try{
for(const width of [1366,390,320]){
 const p=await browser.newPage({viewport:{width,height:800},isMobile:width<600,hasTouch:width<600});
 p.setDefaultTimeout(4000);
 const errors=[],posts=[];
 p.on('pageerror',e=>errors.push(e.message));
 const key='1'.repeat(64),id='00000000-0000-4000-a000-000000000000',model='gpt-6.3-astra';
 const nodes=[{name:'Home',host:'home.example.ts.net',local:true},{name:'Work',host:'work.example.ts.net',local:false}];
 await p.route('**/*',r=>{
  const path=new URL(r.request().url()).pathname.slice('/codex-lab/'.length);
  if(r.request().method()==='POST')posts.push(path);
  if(!path)return r.fulfill({contentType:'text/html',body:html});
  if(path==='resume')return r.fulfill({contentType:'application/x-ndjson',body:[{delta:'ok'},{answer:'Finished',model,effort:'medium',revision:'rev'}].map(x=>JSON.stringify(x)+'\n').join('')});
  return r.fulfill({json:({upload:{token:'sample'},nodes,current:{id,key,running:true},status:{key,running:true,model,effort:'medium'},models:{[model]:{name:'GPT-6.3-Astra',levels:['low','medium']}},'history/index':{items:[{key,title:'Sample'}]},quota:{}})[path]||{}});
 });
 await p.goto('https://home.example.ts.net/codex-lab/');
 await p.waitForSelector('#computers a');
 assert.equal(await p.getAttribute('#computers a','href'),'https://work.example.ts.net/codex-lab/');
 assert.equal(await p.getAttribute('#computers a','rel'),'noopener noreferrer');
 await p.click('#joinJob');
 await p.getByText('Finished',{exact:true}).first().waitFor();
 assert.deepEqual(posts,['status','resume']);
 assert.deepEqual(errors,[]);
 if(width<600)await p.setViewportSize({width,height:450});
 if(width<600){
   await p.waitForFunction(()=>document.body.offsetHeight<=451);

 }
 const sizes=await p.evaluate(()=>Object.fromEntries(['header','footer','main','#attach','#send'].map(s=>[s,document.querySelector(s).offsetHeight]).concat([['overflow',document.body.scrollWidth>innerWidth]])));
 assert(!sizes.overflow);
 if(width<600){
   assert(sizes.main>=260);
   assert(sizes['#attach']>=44);
   assert(sizes['#send']>=44);
 }
 if(width<600){
   await p.setViewportSize({width,height:300});
   await p.fill('#box','手机长消息。'.repeat(90));
   await p.waitForFunction(()=>document.body.offsetHeight<=301);
   await p.setInputFiles('#picker',[1,2,3].map(i=>({name:'工作会议纪要文件与截图-'+i+'.txt',mimeType:'text/plain',buffer:Buffer.from('sample')})));
   await p.waitForFunction(()=>document.querySelectorAll('#files button').length===3&&document.querySelector('#attachmentHint').textContent.startsWith('已上传'));
   const compact=await p.evaluate(()=>({
    buttonBottom:document.querySelector('#send').getBoundingClientRect().bottom,
    available:visualViewport.height,
    textarea:document.querySelector('#box').offsetHeight,
    footerScroll:document.querySelector('footer').scrollHeight-document.querySelector('footer').offsetHeight,
    title:document.querySelector('header strong').offsetWidth,
    scroll:document.querySelector('main').offsetHeight
   }));
   assert(compact.buttonBottom<=compact.available&&compact.footerScroll===0);
   assert(await p.locator('#files').evaluate(el=>el.scrollWidth>el.clientWidth));
   await p.click('#toggle');
   const pos=await p.evaluate(()=>Object.fromEntries(['exit','newWork','close'].map(id=>[id,document.getElementById(id).getBoundingClientRect().top])));
   assert(pos.newWork<50&&pos.exit>pos.newWork+60);
   await p.click('#close');
   await p.evaluate(id=>{
     sessionStorage.setItem('labPending',id);
     document.dispatchEvent(new Event('visibilitychange'));
   },id);
   await p.waitForFunction(()=>!sessionStorage.getItem('labPending'));
   assert.equal(await p.inputValue('#box'),'手机长消息。'.repeat(90));
   assert.equal(await p.locator('#files button').count(),3);
   assert.deepEqual(posts.slice(-2),['status','resume']);
   assert(!posts.includes('work'));
   assert.deepEqual(errors,[]);
   // Stall one /resume until its abort signal fires, then let the normal recovery run.
   await p.evaluate(id=>{
     const real=window.fetch;
     const timer=window.setTimeout;
     window.setTimeout=(fn,ms,...args)=>timer(fn,ms===25000?120:ms,...args);
     window.fetch=(url,options)=>{
       if(!url.endsWith('/resume'))return real(url,options);
       window.fetch=real;
       return new Promise((_,reject)=>options.signal.addEventListener('abort',()=>{
         window.stalled=true;reject(new DOMException('timeout','AbortError'))
       },{once:true}))
     };
     sessionStorage.setItem('labPending',id);
     document.dispatchEvent(new Event('visibilitychange'));
   },id);
   await p.waitForFunction(()=>window.stalled&&!sessionStorage.getItem('labPending'),null,{timeout:6500});
   assert.deepEqual(posts.slice(-3),['status','status','resume']);
   assert(!posts.includes('work'));
   assert.deepEqual(errors,[]);
   assert.equal(await p.inputValue('#box'),'手机长消息。'.repeat(90));
   console.log(width,compact,'stall recovered without resubmit; draft and attachments preserved');
 }
 await p.close();
}
}finally{await browser.close()}
