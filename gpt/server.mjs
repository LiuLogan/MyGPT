import http from 'node:http';
import {randomBytes} from 'node:crypto';
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
import {readFileSync} from 'node:fs';
import {gzipSync} from 'node:zlib';
import {fileURLToPath} from 'node:url';
const exec=promisify(execFile);
const root=fileURLToPath(new URL('../',import.meta.url));
export async function source(key){
 // Never accept URLs, container names, scripts or shell fragments from the browser.
 if(!/^(index|[a-f0-9]{64})$/.test(key))throw Error('invalid key');
 const {stdout}=await exec('wsl.exe',['-d','OwuMobile','-u','root','-e','bash','-c',
  'set -eu; pid=$(docker inspect -f "{{.State.Pid}}" personal-owner-chatgpt-browser-1); test "$pid" -gt 1; exec nsenter -t "$pid" -n /opt/mygpt-reader/env/bin/python -B gpt/source.py "$1"','source',key],
  {cwd:root,windowsHide:true,timeout:65000,maxBuffer:4*1024*1024});
 return JSON.parse(stdout);
}
const paths=new Map([['/','gpt/index.html'],['/ui.mjs','gpt/ui.mjs'],['/cache.mjs','research/cache.mjs'],['/replay.mjs','research/replay.mjs'],['/style.css','gpt/style.css']]);
export async function start(read=source,port=0){
 const token=randomBytes(32).toString('base64url'),pending=new Map();
 let origin;
 const server=http.createServer(async(req,res)=>{
  const send=(code,body='',type='text/plain')=>{
   res.writeHead(code,{'Content-Type':type+'; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'none'; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",'Content-Encoding':'gzip'});
   res.end(gzipSync(body))
  };
  if(req.headers.host!==origin?.slice(7)||req.method!=='GET')return send(403);
  const path=req.url;
  try{
   if(paths.has(path))return send(200,readFileSync(root+paths.get(path)),path==='/'?'text/html':path.endsWith('.css')?'text/css':'text/javascript');
   if(req.headers.authorization!=='Bearer '+token)return send(401);
   const key=path.match(/^\/history\/(index|[a-f0-9]{64})$/)?.[1];
   if(!key)return send(404);
   if(!pending.has(key)){
    if(pending.size>=3)return send(429);
    pending.set(key,Promise.resolve().then(()=>read(key)).finally(()=>pending.delete(key)))
   }
   const value=await pending.get(key);
   send(value.error?503:200,JSON.stringify(value),'application/json')
  }catch{send(503)}
 });
 await new Promise((resolve,reject)=>server.once('error',reject).listen(port,'127.0.0.1',resolve));
 origin='http://127.0.0.1:'+server.address().port;
 return {server,origin,url:origin+'/#'+token};
}
if(process.argv[1]===fileURLToPath(import.meta.url)){
 const {url}=await start(source,19478);
 if(process.argv.includes('--open')){
  // The fragment is generated locally, never taken from request parameters.
  exec('rundll32.exe',['url.dll,FileProtocolHandler',url],{windowsHide:true})
    .catch(()=>console.log('Private preview link:',url));
  console.log('GPT local preview at 127.0.0.1:19478. Close this window to stop.');
 }else console.log('GPT local preview (private link):',url);
}
