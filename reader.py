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

    p=subprocess.Popen(['node',str(pathlib.Path(__file__).with_name('client.cjs'))],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    rpc(p,'initialize',dict(clientInfo=dict(name='local_preview',version='0.1.0'),capabilities=dict(experimentalApi=True)),1)
    p.stdin.write(b'{"method":"initialized"}\n')
    p.stdin.flush()
    return p
