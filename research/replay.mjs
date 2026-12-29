export default function replay(packet){
 const tags=new Set('div span p br b strong i em s u small blockquote code pre kbd hr h1 h2 h3 h4 h5 h6 table thead tbody tfoot tr th td ul ol li sub sup del mark section dl dt dd'.split(' '));
 const props=new Set('display color background-color font-size font-weight font-style line-height white-space text-align vertical-align overflow-wrap border-collapse border-spacing border-bottom-color border-bottom-width border-bottom-style padding-left padding-right padding-top padding-bottom margin-top margin-bottom'.split(' '));
 const main=document.querySelector('main');
 function restore(v){
  if(typeof v==='string')return document.createTextNode(v);
  const [tag,id,children]=v;
  if(tag==='mermaid'){
   const pre=document.createElement('pre');pre.dataset.diagram='mermaid';pre.textContent=children[0];return pre
  }
  if(tag==='media'){
   const [src,w,h,alt]=children;
   if(!/^data:image\/(?:png;base64,|svg\+xml;charset=utf-8,)/.test(src)||![w,h].every(n=>Number.isInteger(n)&&n>0&&n<=8192))throw Error();
   const frame=document.createElement('span'),img=new Image(w,h);
   frame.className='graphic';img.alt=alt;img.decoding='async';
   const save=document.createElement('button');save.textContent='保存 PNG';save.disabled=true;
   img.onload=()=>{save.disabled=false};
   img.onerror=()=>{frame.textContent='图形加载失败'};
   save.onclick=()=>{
    try{
     const canvas=document.createElement('canvas');
     if(w*h>16000000)throw Error();
     canvas.width=w;canvas.height=h;
     canvas.getContext('2d').drawImage(img,0,0,w,h);
     canvas.toBlob(blob=>{
      if(!blob){save.textContent='保存失败';return}
      const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='GPT-'+Date.now()+'.png';a.click();
      setTimeout(()=>URL.revokeObjectURL(a.href),30000)
     })
    }catch{save.textContent='保存失败'}
   };
   img.src=src;frame.append(img,save);return frame
  }
  if(!tags.has(tag))throw Error('unsupported tag');
  const el=document.createElement(tag);
  packet.styles[id].forEach((value,i)=>props.has(packet.properties[i])&&el.style.setProperty(packet.properties[i],value));
  for(const child of children)el.append(restore(child));
  return el
 }
 const now=performance.now();
 main.replaceChildren(restore(packet.root));
 const n=main.innerText.length;
 const table=main.querySelector('table');
 return {chars:n,tables:main.querySelectorAll('table').length,visible:!!table?.offsetHeight,cells:main.querySelectorAll('td').length,ms:Math.round(performance.now()-now),overflow:document.body.scrollWidth>innerWidth}
}
