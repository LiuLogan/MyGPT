import {chromium} from 'playwright-core';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const b=await chromium.launch({channel:'chrome'});
const html=readFileSync('live.html','utf8');
const id='a'.repeat(36),key='b'.repeat(64),turn='turn1',qid='rpc-1',model='sample';
const question={role:'question',active:true,turn,qid,questions:[{title:'Which?',options:['One','Two']}]};
const answers=[],errors=[],pages=[],other='c'.repeat(64);
try{
 for(const width of [390,1366]){
  const p=await b.newPage({viewport:{width,height:740},hasTouch:width<600,isMobile:width<600});
  pages.push(p);p.setDefaultTimeout(3500);p.on('pageerror',err=>errors.push(err.message));
  await p.addInitScript(({question})=>{
   const normal=fetch;
   window.fetch=(url,opts)=>{
    if(!url.endsWith('/resume'))return normal(url,opts);
    return Promise.resolve(new Response(new ReadableStream({start(ctrl){
     window.connections=(window.connections||0)+1;
     window.cut=()=>ctrl.error(new Error('simulated disconnect'));
     window.pushEvent=m=>ctrl.enqueue(new TextEncoder().encode(JSON.stringify(m)+'\n'));
     window.pushEvent({delta:'',control:'prompt',text:'Original request'});
     window.pushEvent({delta:'',question});
     window.finish=()=>{window.pushEvent({answer:'Complete',revision:'v2'});ctrl.close()}
    }})))
   };
  },{question});
  await p.route('**/*',route=>{
   const path=new URL(route.request().url()).pathname.split('/codex-lab/')[1];
   if(!path)return route.fulfill({contentType:'text/html',body:html});
   if(path==='answer')answers.push(route.request().postDataJSON());
   if(path==='work')errors.push('resubmitted');
   return route.fulfill({json:({['history/'+other]:{rows:[{role:'assistant',text:'Other response'}],revision:'v1',model,effort:'medium'},answer:{sent:true},current:{running:true,id,key},status:{running:true,key,model,effort:'medium'},models:{sample:{levels:['medium']}},'history/index':{items:[{key,title:'Work'},{key:other,title:'Other'}]},quota:{}})[path]||{}});
  });
  await p.goto('https://home.example.ts.net/codex-lab/');
  await p.click('#joinJob');
  await p.waitForSelector('.prompt input');
 }
 const mobile=pages[0];
 await mobile.fill('#box','draft A');
 await mobile.click('#toggle');
 await mobile.locator('#history button').filter({hasText:'Other'}).click();
 await mobile.getByText('Other response',{exact:true}).waitFor();
 await mobile.fill('#box','draft B');
 await mobile.click('#toggle');
 await mobile.locator('#history button').filter({hasText:'Work'}).click();
 assert.equal(await mobile.inputValue('#box'),'draft A');
 assert.equal(await mobile.getByText('Original request',{exact:true}).count(),1);
 await mobile.fill('.prompt input[type=text]','unsent reply');
 await mobile.evaluate(()=>cut());
 await mobile.waitForFunction(()=>window.connections===2);
 await mobile.waitForFunction(()=>document.querySelector('.prompt input[type=text]'));
 assert.equal(await mobile.inputValue('.prompt input[type=text]'),'unsent reply');
 assert.equal(answers.length,0);
 await pages[0].getByText('Two',{exact:true}).click();
 await mobile.evaluate(()=>cut());
 await mobile.waitForFunction(()=>window.connections===3);
 await mobile.waitForSelector('.prompt input:checked');
 assert.equal(await mobile.locator('.prompt input:checked').inputValue(),'Two');
 assert.equal(answers.length,0);
 await pages[0].getByText('提交回答',{exact:true}).click();
 await pages[0].getByText('已提交回答',{exact:true}).waitFor();
 assert.deepEqual(answers,[{key,turn,qid,answers:['Two']}]);
 for(const p of pages){
  await p.evaluate(({turn,qid})=>{
   pushEvent({delta:'',control:'answered',turn,qid,answers:['Two']});
   pushEvent({delta:'continuing'});
  },{turn,qid});
  await p.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
  const status=await p.evaluate(()=>({waiting:!!document.querySelector('.prompt input:enabled'),text:document.querySelector('#messages').innerText.includes('continuing')}));
  console.log(p.viewportSize().width,status);
  assert.deepEqual(status,{waiting:false,text:true});
  assert.equal(await p.locator('.prompt input:checked').inputValue(),'Two');
  assert.equal(await p.locator('.prompt button:enabled').count(),0);
  await p.evaluate(q=>{
   pushEvent({delta:'',question:{...q,qid:'rpc-2'}});
  },question);
  await p.waitForSelector('.prompt input:enabled');
  assert.equal(await p.locator('.prompt input:enabled:checked').count(),0);
  assert.equal(await p.inputValue('.prompt input[type=text]:enabled'),'');
  await p.evaluate(({turn})=>pushEvent({delta:'',control:'answered',turn,qid:'rpc-2',answers:['One']}),{turn});
  await p.evaluate(()=>finish());await p.getByText('Complete',{exact:true}).waitFor();
 }
 assert.deepEqual(errors,[]);
}finally{await b.close()}
