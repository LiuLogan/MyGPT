import replay from './replay.mjs';
import {ConversationCache} from './cache.mjs';
const $=s=>document.querySelector(s),main=$('main'),small=matchMedia('(max-width:740px)');
const cache=new ConversationCache(6,55000),positions=new Map();
const fresh=location.hash.slice(1);
if(fresh){history.replaceState(null,'','/');sessionStorage.clear();sessionStorage.setItem('key',fresh)}
let auth=sessionStorage.getItem('key'),active='',displayed=null;
const drafts=new Map(),draft=$('#draft'),copy=$('#copyDraft');
let copyVersion=0;
function resizeDraft(){
 draft.style.height='auto';
 draft.style.height=draft.scrollHeight+'px'
}
function edit(){
 copyVersion++;copy.disabled=!draft.value;copy.textContent='复制草稿';resizeDraft()
}
draft.oninput=edit;
addEventListener('resize',resizeDraft);
copy.onclick=async()=>{
 const version=++copyVersion;
 try{
  await navigator.clipboard.writeText(draft.value);
  if(version===copyVersion)copy.textContent='已复制'
 }catch{
  if(version!==copyVersion)return;
  draft.focus();draft.select();copy.textContent='请手动复制'
 }
 setTimeout(()=>{if(version===copyVersion)copy.textContent='复制草稿'},1800)
};
function switchDraft(key){
 if(active===key)return;
 if(draft.value)drafts.set(active,[draft.value,draft.selectionStart,draft.selectionEnd,draft.scrollTop]);
 else drafts.delete(active);
 active=key;
 const [value,start,end,top]=drafts.get(key)||['',0,0,0];
 draft.value=value;edit();draft.setSelectionRange(start,end);draft.scrollTop=top
}
function eraseDrafts(){
 visibleDiagrams.disconnect();
 drafts.clear();draft.value='';copyVersion++;$('footer').hidden=true
}
function sidebar(open){
 document.body.classList.toggle('open',open);
 $('#toggle').setAttribute('aria-expanded',String(open))
}
function clear(){
 eraseDrafts();auth=null;cache.clear();positions.clear();sessionStorage.clear();
 active='';displayed=null;$('#listInfo').textContent='';main.replaceChildren();$('#list').replaceChildren();
 $('h1').textContent='GPT';$('#refresh').hidden=true;
 $('#notice').textContent='请用本机启动时显示的私人链接打开。';sidebar(false)
}
$('#leave').onclick=clear;
$('#toggle').onclick=()=>sidebar(!document.body.classList.contains('open'));
$('#close').onclick=$('#shade').onclick=()=>sidebar(false);
document.addEventListener('keydown',e=>{if(e.key==='Escape')sidebar(false)});
addEventListener('pagehide',()=>{eraseDrafts();cache.clear();main.replaceChildren();$('#list').replaceChildren()});
addEventListener('pageshow',e=>{if(e.persisted)location.reload()});
async function get(key,signal){
 if(!auth)return {denied:true};
 const r=await fetch('/history/'+key,{headers:{Authorization:'Bearer '+auth},cache:'no-store',signal});
 if(r.status===401||r.status===403)return {denied:true};
 if(!r.ok)throw Error();
 return r.json()
}
const visibleDiagrams=new IntersectionObserver(entries=>{
 for(const {target,isIntersecting} of entries){
  if(!isIntersecting||!target.isConnected)continue;
  visibleDiagrams.unobserve(target);
  diagram(target,target.previousElementSibling)
 }
},{root:main,rootMargin:'400px'});
function diagram(pre,copyButton){
 const raw=pre.textContent;
 if(!raw||raw.length>20000||/^\s*---|%%\s*\{|^\s*click\s/im.test(raw))return;
 const frame=document.createElement('iframe'),label=document.createElement('small');
 frame.sandbox='allow-scripts';frame.src='/diagram.html';frame.title='Mermaid 图表';
 frame.className='diagram';label.textContent='正在绘制 Mermaid…';
 pre.before(frame,label);
 const stop=()=>{clearTimeout(timer);window.removeEventListener('message',receive);observer.disconnect()};
 const fail=()=>{stop();frame.remove();label.textContent='图表未能绘制，已保留源码。'};
 const timer=setTimeout(fail,12000);
 const observer=new MutationObserver(()=>{if(!frame.isConnected)stop()});
 observer.observe(main,{childList:true});
 function receive(e){
  if(e.source!==frame.contentWindow||e.origin!=='null')return;
  if(e.data==='ready'){frame.contentWindow.postMessage(raw,'*');return}
  if(!Number.isFinite(e.data)||e.data<=0)return fail();
  stop();label.remove();frame.style.height=Math.min(680,Math.ceil(e.data)+8)+'px';
  const details=document.createElement('details'),summary=document.createElement('summary');
  summary.textContent='Mermaid 源码';frame.after(details);details.append(summary,copyButton,pre)
 }
 window.addEventListener('message',receive)
}
function decorate(packet){
 visibleDiagrams.disconnect();
 const messages=main.firstElementChild.children;
 for(let i=0;i<messages.length;i++)messages[i].dataset.role=packet.roles[i];
 for(const code of main.querySelectorAll('pre')){
  const b=document.createElement('button');b.className='copy';b.textContent='复制代码';
  b.onclick=async()=>{
   try{await navigator.clipboard.writeText(code.textContent);b.textContent='已复制'}
   catch{const range=document.createRange();range.selectNodeContents(code);getSelection().removeAllRanges();getSelection().addRange(range);b.textContent='已选中，请复制'}
   setTimeout(()=>b.textContent='复制代码',1800)
  };
  code.before(b);if(code.dataset.diagram)visibleDiagrams.observe(code)
 }
 const missing=packet.unsupported||{};
 $('#tip').textContent=(Object.keys(missing).length?'部分图形、附件或控件未转发。':'')+'仅显示官方网页已加载部分。'
}
function openChat(key,title){
 if(!auth)return;
 if(active&&displayed)positions.set(active,main.scrollTop);
 const same=active===key;
 switchDraft(key);$('h1').textContent=title;$('#refresh').hidden=!key;
 $('#home').toggleAttribute('aria-current',!key);
 if(!same){visibleDiagrams.disconnect();$('#tip').textContent=''}
 for(const b of $('#list').children)b.toggleAttribute('aria-current',b.dataset.key===key);
 if(small.matches)sidebar(false);
 if(!key){
  displayed=null;main.replaceChildren();$('#notice').textContent='可直接写草稿，或从左侧菜单选择对话。';return
 }
 cache.open(key,get,({data,state})=>{
  if(active!==key)return;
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

  $('#listInfo').textContent=result.items.length+' 条可见对话'
 }catch{if(auth)$('#listInfo').textContent='列表暂不可用，请检查服务器浏览器登录和网络。'}
 finally{$('#reload').disabled=false}
}
$('#reload').onclick=list;
$('#home').onclick=()=>openChat('','独立草稿');
if(auth){
 $('footer').hidden=false;sidebar(!small.matches);$('#home').click();edit();list()
}else clear();
