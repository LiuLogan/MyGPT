if(parent!==window){
 let used=false;
 addEventListener('message',async e=>{
  if(used||e.source!==parent||e.origin!==location.origin||typeof e.data!=='string')return;
  used=true;
  try{
   if(e.data.length>20000||/^\s*---|%%\s*\{|^\s*click\s/im.test(e.data))throw Error();
   mermaid.initialize({startOnLoad:false,securityLevel:'strict',maxEdges:300,maxTextSize:20000,htmlLabels:false,theme:matchMedia('(prefers-color-scheme:dark)').matches?'dark':'default'});
   const {svg}=await mermaid.render('diagram',e.data);
   const doc=new DOMParser().parseFromString(svg,'image/svg+xml');
   if(doc.documentElement.localName!=='svg')throw Error();
   const node=document.importNode(doc.documentElement,true);
   document.body.replaceChildren(node);
   parent.postMessage(node.getBoundingClientRect().height,e.origin)
  }catch{parent.postMessage('failed',e.origin)}
 });
 parent.postMessage('ready',location.origin)
}
