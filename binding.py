"""One browser, one 15-minute pairing link. Only hashes survive a restart."""
import hashlib, json, secrets, time
from pathlib import Path
from aiohttp import web

root=Path('/var/lib/codex-relay')
cookie='__Host-codex-relay'
def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def save(name,value,ttl):
    tmp=root/(name+'.tmp')
    tmp.write_text(json.dumps([digest(value),time.time()+ttl]))
    tmp.replace(root/name)

def valid(name,value):
    if not value:return False
    try:
        expected,deadline=json.loads((root/name).read_text())
        return time.time()<deadline and secrets.compare_digest(digest(value),expected)
    except (OSError,ValueError,TypeError):return False

def revoke():
    for name in ('pair','session'):(root/name).unlink(missing_ok=True)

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
            if req.content_length!=43 or not valid('pair',await req.text()):raise web.HTTPForbidden()
            (root/'pair').unlink()
            raw=secrets.token_urlsafe(32)
            save('session',raw,43200)
            res.set_cookie(cookie,raw,secure=True,httponly=True,samesite='Strict',max_age=43200,path='/')
        else:
            if not valid('session',req.cookies.get(cookie)):raise web.HTTPUnauthorized()
            revoke()
            res.set_cookie(cookie,'',secure=True,httponly=True,samesite='Strict',max_age=0,path='/')
        return res
    if not valid('session',req.cookies.get(cookie)):raise web.HTTPUnauthorized()

if __name__=='__main__':
    import sys
    if sys.argv[1]=='pair':
        raw=secrets.token_urlsafe(32)
        save('pair',raw,900)
        print('https://'+sys.argv[2]+'/codex-lab/pair#'+raw)
    elif sys.argv[1]=='revoke':revoke()
