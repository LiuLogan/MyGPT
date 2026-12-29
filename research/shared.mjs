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
writeFileSync(join(home,'config.toml'),'model_provider="mock"\n[model_providers.mock]\nname="test"\nbase_url="http://127.0.0.1:'+mockPort+'/v1"\nwire_api="responses"\n');
const url='ws://127.0.0.1:'+port;
const env={CODEX_HOME:home};
for(const k of ['Path','SystemRoot','TEMP','TMP','USERPROFILE','LOCALAPPDATA','APPDATA','COMSPEC'])if(process.env[k])env[k]=process.env[k];
const server=spawn(cli,['app-server','--listen',url,'--ws-auth','capability-token','--ws-token-sha256',createHash('sha256').update(token).digest('hex')],{env,cwd:home,windowsHide:true,stdio:'ignore'});
let seq=0;
async function connect(){
 const ws=new WebSocket(url,{headers:{Authorization:'Bearer '+token}});
 await once(ws,'open'); clients.push(ws);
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
 const b=await connect(),model='gpt-6.3-astra';
 const {thread}=await a.rpc('thread/start',{model,cwd:home,sandbox:'read-only',approvalPolicy:'never'});
 const threadId=thread.id;
 const read=async c=>(await c.rpc('thread/read',{threadId,includeTurns:false})).thread;
 assert((await b.rpc('thread/loaded/list',{})).data.includes(threadId));
 await b.rpc('thread/settings/update',{threadId,model,effort:'medium'});
 assert.equal((await read(a)).reasoningEffort,'medium');
 console.log('PASS shared thread and settings');

 await a.rpc('turn/start',{threadId,input:[{type:'text',text:'offline',text_elements:[]}]});
 for(let i=0;i<60&&!seen.length;i++)await sleep(100);
 assert.deepEqual(seen,['medium']);
 await b.rpc('thread/resume',{threadId,excludeTurns:true});
 a.ws.close();
 const c=await connect();
 assert.equal((await read(c)).id,threadId);
 for(let i=0;i<60&&!b.events.some(m=>m.method==='turn/completed');i++)await sleep(100);
 const turn=b.events.find(m=>m.method==='turn/completed')?.params.turn;
 assert.equal(turn?.status,'completed');
 assert.deepEqual(seen,['medium']);
 console.log('PASS initiating client exited, peer received completion, third client read same thread, one mock call');
}finally{
 for(const c of clients)c.terminate();
 server.kill();mock.closeAllConnections();mock.close();
}
