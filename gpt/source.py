"""Read only visible ChatGPT history links and passive message trees.
Run inside the dedicated owner browser network namespace. stdout is private IPC.
"""
import asyncio, hashlib, json, re, sys
from pathlib import Path
import aiohttp

BASE = 'http://127.0.0.1:9223/json/'
ORIGIN = 'https://chatgpt.com'
selector = """Array.from(document.querySelectorAll('a[href^="/c/"]'))
.filter(a=>a.getClientRects().length).map(a=>[a.pathname,a.innerText.trim().slice(0,120)])"""
measure = (Path(__file__).resolve().parents[1]/'research'/'measure.js').read_text()

async def evaluate(ws, expression):
    await ws.send_json(dict(id=1,method='Runtime.evaluate',params=dict(returnByValue=True,expression=expression)))
    while True:
        msg=await ws.receive_json(timeout=8)
        if msg.get('id')==1:
            return msg.get('result',{}).get('result',{}).get('value')

async def history(client):
    async with client.get(BASE+'list') as r:
        pages=await r.json()
    for p in pages:
        if p['type']!='page' or not p['url'].startswith(ORIGIN+'/'):continue
        async with client.ws_connect(p['webSocketDebuggerUrl']) as ws:
            rows=await evaluate(ws,selector)
            items={}
            for path,title in rows or []:
                if title and re.fullmatch(r'/c/[A-Za-z0-9_-]{1,96}',path):
                    items.setdefault(hashlib.sha256(path.encode()).hexdigest(),(path,title))
            if items:return items
    return {}

async def main(key):
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as c:
        items=await history(c)
        if not items:return dict(error='no_history')
        if key=='index':return dict(items=[dict(key=k,title=v[1]) for k,v in items.items()])
        if key not in items:return dict(error='not_visible')
        path=items[key][0]
        async with c.put(BASE+'new?'+ORIGIN+path) as r:
            page=await r.json()
        try:
            async with c.ws_connect(page['webSocketDebuggerUrl']) as ws:
                check='location.origin==="https://chatgpt.com" && location.pathname==='+json.dumps(path)
                ready=check+""" && Array.from(document.querySelectorAll('main [data-chatgpt-assistant-response] [data-response-body]:not(:empty),main [data-dil-response] :is(img,svg[viewBox],canvas),main [data-dil-response] p,main [data-dil-response] table,main [data-dil-response] pre,main [data-message-author-role=assistant] .markdown')).some(e=>e.getClientRects().length&&getComputedStyle(e).visibility==='visible')"""
                for _ in range(45):
                    await asyncio.sleep(1)
                    if not await evaluate(ws,ready):continue
                    await asyncio.sleep(.8)
                    tree=await evaluate(ws,check+' ? ('+measure.strip().rstrip(';')+') : null')
                    if tree:
                        revision=hashlib.sha256(json.dumps(tree).encode()).hexdigest()
                        return dict(key=key,revision=revision,data=tree)
                return dict(error='not_ready')
        finally:
            async with c.get(BASE+'close/'+page['id']):pass

if __name__=='__main__':
    try:print(json.dumps(asyncio.run(main(sys.argv[1]))))
    except Exception:print('{"error":"source"}')
