"""Read only the two displayable Codex limits. No chat or model requests."""
import json
import pathlib
import subprocess
import sys
import re, threading
import relay_files
from reader import start, rpc

def limits(data):
    result = {}
    for key in ('primary', 'secondary'):
        row = data.get(key) or {}
        mins = row.get('windowDurationMins')
        used = row.get('usedPercent')
        if mins in (300, 10080) and type(used) in (int, float) and 0 <= used <= 100:
            result[str(mins)] = dict(left=100-used, reset=row.get('resetsAt'))
    return result

def read():
    p = start()
    try:
        return limits(rpc(p, 'account/rateLimits/read', {}, 2)['rateLimits'])
    finally:
        p.kill()
        p.wait()

job={}
answered=set()
guard=threading.RLock()

def execute(d):
    # A queued prompt may only follow the exact successful revision observed here.
    while True:
        try:result=run_one(d) or dict(error='failed')
        except Exception:result=dict(error='failed')
        with guard:
            job.pop('input',None)
            if job.get('guidance'):
                job['events'].append(dict(control='steer_unknown',**job.pop('guidance')))
            if not (result.get('answer') and result.get('revision') and job['pending']
                    and result.get('model')==d['model'] and result.get('effort')==d['effort']):
                if job['pending']:result['unsent']=job['pending']
                job.update(final=result,running=False)
                return
            text=job['pending'].pop(0)
            key=job.get('threadKey',job['key'])
            job.update(key=key,mode='starting',stopping=False,text='',questions=[],step=job['step']+1)
            job['events'].append(dict(control='next',completed=result,text=text,step=job['step'],remaining=len(job['pending'])))
            d=dict(key=key,revision=result['revision'],text=text,model=d['model'],effort=d['effort'])

def run_one(d):
    try:
        with subprocess.Popen([sys.executable,'-X','utf8',str(pathlib.Path(__file__).with_name('desktop_turn.py')),'--progress','--control'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW) as child:
            timer=threading.Timer(3600,child.kill)
            timer.start()
            try:
                child.stdin.write(json.dumps(d).encode()+b'\n')
                job['input']=child.stdin
                child.stdin.flush()
                for line in child.stdout:
                    event=json.loads(line)
                    if 'control' in event:
                        if event.get('threadKey'):job['threadKey']=event['threadKey']
                        with guard:
                            if event['control'] in ('steered','steer_failed'):
                                event.update(job.pop('guidance'))
                            elif event['control']!='answered':
                                job['mode']=event['control']
                                if event['control']=='stop_failed':job['stopping']=False
                            job['events'].append(event)
                    elif 'question' in event:
                        job['questions'].append(event['question'])
                        job['events'].append(event)
                    elif 'progress' in event:job['events'].append(event)
                    elif 'delta' in event:job['text']+=event['delta']
                    else:
                        root=event.pop('_workspace',None)
                        if root and event.get('answer'):event['files']=relay_files.links(job.get('threadKey',job['key']),root,event['answer'])
                        return event
            finally:timer.cancel()
    except OSError:return dict(error='disconnected')

def reply(d):
    tag=(d['key'],d['turn'],d['qid'])
    if tag in answered:return dict(error='expired')
    if d['qid'].startswith('rpc-'):
        if not job.get('running') or job.get('threadKey',job['key'])!=d['key'] or not job['questions']:return dict(error='expired')
        q=job['questions'][-1]
        if q['qid']!=d['qid'] or q['turn']!=d['turn'] or len(q['questions'])!=len(d['answers']):return dict(error='expired')
        job['input'].write(json.dumps(dict(answers=d['answers'])).encode()+b'\n')
        job['input'].flush()
        result=dict(sent=True)
    else:
        proc=subprocess.run([sys.executable,'-X','utf8',str(pathlib.Path(__file__).with_name('answer.py'))],
            input=json.dumps(d).encode(),capture_output=True,timeout=15,check=True)
        result=json.loads(proc.stdout)
    if not result.get('error'):answered.add(tag)
    return result

def desktop(d):
    if d.get('action')=='answer':
        if d['qid'].startswith('rpc-'):
            with guard:return reply(d)
        return reply(d)
    with guard:return dispatch(d)

def dispatch(d):
    if d.get('action')=='current':
        if not job.get('running'):return dict(running=False)
        return dict(running=True,id=job['id'],key=job.get('threadKey',job['key']))
    if d.get('action')=='start':
        if d['revision'].startswith('fork:'):return dict(error='denied')
        original=d['text']
        try:relay_files.attach(d)
        except (KeyError,ValueError,OSError,TypeError):return dict(error='attachment')
        if job.get('running') or d['id']==job.get('id'):return dict(error='busy')
        job.clear()
        job.update(step=0,pending=[],received={},id=d['id'],key=d['key'],running=True,text='',questions=[],events=[dict(control='prompt',text=original)],effort=d['effort'],model=d['model'],mode='starting',creating=d['revision']=='new')
        threading.Thread(target=execute,args=(d,),daemon=True).start()
        return dict(started=True)
    if d.get('id')!=job.get('id'):return dict(error='disconnected')
    if d.get('action')=='status':
        return dict(running=job['running'],key=job.get('threadKey',job['key']),model=job['model'],effort=job.get('effort'),creating=job.get('creating'),mode=job['mode'],unsent=job.get('final',{}).get('unsent',[]))
    action=d.get('action')
    if action in ('queue','steer','stop'):
        token=d.get('messageId')
        if token in job['received']:return job['received'][token]
        if not job['running'] or d.get('step',0)!=job['step']:return dict(error='not_ready')
        if action=='queue':
            if job['mode']=='stopping' or job.get('stopping'):return dict(error='not_ready')
            if len(job['pending'])>=5 or len(job['received'])>=64:return dict(error='full')
            job['pending'].append(d['text'])
            job['events'].append(dict(control='waiting',remaining=len(job['pending'])))
            result=dict(requested=True,remaining=len(job['pending']))
            job['received'][token]=result
            return result
        if job['mode'] not in ('direct','stop_failed') or not job.get('input'):return dict(error='not_ready')
        if action=='steer':
            if job.get('guidance') or len(job['received'])>=64:return dict(error='not_ready')
            msg=dict(messageId=token,text=d['text'])
            job['input'].write(json.dumps(dict(msg,steer=True)).encode()+b'\n')
            job['input'].flush()
            job['guidance']=msg
            job['received'][token]=dict(requested=True)
            return job['received'][token]
        job['input'].write(b'{"stop":true}\n')
        job['input'].flush()
        job['stopping']=True
        return dict(requested=True)
    n=d.get('eventIndex',0)
    if n<len(job['events']):return dict(delta='',**job['events'][n])
    return job.get('final') or dict(delta=job['text'][d['offset']:])

def serve():
    from launch import linux
    with subprocess.Popen(linux('header.py',*sys.argv[1:]),
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW) as server:
        from concurrent.futures import ThreadPoolExecutor
        from history import HistoryReader
        reader=HistoryReader()
        writer=threading.Lock()
        def respond(req):
            kind=req['kind']
            try:
                if kind=='history':result=reader.fetch(req['key'],req.get('page'))
                elif kind=='limits':
                    proc=subprocess.run([sys.executable,'-X','utf8',__file__,'--read'],capture_output=True,timeout=14,check=True)
                    result=json.loads(proc.stdout)
                elif kind=='work':result=desktop(req['data'])
                elif kind=='file':result=relay_files.file_rpc(req['data'])
                else:raise ValueError()
            except Exception:
                result=dict(error='failed')
                if kind=='history':reader.close()
            line=json.dumps([req['seq'],result],ensure_ascii=False).encode()+b'\n'
            with writer:
                server.stdin.write(line)
                server.stdin.flush()
        with ThreadPoolExecutor(1) as history_pool,ThreadPoolExecutor(1) as limits_pool:
            for line in server.stdout:
                req=json.loads(line)
                if req['kind']=='history':history_pool.submit(respond,req)
                elif req['kind']=='limits':limits_pool.submit(respond,req)
                else:respond(req)
        reader.close()

if __name__=='__main__':
    if '--read' in sys.argv:print(json.dumps(read()))
    else:serve()
