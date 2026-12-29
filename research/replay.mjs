export default function replay(packet){
 const tags=new Set('div span p br b strong i em s u small blockquote code pre kbd hr h1 h2 h3 h4 h5 h6 table thead tbody tfoot tr th td ul ol li sub sup del mark section dl dt dd'.split(' '));
 const props=new Set('display color background-color font-size font-weight font-style line-height white-space text-align vertical-align overflow-wrap border-collapse border-spacing border-bottom-color border-bottom-width border-bottom-style padding-left padding-right padding-top padding-bottom margin-top margin-bottom'.split(' '));
 const main=document.querySelector('main');
 function restore(v){
  if(typeof v==='string')return document.createTextNode(v);
  const [tag,id,children]=v;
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
