"""Primary browser and one independently expiring test browser. Only hashes survive a restart."""
import hashlib, json, secrets, time
from pathlib import Path
from aiohttp import web

root=Path('/var/lib/codex-relay')
cookie='__Host-codex-relay'
def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def save(name,value,ttl):
    tmp=root/(name+'.tmp')
    tmp.write_text(json.dumps([digest(value),time.time()+ttl if ttl is not None else None]))
    tmp.replace(root/name)

def valid(name,value):
    if not value:return False
    try:
        expected,deadline=json.loads((root/name).read_text())
        return ((name=="session" and deadline is None) or time.time()<deadline) and secrets.compare_digest(digest(value),expected)
    except (OSError,ValueError,TypeError):return False

def revoke_test():
    for name in ('test-pair','test-session'):(root/name).unlink(missing_ok=True)

def authorized(req):
    raw=req.cookies.get(cookie)
    return valid('session',raw) or valid('test-session',raw)

def revoke():
    for name in ('pair','session','legacy'):(root/name).unlink(missing_ok=True)

async def access(req,path,origin,headers):
    if path=='/pair' and req.method=='GET':
        nonce=secrets.token_urlsafe(24)
        headers['Content-Security-Policy']=f"default-src 'none'; script-src 'nonce-{nonce}'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"
        return web.Response(content_type='text/html',headers=headers,text=f"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width">
        <p>此浏览器可操作电脑上的 Codex、执行命令和读写文件。请仅绑定自己的设备。</p>
        <button id="pair">绑定此浏览器</button><script nonce="{nonce}">
        const k=location.hash.slice(1);history.replaceState(null,'',location.pathname);
        document.querySelector('button').onclick=async function(){{
          this.disabled=true;
          const r=await fetch('/codex-lab/claim',{{method:'POST',body:k}});
          if(r.ok)location.replace('/codex-lab/');else this.textContent='链接已失效';
        }}</script>""")
    if path in ('/claim','/end'):
        if req.method!='POST' or req.headers.getall('Origin',[])!=[origin] or req.content_type!='text/plain':
            raise web.HTTPForbidden()
        res=web.Response(status=204,headers=headers)
        if path=='/claim':
            if req.content_length!=43:raise web.HTTPForbidden()
            token=await req.text()
            test=valid('test-pair',token)
            if test:
                if valid('session',req.cookies.get(cookie)) or req.cookies.get('__Host-codex-trial'):
                    raise web.HTTPForbidden()
                (root/'test-pair').unlink()
            else:
                if not valid('pair',token):raise web.HTTPForbidden()
                (root/'legacy').unlink(missing_ok=True)
                (root/'pair').unlink()
            raw=secrets.token_urlsafe(32)
            lifetime=43200
            save('test-session' if test else 'session',raw,lifetime)
            res.set_cookie(cookie,raw,secure=True,httponly=True,samesite='Strict',max_age=lifetime,path='/')
        else:
            if valid('test-session',req.cookies.get(cookie)):revoke_test()
            elif valid('session',req.cookies.get(cookie)):revoke()
            else:raise web.HTTPUnauthorized()
            res.set_cookie(cookie,'',secure=True,httponly=True,samesite='Strict',max_age=0,path='/')
        return res
    if not authorized(req):raise web.HTTPUnauthorized()

if __name__=='__main__':
    import sys
    if sys.argv[1] in ('pair','test-pair'):
        raw=secrets.token_urlsafe(32)
        save(sys.argv[1],raw,900)
        print('https://'+sys.argv[2]+'/codex-lab/pair#'+raw)
    elif sys.argv[1]=='revoke':revoke();revoke_test()
    elif sys.argv[1]=='test-revoke':revoke_test()

async def legacy_valid(token,host,invocation):
    import asyncio,re
    from aiohttp import ClientSession,ClientTimeout,ClientError
    if not re.fullmatch('[a-f0-9]{32}',invocation) or not re.fullmatch('[a-zA-Z0-9_-]{43}',token):
        return False
    async def same_service():
        p=await asyncio.create_subprocess_exec('/usr/bin/systemctl','show','--value','-p','InvocationID',
            'relay-codex-trial.service',stdout=asyncio.subprocess.PIPE)
        out,_=await asyncio.wait_for(p.communicate(),2)
        return p.returncode==0 and out.strip()==invocation.encode()
    try:
        if not await same_service():return False
        async with ClientSession(timeout=ClientTimeout(total=3)) as c:
            async with c.get('http://127.0.0.1:19449/messages',headers={'Host':host},
                             cookies={'__Host-codex-trial':token},allow_redirects=False) as r:
                return r.status==200 and await same_service()
    except (TimeoutError,OSError,ClientError):return False

async def refresh_browser(req,res,host):
    session=root/'session'
    marker=root/'legacy'
    if session.exists():
        raw=req.cookies.get(cookie)
        if not valid('session',raw) or json.loads(session.read_text())[1] is not None:return
    else:
        old=req.cookies.get('__Host-codex-trial')
        if not old or not marker.exists():return
        invocation=marker.read_text().strip()
        if not await legacy_valid(old,host,invocation):return
        if session.exists() or not marker.exists() or marker.read_text().strip()!=invocation:return
        marker.unlink()
        raw=secrets.token_urlsafe(32)
        save('session',raw,None)
        res.set_cookie('__Host-codex-trial','',secure=True,httponly=True,samesite='Strict',max_age=0,path='/')
    # Renew browser storage on each visit. The server never expires this one binding.
    res.set_cookie(cookie,raw,secure=True,httponly=True,samesite='Strict',max_age=365*86400,path='/')
