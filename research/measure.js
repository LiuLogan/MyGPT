/* Research prototype: passive DOM only. Never export arbitrary HTML or attributes. */
(() => {
 const allowed=new Set('div span p br b strong i em s u small blockquote code pre kbd hr h1 h2 h3 h4 h5 h6 table thead tbody tfoot tr th td ul ol li sub sup del mark section dl dt dd'.split(' '));
 const skip=new Set('input form textarea select button script style iframe object embed img svg canvas video audio'.split(' '));
 const properties='display color background-color font-size font-weight font-style line-height white-space text-align vertical-align overflow-wrap border-collapse border-spacing border-bottom-color border-bottom-width border-bottom-style padding-left padding-right padding-top padding-bottom margin-top margin-bottom'.split(' ');
 const styles=[],ids=new Map(),unsupported={};
 let budget=8000;
 function tree(el){
   if(--budget<0)throw Error('sample limit');
   if(el.nodeType===3)return el.data;
   if(el.nodeType!==1)return null;
   const tag=el.localName;
   if(skip.has(tag)){unsupported[tag]=(unsupported[tag]||0)+1;return null}
   const css=getComputedStyle(el);
   if(css.display==='none'||css.visibility==='hidden')return null;
   const style=properties.map(k=>css.getPropertyValue(k)).join(';');
   if(!ids.has(style)){ids.set(style,styles.length);styles.push(style.split(';'))}
   return [allowed.has(tag)?tag:'span',ids.get(style),[...el.childNodes].map(tree).filter(v=>v!==null)];
 }
 const selector='main [data-user-message-bubble],main [data-dil-response],main [data-message-author-role=user],main [data-message-author-role=assistant] .markdown';
 const all=[...document.querySelectorAll(selector)].filter(el=>!el.parentElement.closest(selector)&&el.getClientRects().length);
 if(!all.length)return null;
 const roles=all.map(el=>el.matches('[data-user-message-bubble],[data-message-author-role=user]')?'user':'assistant');
 if(!roles.includes('assistant'))return null;
 const messages=all.map(tree);
 const wrapper=styles.push([])-1;
 return {root:['section',wrapper,messages],roles,styles,properties,unsupported,sourceTables:all.reduce((n,e)=>n+e.querySelectorAll('table').length,0)};
})()
