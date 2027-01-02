import os, pathlib, subprocess, json, time, sys
def rpc(p,method,params,ident):
    p.stdin.write((json.dumps(dict(id=ident,method=method,params=params))+'\n').encode())
    p.stdin.flush()
    for l in p.stdout:
        msg=json.loads(l)
        if msg.get('id')==ident:
            if 'error' in msg:raise ValueError(str(msg['error'])[:230])
            return msg['result']
    raise RuntimeError('app-server stopped')
def start():

    command=([sys.executable,'-u',__file__] if os.name=='posix' else
             ['node',str(pathlib.Path(__file__).with_name('client.cjs'))])
    p=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    rpc(p,'initialize',dict(clientInfo=dict(name='local_preview',version='0.1.0'),capabilities=dict(experimentalApi=True)),1)
    p.stdin.write(b'{"method":"initialized"}\n')
    p.stdin.flush()
    return p

def codex_root():
    return pathlib.Path(os.environ.get('CODEX_HOME') or pathlib.Path.home()/'.codex')

async def unix_bridge():
    import asyncio, aiohttp
    stream=asyncio.StreamReader(limit=8*1024*1024)
    await asyncio.get_running_loop().connect_read_pipe(lambda:asyncio.StreamReaderProtocol(stream),sys.stdin.buffer)
    async with aiohttp.ClientSession(connector=aiohttp.UnixConnector(path=os.environ['LAB_SOCKET'])) as client:
        async with client.ws_connect('http://localhost/',max_msg_size=64*1024*1024) as ws:
            async def send():
                while line:=await stream.readline():
                    await ws.send_str(line.decode())
            async def receive():
                async for msg in ws:
                    if msg.type!=aiohttp.WSMsgType.TEXT:break
                    print(msg.data,flush=True)
            done,pending=await asyncio.wait([asyncio.create_task(send()),asyncio.create_task(receive())],return_when=asyncio.FIRST_COMPLETED)
            for task in pending:task.cancel()
            for task in done:task.result()

if __name__=='__main__':
    import asyncio
    asyncio.run(unix_bridge())
