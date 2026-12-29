/** A cache belongs to one authenticated browser/account. Dispose on identity changes. */
export class ConversationCache {
 #entries=new Map();
 #version=0;
 #pending;
 constructor(limit=6,timeout=8000){
  if(!Number.isInteger(limit)||limit<1)throw RangeError();
  this.limit=limit;this.timeout=timeout;
 }
 clear(){
  this.#version++;
  this.#pending?.abort();
  this.#entries.clear();
 }
 async open(key,read,paint){
  const version=++this.#version;
  this.#pending?.abort();
  const req=this.#pending=new AbortController();
  const old=this.#entries.get(key);
  // Clear unrelated history immediately, only a matching key may stay visible.
  paint({key,data:old??null,state:old?'cached':'loading'});
  const timer=setTimeout(()=>req.abort(),this.timeout);
  try{
   const next=await Promise.race([read(key,req.signal),new Promise((_,reject)=>{
    req.signal.addEventListener('abort',()=>reject(Error('cancelled')),{once:true});
   })]);
   if(version!==this.#version)return;
   if(next?.denied){
    this.clear();paint({key,data:null,state:'denied'});return;
   }
   if(next?.deleted){
    this.#entries.delete(key);paint({key,data:null,state:'deleted'});return;
   }
   if(next?.key!==key||!next.revision||!next.data?.root)throw Error('invalid or empty response');
   const entry=next.revision===old?.revision?old:{revision:next.revision,packet:next.data};
   this.#entries.delete(key);this.#entries.set(key,entry);
   if(this.#entries.size>this.limit)this.#entries.delete(this.#entries.keys().next().value);
   paint({key,data:entry,state:entry===old?'unchanged':'ready'});
  }catch{
   if(version===this.#version)paint({key,data:old??null,state:old?'stale':'unavailable'});
  }finally{clearTimeout(timer)}
 }
}
