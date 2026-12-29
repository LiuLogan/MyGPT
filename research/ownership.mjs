/** Two independent clients, one disposable local server, no real model. */
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {randomBytes,createHash} from 'node:crypto';
import {once} from 'node:events';
import {mkdtempSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import http from 'node:http';
import {setTimeout as sleep} from 'node:timers/promises';
import WebSocket from 'ws';
const cli=process.argv[2];
assert(cli,'Pass the installed codex executable path');
const home=mkdtempSync(join(tmpdir(),'mygpt-r1-'));
const token=randomBytes(32).toString('hex');
const mock=http.createServer(async (req,res)=>{
 if(!req.url.endsWith('/responses'))return res.writeHead(404).end();
 let data='';for await(const chunk of req)data+=chunk;
 seen.push(JSON.parse(data).reasoning?.effort);
 res.writeHead(200,{'Content-Type':'text/event-stream'});
 res.write('data: {"type":"response.created","response":{"id":"r"}}\n\n');
 await sleep(1800);
 res.end('data: {"type":"response.completed","response":{"id":"r","status":"completed","output":[]}}\n\n');
});
const seen=[],clients=[];
const listen=async s=>{s.listen(0,'127.0.0.1');await once(s,'listening');return s.address().port};
const mockPort=await listen(mock),probe=http.createServer(),port=await listen(probe);probe.close();
writeFileSync(join(home,'config.toml'),'thread_unload_delay_secs=2\nmodel_provider="mock"\n[model_providers.mock]\nname="test"\nbase_url="http://127.0.0.1:'+mockPort+'/v1"\nwire_api="responses"\n');
const url='ws://127.0.0.1:'+port;
const env={CODEX_HOME:home};
for(const k of ['Path','SystemRoot','TEMP','TMP','USERPROFILE','LOCALAPPDATA','APPDATA','COMSPEC'])if(process.env[k])env[k]=process.env[k];

import {Duplex} from 'node:stream';
import {createInterface} from 'node:readline';
const unix=process.argv.includes('--unix');
const options={env,cwd:home,windowsHide:true};
const server=spawn(cli,unix?['app-server','--listen','unix://']:['app-server','--listen',url,'--ws-auth','capability-token','--ws-token-sha256',createHash('sha256').update(token).digest('hex')],{...options,stdio:'ignore'});
let seq=0,desk;
const peers=[];
async function connect(stdio=false){
 let ws;
 if(stdio){
  desk=spawn(cli,['app-server','--analytics-default-enabled'],{...options,stdio:['pipe','pipe','ignore']});
  const reader=createInterface({input:desk.stdout});
  ws={on:(_,cb)=>reader.on('line',cb),send:d=>desk.stdin.write(d+'\n')};
 }else{
  if(unix){
   const child=spawn(cli,['app-server','proxy'],{...options,stdio:['pipe','pipe','ignore']});peers.push(child);
   const sock=Duplex.from({readable:child.stdout,writable:child.stdin});
   sock.setTimeout=sock.setNoDelay=()=>sock;
   ws=new WebSocket('ws://localhost/',{createConnection:()=>sock,handshakeTimeout:3500});
  }else ws=new WebSocket(url,{headers:{Authorization:'Bearer '+token}});
  await once(ws,'open');clients.push(ws);
 }
 const events=[],pending=new Map();
 ws.on('message',raw=>{const msg=JSON.parse(raw);if(msg.method)events.push(msg);else pending.get(msg.id)?.(msg)});
 async function rpc(method,params){
  const id=++seq;
  return new Promise((resolve,reject)=>{
   const timer=setTimeout(()=>reject(Error(method+' timeout')),9000);
   pending.set(id,m=>{clearTimeout(timer);pending.delete(id);m.error?reject(Error(method+': '+m.error.message)):resolve(m.result)});
   ws.send(JSON.stringify({method,params,id}));
  });
 }
 await rpc('initialize',{clientInfo:{name:'relay_probe',version:'1'},capabilities:{experimentalApi:true}});
 ws.send(JSON.stringify({method:'initialized'}));
 return {ws,rpc,events};
}
try{
 let a;for(let n=0;n<35&&!a;n++){await sleep(200);a=await connect().catch(()=>null)}
 assert(a,'listener not ready');

 const b=await connect(true),model='gpt-6.3-astra';
 const start=async client=>(await client.rpc('thread/start',{model,cwd:home,sandbox:'read-only',approvalPolicy:'never'})).thread.id;
 const loaded=async(c,id)=>(await c.rpc('thread/loaded/list',{})).data.includes(id);
 const attempt=async(c,m,p)=>{
  try{await c.rpc(m,p);return 'accepted'}catch(e){return e.message.replace(/[0-9a-f-]{30,}/ig,'[id]').slice(0,125)}
 };
 const id=await start(a),threadId=await start(b);
 console.log('listener',unix?'unix':'ws','stdio sees listener thread',await loaded(b,id),'listener sees stdio thread',await loaded(a,threadId));
 await b.rpc('thread/settings/update',{threadId,model,effort:'medium'});
 await b.rpc('turn/start',{threadId,input:[{type:'text',text:'offline',text_elements:[]}]});
 for(let i=0;i<90&&!b.events.some(e=>e.method==='turn/completed');i++)await sleep(100);
 assert.deepEqual(seen,['medium']);
 const read=async c=>(await c.rpc('thread/read',{threadId,includeTurns:false})).thread.reasoningEffort;
 console.log('read persisted',await read(a),'loaded after read',await loaded(a,threadId));
 console.log('cross settings',await attempt(a,'thread/settings/update',{threadId,effort:'low'}),'stdio value',await read(b));
 console.log('concurrent resume',await attempt(a,'thread/resume',{threadId,excludeTurns:true}));
 console.log('still loaded by stdio',await loaded(b,threadId));
 if(process.argv.includes('--handoff')){
  console.log('non-owner unsubscribe',await a.rpc('thread/unsubscribe',{threadId}),'still loaded by owner',await loaded(b,threadId));
  const other=await start(b);
  console.log('second thread open, first still loaded',await loaded(b,threadId));
  console.log('owner unsubscribe',await b.rpc('thread/unsubscribe',{threadId}));
  for(let i=0;i<45&&await loaded(b,threadId);i++)await sleep(100);
  await sleep(500);
  console.log('owner loaded now',await loaded(b,threadId),'both alive',desk.exitCode===null&&server.exitCode===null);
  const transfer=await attempt(a,'thread/resume',{threadId,excludeTurns:true});
  console.log('handoff',transfer);
  if(transfer==='accepted'){
   await a.rpc('thread/settings/update',{threadId,effort:'low'});
   await a.rpc('turn/start',{threadId,input:[{type:'text',text:'handoff',text_elements:[]}]});
   for(let i=0;i<85&&!a.events.some(e=>e.method==='turn/completed');i++)await sleep(100);
   console.log('mock effort sequence',seen);
   console.log('return unsubscribe',await a.rpc('thread/unsubscribe',{threadId}));
   for(let i=0;i<50&&await loaded(a,threadId);i++)await sleep(100);
   await sleep(500);
   console.log('return resume',await attempt(b,'thread/resume',{threadId,excludeTurns:true}),'stdio reads',await read(b));
  }
 }else{
 desk.stdin.end();
 for(let i=0;i<40&&desk.exitCode===null;i++)await sleep(100);
 console.log('after stdio exit',desk.exitCode,await attempt(a,'thread/resume',{threadId,excludeTurns:true}));
 console.log('after release setting',await attempt(a,'thread/settings/update',{threadId,effort:'low'}),await read(a));
 }
}finally{
 for(const c of clients)c.terminate();
 for(const p of peers)p.kill();desk?.kill();
 server.kill();mock.closeAllConnections();mock.close();
}
