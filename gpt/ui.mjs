import replay from './replay.mjs';
import {ConversationCache} from './cache.mjs';
const $=s=>document.querySelector(s),main=$('main'),small=matchMedia('(max-width:740px)');
const cache=new ConversationCache(6,55000),positions=new Map();
const fresh=location.hash.slice(1);
if(fresh){history.replaceState(null,'','/');sessionStorage.clear();sessionStorage.setItem('key',fresh)}
let auth=sessionStorage.getItem('key'),active='',displayed=null;
function sidebar(open){
 document.body.classList.toggle('open',open);
 $('#toggle').setAttribute('aria-expanded',String(open))
}
function clear(){
 auth=null;cache.clear();positions.clear();sessionStorage.clear();
 active='';displayed=null;$('#listInfo').textContent='';main.replaceChildren();$('#list').replaceChildren();
 $('h1').textContent='GPT';$('#refresh').hidden=true;
 $('#notice').textContent='请用本机启动时显示的私人链接打开。';sidebar(false)
}
$('#leave').onclick=clear;
$('#toggle').onclick=()=>sidebar(!document.body.classList.contains('open'));
$('#close').onclick=$('#shade').onclick=()=>sidebar(false);
document.addEventListener('keydown',e=>{if(e.key==='Escape')sidebar(false)});
addEventListener('pagehide',()=>{cache.clear();main.replaceChildren();$('#list').replaceChildren()});
addEventListener('pageshow',e=>{if(e.persisted)location.reload()});
async function get(key,signal){
 if(!auth)return {denied:true};
 const r=await fetch('/history/'+key,{headers:{Authorization:'Bearer '+auth},cache:'no-store',signal});
 if(r.status===401||r.status===403)return {denied:true};
 if(!r.ok)throw Error();
 return r.json()
}
function decorate(packet){
 const messages=main.firstElementChild.children;
 for(let i=0;i<messages.length;i++)messages[i].dataset.role=packet.roles[i];
 for(const code of main.querySelectorAll('pre')){
  const b=document.createElement('button');b.className='copy';b.textContent='复制代码';
  b.onclick=async()=>{
   try{await navigator.clipboard.writeText(code.textContent);b.textContent='已复制'}
   catch{const range=document.createRange();range.selectNodeContents(code);getSelection().removeAllRanges();getSelection().addRange(range);b.textContent='已选中，请复制'}
   setTimeout(()=>b.textContent='复制代码',1800)
  };
  code.before(b)
 }
 const missing=packet.unsupported||{};
 $('#tip').textContent=(Object.keys(missing).length?'部分图形、附件或控件未转发。':'')+'仅显示官方网页已加载部分。'
}
function openChat(key,title){
 if(!auth)return;
 if(active&&displayed)positions.set(active,main.scrollTop);
 const same=active===key;
 active=key;$('h1').textContent=title;$('#refresh').hidden=false;
 for(const b of $('#list').children)b.toggleAttribute('aria-current',b.dataset.key===key);
 if(small.matches)sidebar(false);
 cache.open(key,get,({data,state})=>{
  if(state==='denied')return clear();
  $('#notice').textContent=({loading:'正在打开官方对话…',cached:'已显示缓存，正在检查更新…',stale:'更新失败，已保留缓存。',unavailable:'未能读取对话，请点刷新对话重试。'})[state]||'';
  if(!data){displayed=null;main.replaceChildren();return}
  if(displayed===data)return;
  if(displayed&&state==='ready'&&(getSelection().toString()||main.scrollTop>16)&&!same){
   $('#notice').textContent='有更新，点刷新对话查看。';return
  }
  replay(data.packet);decorate(data.packet);displayed=data;
  main.scrollTop=positions.get(key)||0
 })
}
$('#refresh').onclick=()=>openChat(active,$('h1').textContent);
async function list(){
 $('#reload').disabled=true;$('#listInfo').textContent='读取列表中…';
 try{
  const result=await get('index',AbortSignal.timeout(12000));
  if(result.denied||!auth)return clear();
  if(!result.items?.length)throw Error();
  $('#list').replaceChildren(...result.items.map(({key,title})=>{
   const b=document.createElement('button');b.textContent=title;b.dataset.key=key;
   b.toggleAttribute('aria-current',key===active);b.onclick=()=>openChat(key,title);return b
  }));
  if(!active)$('#notice').textContent='选择一条对话开始阅读。';
  $('#listInfo').textContent=result.items.length+' 条可见对话'
 }catch{if(auth)$('#listInfo').textContent='列表暂不可用，请检查服务器浏览器登录和网络。'}
 finally{$('#reload').disabled=false}
}
$('#reload').onclick=list;
sidebar(true);list();
