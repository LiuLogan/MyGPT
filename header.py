"""Serve the updated page without replacing the running ephemeral conversations."""
import re, asyncio, json, secrets, sys, time
from pathlib import Path
from aiohttp import web

from binding import access, refresh_browser
host=sys.argv[1] if __name__=='__main__' else 'localhost'
origin='https://'+host
models=json.loads(Path(__file__).with_name('catalog.json').read_text(encoding='utf8'))
MAX_TEXT=100_000
MAX_MESSAGE_BYTES=MAX_TEXT*6+45_000  # Escaped JSON plus request metadata.

def valid_message(text):
    if not isinstance(text,str) or not text.strip():return False
    try:return len(text.encode('utf-16-le'))<=2*MAX_TEXT  # HTML maxlength
    except UnicodeEncodeError:return False

lock=asyncio.Lock()
cached={}
until=0

pending={}
async def pipe_reader(app):
    while True:
        raw=await asyncio.to_thread(sys.stdin.buffer.readline)
        if not raw:raise SystemExit()
        seq,result=json.loads(raw)
        future=pending.get(seq)
        if future and not future.done():future.set_result(result)

async def start_reader(app):
    app['reader']=asyncio.create_task(pipe_reader(app))

async def request(kind,**data):
    seq=secrets.token_hex(12)
    future=asyncio.get_running_loop().create_future()
    pending[seq]=future
    try:
        print(json.dumps(dict(seq=seq,kind=kind,**data)),flush=True)
        return await asyncio.wait_for(future,32)
    finally:pending.pop(seq,None)

async def quota():
    global until,cached
    async with lock:
        if time.monotonic()>=until:
            cached=await request('limits')
            until=time.monotonic()+1
        return cached

async def work_rpc(data):
    return await request('work',data=data)

async def work(req,headers,models):
    if len(await req.read())>MAX_MESSAGE_BYTES:raise web.HTTPRequestEntityTooLarge(max_size=MAX_MESSAGE_BYTES,actual_size=len(await req.read()))
    try:d=await req.json()
    except ValueError:raise web.HTTPBadRequest()
    if not isinstance(d,dict) or any(not isinstance(d.get(k),str) for k in ('id','key','revision','text','model','effort')):raise web.HTTPBadRequest()
    if (not re.fullmatch('[0-9a-f]{64}',d['key']) or not re.fullmatch('[0-9a-f-]{36}',d['id'])
        or not valid_message(d['text']) or d['effort'] not in models.get(d['model'],{}).get('levels',[])
        or d.get('confirm')!='desktop-turn'):raise web.HTTPBadRequest()
    d={k:d[k] for k in ('id','key','revision','model','effort','text','attachments') if k in d}
    status=await work_rpc(dict(d,action='start'))
    if status.get('error')=='attachment':raise web.HTTPUnprocessableEntity()
    if not status.get('started'):raise web.HTTPConflict()
    return await stream_job(req,headers,d['id'])

async def stream_job(req,headers,job_id):
    out=web.StreamResponse(headers={**headers,'Content-Type':'application/x-ndjson','X-Accel-Buffering':'no'})
    await out.prepare(req)
    offset=0
    event_index=0
    while True:
        await asyncio.sleep(.35)
        event=await work_rpc(dict(action='read',id=job_id,offset=offset,eventIndex=event_index))
        if 'question' in event or 'progress' in event or 'control' in event:event_index+=1
        if event.get('control')=='next':offset=0
        if 'delta' in event:
            offset+=len(event['delta'])
        await out.write((json.dumps(event)+'\n').encode())
        if 'delta' not in event:break
    return out

async def first_pages(req,headers,data):
    """Start with the index, then one bounded page per conversation on the same connection."""
    import zlib
    h={**headers,'Content-Type':'application/x-ndjson','X-Accel-Buffering':'no'}
    compressor=None
    if re.search(r'(?:^|, )gzip(?:,|$)',req.headers.get('Accept-Encoding','')):
        h['Content-Encoding']='gzip'
        compressor=zlib.compressobj(4,zlib.DEFLATED,31)
    response=web.StreamResponse(headers=h)
    await response.prepare(req)
    def frame(obj):
        raw=(json.dumps(obj,ensure_ascii=False,separators=(',',':'))+'\n').encode()
        if compressor:return compressor.compress(raw)+compressor.flush(zlib.Z_SYNC_FLUSH)
        return raw
    keys=[it['key'] for it in data['items'] if not it['archived']][:8]
    await response.write(frame(dict(data,warming=keys)))
    remaining=384*1024
    for key in keys:
        if not req.transport or req.transport.is_closing() or remaining<=0:break
        page=await request('history',key=key,page=None)
        if page.get('error'):continue
        size=len(json.dumps(page,ensure_ascii=False).encode())
        if size>min(remaining,128*1024):continue
        remaining-=size
        await response.write(frame(dict(key=key,data=page)))
    if compressor:await response.write(compressor.flush())
    return response

async def files(req,path,headers,match):
    import base64
    from urllib.parse import quote,unquote
    if match:
        if req.method!='GET':raise web.HTTPMethodNotAllowed(req.method,['GET'])
    elif (req.method!='POST' or req.headers.getall('Origin',[])!=[origin]
          or req.headers.get('Sec-Fetch-Site')!='same-origin' or req.headers.get('X-Codex-Intent')!='attachment'):
        raise web.HTTPForbidden()
    if match:
        async def block(offset):
            return await request('file',data=dict(op='read',handle=match[1],offset=offset))
        chunk=await block(0)
        if chunk.get('error'):raise web.HTTPNotFound()
        size=chunk['size']
        filename=quote(chunk['name'],safe='')
        out=web.StreamResponse(headers={**headers,'Content-Type':'application/octet-stream','Content-Length':str(size),
            'Content-Disposition':"attachment; filename*=UTF-8''"+filename,'Content-Security-Policy':"default-src 'none'; sandbox"})
        await out.prepare(req)
        offset=0
        while offset<size:
            if offset:chunk=await block(offset)
            buf=base64.b64decode(chunk['body'])
            if not buf:raise ConnectionError()
            await out.write(buf)
            offset+=len(buf)
        return out
    size=req.content_length
    if size is None or not 0<size<=20*1024*1024:raise web.HTTPBadRequest()
    data=dict(op='upload',key=req.headers.get('X-Thread',''),name=unquote(req.headers.get('X-Name','')),
              body=base64.b64encode(await req.read()).decode())
    result=await request('file',data=data)
    return web.json_response(result,headers=headers,status=400 if result.get('error') else 200)

async def handle(req):
    received=time.monotonic()
    headers={'Cache-Control':'private,no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','X-Robots-Tag':'noindex'}
    if req.host not in (host,host+':443') or req.query_string:raise web.HTTPForbidden()
    if '--linux-api' in sys.argv:
        path=req.path.removeprefix('/codex-lab/linux')
        if path in ('','/','/pair','/claim','/end'):raise web.HTTPNotFound()
    else:
        path=req.path.removeprefix('/codex-lab')
    if path in ('','/') and req.method=='GET':
        nonce=secrets.token_urlsafe(20)
        headers['Content-Security-Policy']=f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; connect-src 'self'; img-src blob:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
        html=Path(__file__).with_name('live.html').read_text(encoding='utf-8-sig')
        page=web.Response(text=html.replace('NONCE_VALUE',nonce),content_type='text/html',headers=headers)
        await refresh_browser(req,page,host)
        return page
    response=await access(req,path,origin,headers)
    if response is not None:return response
    history=re.fullmatch(r'/history/(index|[0-9a-f]{64})(?:/(live|[0-9a-f]{32}))?',path)
    match=re.fullmatch(r'/files/([a-f0-9]{64})',path)
    if match or path=='/upload':return await files(req,path,headers,match)
    body_limit=MAX_MESSAGE_BYTES if path in ('/work','/queue','/steer') else 45000
    if req.method=='POST' and (not req.content_length or req.content_length>body_limit):raise web.HTTPBadRequest()
    if req.method=='POST' and path in ('/interrupt-active','/work','/answer','/queue','/steer','/status','/stop','/resume'):
        if (req.headers.getall('Origin',[])!=[origin] or req.content_type!='application/json'
            or req.headers.get('Sec-Fetch-Site')!='same-origin' or req.headers.get('X-Codex-Intent')!='desktop-turn'):raise web.HTTPForbidden()
        if path=='/interrupt-active':
            try:
                body=await req.json()
                key,turn=body['key'],body['turn']
                if not re.fullmatch('[a-f0-9]{64}',key) or not re.fullmatch('[a-f0-9-]{36}',turn):raise ValueError()
            except (KeyError,ValueError,TypeError):raise web.HTTPBadRequest()
            result=await request('history',key=key,page={'interrupt':turn})
            return web.json_response(result,headers=headers,status=200 if result.get('requested') else 409)
        if path in ('/status','/stop','/resume','/queue','/steer'):
            try:
                body=await req.json()
                job_id=body['id']
            except (ValueError,TypeError,KeyError):raise web.HTTPBadRequest()
            if not isinstance(job_id,str) or not re.fullmatch('[0-9a-f-]{36}',job_id):raise web.HTTPBadRequest()
            step=body.get('step',0)
            if type(step)!=int or step<0:raise web.HTTPBadRequest()
            if path in ('/queue','/steer'):
                token,text=body.get('messageId'),body.get('text')
                if (not isinstance(token,str) or not re.fullmatch('[0-9a-f-]{36}',token)
                    or not valid_message(text)):raise web.HTTPBadRequest()
                return web.json_response(await work_rpc(dict(action=path[1:],id=job_id,step=step,messageId=token,text=text)),headers=headers)
            state=await work_rpc(dict(action='stop' if path=='/stop' else 'status',id=job_id,step=step))
            if path=='/resume' and not state.get('error'):return await stream_job(req,headers,job_id)
            return web.json_response(state,headers=headers)
        if path=='/answer':
            try:d=await req.json()
            except ValueError:raise web.HTTPBadRequest()
            if (not isinstance(d,dict) or not all(isinstance(d.get(k),str) and 0<len(d[k])<256 for k in ('key','turn','qid'))
                or not isinstance(d.get('answers'),list) or not 1<=len(d['answers'])<=20
                or any(not isinstance(a,str) or not a.strip() or len(a)>2000 for a in d['answers'])):raise web.HTTPBadRequest()
            return web.json_response(await work_rpc(dict(action='answer',key=d['key'],turn=d['turn'],qid=d['qid'],answers=d['answers'])),headers=headers)
        return await work(req,headers,models)
    if req.method!='GET':raise web.HTTPNotFound()
    if path=='/models':return web.json_response(models,headers=headers)
    if path=='/quota':return web.json_response(await quota(),headers=headers)
    if not history:raise web.HTTPNotFound()
    authorized=time.monotonic()
    data=await request('history',key=history[1],page=history[2])
    headers['Server-Timing']=f'auth;dur={(authorized-received)*1000:.1f}, codex;dur={(time.monotonic()-authorized)*1000:.1f}'
    if history[1]=='index' and req.headers.get('X-First-Pages')=='1' and 'items' in data:
        return await first_pages(req,headers,data)
    response=web.json_response(data,headers=headers,status=404 if data.get('error') else 200,
        dumps=lambda v:json.dumps(v,ensure_ascii=False,separators=(',',':')))
    if len(response.body)>1500:response.enable_compression()
    return response

app=web.Application(client_max_size=21*1024*1024)
app.on_startup.append(start_reader)
app.router.add_route('*','/{path:.*}',handle)
if __name__=='__main__':web.run_app(app,host='127.0.0.1',port=int(sys.argv[2]),print=None,access_log=None)
