const ws=require('ws');
const socket=new ws(process.env.LAB_URL,{headers:{Authorization:'Bearer '+process.env.LAB_TOKEN},handshakeTimeout:4000,maxPayload:64*1024*1024});
socket.on('open',()=>{
 const input=require('node:readline').createInterface({input:process.stdin});
 input.on('line',line=>socket.send(line));
 input.on('close',()=>socket.close());
});
socket.on('message',data=>process.stdout.write(data.toString()+'\n'));
socket.on('error',()=>process.exit(1));
socket.on('close',()=>process.exit());
