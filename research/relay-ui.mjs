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
  return r.fulfill({json:({nodes,current:{id,key,running:true},status:{key,running:true,model,effort:'medium'},models:{[model]:{name:'GPT-6.3-Astra',levels:['low','medium']}},'history/index':{items:[{key,title:'Sample'}]},quota:{}})[path]||{}});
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
   if(width===390)await p.screenshot({path:'.local/mobile.png'});
 }
 const sizes=await p.evaluate(()=>Object.fromEntries(['header','footer','main','#attach','#send'].map(s=>[s,document.querySelector(s).offsetHeight]).concat([['overflow',document.body.scrollWidth>innerWidth]])));
 assert(!sizes.overflow);
 if(width<600){
   assert(sizes.main>=260);
   assert(sizes['#attach']>=44);
   assert(sizes['#send']>=44);
 }
 console.log(width,sizes);
 await p.close();
}
}finally{await browser.close()}
