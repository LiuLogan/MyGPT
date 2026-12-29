/** Replay a fixture stream after a cached response, no model request. */
export default async function streamTrial(){
 const main=document.querySelector('main');
 const history=main.firstElementChild;
 main.style.height='160px';
 main.scrollTop=40;
 const before=main.scrollTop;
 const sel=getSelection(),range=document.createRange();
 const walker=document.createTreeWalker(history,NodeFilter.SHOW_TEXT);
 let text;
 while((text=walker.nextNode())&&text.length<3){}
 if(!text||!before)throw Error('need selectable, scrollable sample');
 range.setStart(text,0);range.setEnd(text,3);sel.removeAllRanges();sel.addRange(range);
 const selection=sel.toString();
 const live=main.appendChild(document.createElement('section'));
 const source=document.createElement('div'),p=source.appendChild(document.createElement('p'));
 let deltas=0,previous='';
 const observer=new MutationObserver(()=>{
   const next=source.textContent;
   if(!next.startsWith(previous))throw Error('not an append');
   live.append(document.createTextNode(next.slice(previous.length)));
   previous=next;deltas++;
 });
 observer.observe(source,{subtree:true,characterData:true,childList:true});
 for(const chunk of ['正在','生成','回复','。']){
   p.append(chunk);
   await new Promise(requestAnimationFrame);
 }
 observer.disconnect();
 return {deltas,content:live.textContent===source.textContent,sameHistory:main.firstElementChild===history,
   selected:selection===sel.toString(),stable:before===main.scrollTop};
}
