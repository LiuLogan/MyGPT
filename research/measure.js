/* Research prototype: passive DOM only. Never export arbitrary HTML or attributes. */
(() => {
 const allowed=new Set('div span p br b strong i em s u small blockquote code pre kbd hr h1 h2 h3 h4 h5 h6 table thead tbody tfoot tr th td ul ol li sub sup del mark section dl dt dd'.split(' '));
 const skip=new Set('input form textarea select button script style iframe object embed img svg canvas video audio'.split(' '));
 const properties='display color background-color font-size font-weight font-style line-height white-space text-align vertical-align overflow-wrap border-collapse border-spacing border-bottom-color border-bottom-width border-bottom-style padding-left padding-right padding-top padding-bottom margin-top margin-bottom'.split(' ');
 const styles=[],ids=new Map(),unsupported={};
 // Export individual media only. Never serialize the live page, links or event handlers.
 const shapes=new Set('svg g path rect circle ellipse line polyline polygon text tspan title desc defs marker linearGradient radialGradient stop clipPath'.split(' '));
 const geometry='viewBox preserveAspectRatio x y dx dy x1 y1 x2 y2 width height rx ry r cx cy d points transform offset refX refY markerWidth markerHeight markerUnits orient gradientUnits gradientTransform'.split(' ');
 const paint='fill stroke stroke-width stroke-linecap stroke-linejoin stroke-dasharray fill-rule fill-opacity stroke-opacity opacity color font-size font-weight text-anchor dominant-baseline stop-color stop-opacity marker-start marker-mid marker-end clip-path'.split(' ');
 let remaining=2400000;
 function vector(root,w,h){
  const ids=new Map();
  for(const e of root.querySelectorAll('[id]'))ids.set(e.id,'s'+ids.size);
  let count=0;
  function clone(e){
   if(++count>1500||!shapes.has(e.localName))throw Error();
   const node=document.createElementNS('http://www.w3.org/2000/svg',e.localName);
   if(e.id&&ids.has(e.id))node.id=ids.get(e.id);
   for(const k of geometry){
    const v=e.getAttribute(k);
    if(v&&v.length<100000&&!/url|[\\;<>]/i.test(v))node.setAttribute(k,v)
   }
   const css=getComputedStyle(e);
   if(css.display==='none'||css.visibility==='hidden')node.setAttribute('display','none');
   for(const k of paint){
    const v=css.getPropertyValue(k);
    const ref=v.match(/^url\(["']?#([\w.-]+)["']?\)$/);
    if(ref&&ids.has(ref[1]))node.setAttribute(k,'url(#'+ids.get(ref[1])+')');
    else if(v&&!/url|[\\;<>]/i.test(v)&&/^[a-z0-9.,%() /+-]+$/i.test(v))node.setAttribute(k,v)
   }
   for(const child of e.childNodes){
    if(child.nodeType===3)node.append(child.data);
    if(child.nodeType===1)node.append(clone(child))
   }
   return node
  }
  const svg=clone(root);
  if(!svg.hasAttribute('viewBox'))svg.setAttribute('viewBox','0 0 '+w+' '+h);
  svg.setAttribute('width',w);svg.setAttribute('height',h);
  return 'data:image/svg+xml;charset=utf-8,'+encodeURIComponent(new XMLSerializer().serializeToString(svg))
 }
 function media(el,tag){
  const box=el.getBoundingClientRect();
  if(!box.width||!box.height||Math.max(box.width,box.height)<40||getComputedStyle(el).visibility==='hidden')return null;
  try{
   if(remaining<1000)throw Error();
   let url,w=Math.round(box.width),h=Math.round(box.height);
   if(tag==='svg')url=vector(el,w,h);
   else{
    w=el.naturalWidth||el.width;h=el.naturalHeight||el.height;
    if(tag==='img'&&!el.naturalWidth)throw Error();
    if(!w||!h||w*h>16000000)throw Error();
    const canvas=document.createElement('canvas');
    canvas.width=w;canvas.height=h;
    canvas.getContext('2d').drawImage(el,0,0);
    url=canvas.toDataURL('image/png')
   }
   if(!w||!h||Math.max(w,h)>8192||url.length>remaining||url==='data:,')throw Error();
   remaining-=url.length;
   return ['media',0,[url,w,h,(el.alt||el.getAttribute('aria-label')||'对话图形').slice(0,150)]]
  }catch{unsupported[tag]=(unsupported[tag]||0)+1;return '〔图形暂不可用〕'}
 }
 let budget=8000;
 function tree(el){
   if(--budget<0)throw Error('sample limit');
   if(el.nodeType===3)return el.data;
   if(el.nodeType!==1)return null;
   const tag=el.localName;
   if(['img','svg','canvas'].includes(tag))return media(el,tag);
   if(tag==='pre'){
    const code=el.querySelector('code')||el;
    const raw=code.textContent.trim();
    if(raw.length<=20000&&(/^(?:flowchart|graph)\s+(?:TB|TD|BT|RL|LR)\b|^(?:sequenceDiagram|classDiagram|stateDiagram-v2|erDiagram|mindmap|gantt|pie|journey|gitGraph)\b/.test(raw)||code.matches('.language-mermaid,[data-language=mermaid]')||el.matches('.language-mermaid,[data-language=mermaid]'))&&!el.parentElement.querySelector('svg[width="100%"],svg[id^="mermaid"]')){
     return ['mermaid',0,[raw]]
    }
   }
   if(tag==='button'){
    const image=el.querySelector('img');
    if(image&&image.getBoundingClientRect().width>=80)return media(image,'img')
   }
   if(skip.has(tag)){unsupported[tag]=(unsupported[tag]||0)+1;return null}
   const css=getComputedStyle(el);
   if(css.display==='none'||css.visibility==='hidden')return null;
   const style=properties.map(k=>css.getPropertyValue(k)).join(';');
   if(!ids.has(style)){ids.set(style,styles.length);styles.push(style.split(';'))}
   return [allowed.has(tag)?tag:'span',ids.get(style),[...el.childNodes].map(tree).filter(v=>v!==null)];
 }
 const selector='main [data-user-message-bubble],main [data-chatgpt-assistant-response] [data-response-body],main [data-dil-response],main [data-message-author-role=user],main [data-message-author-role=assistant] .markdown';
 const all=[...document.querySelectorAll(selector)].filter(el=>!el.parentElement.closest(selector)&&el.getClientRects().length&&getComputedStyle(el).visibility==='visible');
 if(!all.length)return null;
 const roles=all.map(el=>el.matches('[data-user-message-bubble],[data-message-author-role=user]')?'user':'assistant');
 if(!roles.includes('assistant'))return null;
 const messages=all.map(tree);
 if(messages.some(m=>!m))return null;
 const wrapper=styles.push([])-1;
 return {root:['section',wrapper,messages],roles,styles,properties,unsupported,sourceTables:all.reduce((n,e)=>n+e.querySelectorAll('table').length,0)};
})()
