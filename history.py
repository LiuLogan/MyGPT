"""Only interactive threads visible to this Codex account. Never resume tasks."""
import json, re, sys, hashlib
from reader import start,rpc

def clean(text):
    text=re.sub(r'!\[[^\]]*\]\([^)]+\)','[图片未包含]',text)
    text=re.sub(r'(?i)(?:sk-|ghp_|eyJ|VIEW-|bearer\s+)[\w.~+/=-]{8,}|https?://[^\s)]+#[^\s)]+|[a-zA-Z0-9_=-]{36,}','[已隐藏]',text)
    return re.sub(r'(?i)(?:password|api[_-]?key|secret|token|密码|邀请码)\s*[:=：]\s*\S+','[已隐藏]',text)

def index(p,records=None):
    from pathlib import Path
    fixtures=Path(__file__).resolve().parent/'.local'/'relay-test-threads.txt'
    hidden=set(fixtures.read_text().splitlines()) if fixtures.exists() else set()
    for archived in [False,True]:
        cursor=None
        while True:
            page=rpc(p,'thread/list',dict(currentAccountOnly=True,archived=archived,sortKey='updated_at',limit=100,cursor=cursor),2)
            for x in page['data']:
                if x.get('ephemeral') or (archived and x['id'] in hidden):continue
                if records is not None:records[x['id']]=x
                title=x.get('name') or x.get('preview') or ''
                if title.startswith(('<','# Files mentioned')):title=''
                yield x['id'],dict(key=hashlib.sha256(x['id'].encode()).hexdigest(),title=clean(title.strip() or '未命名对话')[:90],archived=archived)
            cursor=page.get('nextCursor')
            if not cursor:break

def cards(turn,active=False):
    byid={}
    for item in turn['items']:
        if item['type']=='agentMessage' and item.get('questions'):
            byid[item['id']]=dict(role='question',turn=turn['id'],qid=item['id'],active=active,
                questions=[dict(title=clean(q['title']),options=[clean(s) for s in q.get('options') or []]) for q in item['questions']])
        elif item['type']=='userMessage':
            for part in item['content']:
                s=part.get('text','')
                if not s.startswith('<send_user_message_question_reply>'):continue
                try:
                    for reply in json.loads(s.partition('>')[2].split('</')[0]):
                        kind,call,n=json.loads(reply['questionItemId'])
                        if kind=='request_user_input_async' and call in byid:
                            byid[call]['questions'][n]['answer']=clean(reply['answer'])
                            byid[call]['active']=False
                except (TypeError,ValueError,KeyError,IndexError):pass
    return byid

def messages(thread,active=False,workspace=None,key=None):
    for pos,turn in enumerate(thread['turns']):
        groups=cards(turn,active and turn is thread['turns'][-1])
        if groups and pos+1<len(thread['turns']):
            next_user=next((x for x in thread['turns'][pos+1]['items'] if x['type']=='userMessage'),{})
            reply=''.join(v.get('text','') for v in next_user.get('content',[]))
            for group in groups.values():
                lines=reply.splitlines()
                if len(lines)!=len(group['questions']):continue
                for q,line in zip(group['questions'],lines):
                    prefix='针对「'+q['title']+'」，我的回答是：'
                    if line.startswith(prefix):q['answer']=clean(line[len(prefix):])
        for x in turn['items']:
            if x.get('id') in groups:
                yield groups[x['id']]
                continue
            if x['type']=='userMessage':
                text='\n'.join(y['text'] for y in x['content'] if y['type']=='text').strip()
                if text.startswith('# Files mentioned'):text=text.partition('## My request')[2].partition(':')[2].strip()
                if text.startswith('<'):continue
                role='user'
            elif x['type']=='agentMessage' and x.get('phase') in (None,'final_answer'):
                text=x['text'].strip()
                role='assistant'
            else:continue
            if text:
                row=dict(role=role,text=clean(text))
                if role=='assistant' and workspace:
                    from relay_files import links
                    row['files']=links(key,workspace,text)
                if role=='user' and '[网页附件 · 本机临时文件]' in text:
                    main,_,paths=text.partition('[网页附件 · 本机临时文件]')
                    row['text']=clean(main.strip())+'\n'+' · '.join('📎 '+p.split('\\')[-1] for p in paths.splitlines() if p.strip())
                yield row

def progress_items(turn):
    return [dict(id=x['id'],text=clean(x['text'].strip())) for x in turn['items']
            if x['type']=='agentMessage' and x.get('phase')=='commentary'
            and not x.get('questions') and x.get('text','').strip()]

def runtime(p,tid,turn_id,latest=None):
    """Only trust final status for the same turn on an idle server."""
    from pathlib import Path
    if latest is None:
        rows=rpc(p,'thread/turns/list',dict(threadId=tid,limit=1,itemsView='full',deferImages=True),71)['data']
        latest=rows[0] if rows else None
    if not latest or latest['id']!=turn_id:return 'unknown'
    thread=rpc(p,'thread/read',dict(threadId=tid,includeTurns=False),72)['thread']
    if thread['id']!=tid:return 'unknown'
    state=thread['status']['type']
    if state=='active':
        if latest['status']!='inProgress':return 'unknown'
        return 'tool' if any(x.get('status')=='inProgress' for x in latest.get('items',[])) else 'active'
    if state=='notLoaded':
        if (Path.home()/'.codex/thread-writer-locks'/(tid+'.lock')).exists():return 'external'
    elif state!='idle':return 'unknown'
    if latest['status'] not in ('completed','failed','interrupted'):return 'unknown'
    if rpc(p,'thread/queue/list',dict(threadId=tid,limit=1),73)['data']:return 'queued'
    return 'settled'

def activity(tid,p=None,server_turn=None):
    import sqlite3
    from pathlib import Path
    from contextlib import closing
    path=Path.home()/'.codex/thread_history_1.sqlite'
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
        latest=db.execute('SELECT turn_id,status FROM thread_turns WHERE thread_id=? ORDER BY rollout_ordinal DESC LIMIT 1',(tid,)).fetchone()
        if not latest:return dict(running=False)
        turn,status=latest
        rows=db.execute("SELECT item_json FROM thread_items WHERE thread_id=? AND turn_id=? AND item_type='agentMessage' ORDER BY rollout_ordinal",(tid,turn))
        messages=[json.loads(row[0]) for row in rows]
    if status!='inProgress':return dict(turn=turn,running=False)
    state=runtime(p,tid,turn,server_turn) if p else 'unknown'
    return dict(turn=turn,running=state!='settled',state=state,progress=progress_items(dict(items=messages)))

class HistoryReader:
    """Used on one worker thread. Revalidate account membership on every read."""
    def __init__(self):
        self.process=None
        self.pages={}
    def close(self):
        if self.process is not None:
            self.process.kill()
            self.process.wait(timeout=5)
            self.process=None

    def fetch(self,key,page=None):
        import secrets,threading
        from desktop_turn import revision
        if self.process is None or self.process.poll() is not None:self.process=start()
        p=self.process
        timeout=threading.Timer(15,p.kill)
        timeout.start()
        try:
            records={}
            allowed=list(index(p,records))
            if key=='index':
                from pathlib import Path
                projects={}
                for tid,item in allowed:
                    path=Path(records[tid]['cwd'])
                    if not item['archived'] and path.is_absolute() and path!=path.parent and not str(path).startswith('\\\\') and path.is_dir():
                        projects.setdefault(path,dict(key=item['key'],label=path.name,parent=path.parent.name,path=str(path)))
                return dict(items=[item for _,item in allowed],projects=list(projects.values()))
            for tid,item in allowed:
                if item['key']!=key:continue
                if page=='live' and not item['archived']:return activity(tid,p)
                if isinstance(page,dict) and 'interrupt' in page:
                    if item['archived']:return dict(error='denied')
                    live=activity(tid,p)
                    if live.get('turn')!=page['interrupt'] or live.get('state') not in ('active','tool'):
                        return dict(error='changed')
                    rpc(p,'turn/interrupt',dict(threadId=tid,turnId=live['turn']),74)
                    return dict(requested=True)
                cursor=None
                if page:
                    bound,cursor=self.pages.get(page,(None,None))
                    if bound!=tid:return dict(error='expired')
                rev=None
                if not page and not item['archived']:
                    try:rev=revision(tid)
                    except Exception:pass
                result=rpc(p,'thread/turns/list',dict(threadId=tid,limit=20,itemsView='full',deferImages=True,cursor=cursor),3)
                turns=result['data'][::-1]
                if rev and (not turns or turns[-1]['id']!=rev):rev=None
                new_page=None
                if result.get('nextCursor'):
                    new_page=secrets.token_hex(16)
                    self.pages[new_page]=(tid,result['nextCursor'])
                    if len(self.pages)>512:self.pages.pop(next(iter(self.pages)))
                meta=records[tid]
                live=activity(tid,p,turns[-1]) if turns and not page and not rev and not item['archived'] else None
                recovered=bool(live and live.get('state')=='settled' and turns[-1]['id']==live['turn'])
                if recovered:rev=live['turn'];live=None
                return dict(rows=list(messages(dict(turns=turns),not page and not item['archived'],meta.get("cwd"),key)),
                    revision=rev,recovered=recovered,live=live,model=meta.get('model'),effort=meta.get('reasoningEffort'),older=new_page)
            return dict(error='missing')
        finally:timeout.cancel()

def fetch(key):
    reader=HistoryReader()
    try:return reader.fetch(key)
    finally:reader.close()

if __name__=='__main__':print(json.dumps(fetch(sys.argv[1]),ensure_ascii=False))
