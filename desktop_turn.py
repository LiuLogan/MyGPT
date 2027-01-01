"""A single user-initiated Codex turn on an existing, idle desktop conversation."""
import json, os, pathlib, sqlite3, sys, time
from contextlib import closing
from history import index, clean, cards, progress_items
from reader import start, rpc

def latest_turn(tid):
    db=pathlib.Path.home()/'.codex/thread_history_1.sqlite'
    with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,timeout=1)) as conn:
        row=conn.execute('SELECT turn_id,status FROM thread_turns WHERE thread_id=? ORDER BY rollout_ordinal DESC LIMIT 1',(tid,)).fetchone()
    return row

FINAL_STATES=('completed','interrupted','failed')

def check_revision(tid,expected,p=None):
    if not expected or expected in ('new','starting','resuming'):return 'missing_revision'
    try:row=latest_turn(tid)
    except (sqlite3.Error,OSError):return 'history_unavailable'
    if not row:return 'history_missing'
    if row[1]=='inProgress':
        if not p:return 'history_pending'
        if row[0]!=expected:return 'revision_mismatch'
        from history import runtime
        try:state=runtime(p,tid,expected)
        except (ValueError,RuntimeError,OSError,KeyError):return 'history_unavailable'
        return {'settled':None,'active':'thread_active','tool':'thread_active',
                'queued':'queue_pending','external':'external_pending'}.get(state,'history_unknown')
    if row[1] not in FINAL_STATES or not row[0]:return 'history_unknown'
    if row[0]!=expected:return 'revision_mismatch'
    return None

def revision(tid):
    row=latest_turn(tid)
    if not row or row[1] not in FINAL_STATES:return None
    return row[0]

def verified_access(info, tid, resuming, *, already_loaded=False):
    if not tid or info.get('thread', {}).get('id') != tid:
        return None
    policy = ((info.get('sandbox') or {}).get('type'), info.get('approvalPolicy'))
    if policy == ('dangerFullAccess', 'on-request'):
        return 'full'
    # An already loaded desktop thread keeps its own sandbox on resume.
    # Keep that restriction, without overriding it in turn/start.
    if resuming and policy == ('readOnly', 'never'):
        return 'readOnly'
    if resuming and already_loaded and policy == ('dangerFullAccess', 'never'):
        return 'full'
    return None

def emit(**data):
    print(json.dumps(data),flush=True)

def present(turn,seen):
    for qid,card in cards(turn,True).items():
        if card['active'] and qid not in seen:
            emit(question=card)
            seen.add(qid)

def progress(turn,seen):
    if '--progress' not in sys.argv:return
    for item in progress_items(turn):
        tag=('progress',item['id'],item['text'])
        if tag not in seen:
            emit(progress=item)
            seen.add(tag)

def user_input(d):
    return [dict(type='text',text=d['text'],text_elements=[])]+[dict(type='localImage',path=p) for p in d.get('images',[])]

def listen(d,p,tid):
    import threading,queue
    d['_stop']=threading.Event()
    d['_answers']=queue.Queue()
    def control():
        with os.fdopen(os.dup(sys.stdin.fileno()),'rb',buffering=0) as pipe:
            for line in pipe:
                msg=json.loads(line)
                if msg.get('stop'):
                    d['_stop'].set()
                    turn=d.get('_direct')
                    if turn:
                        packet=dict(id=91,method='turn/interrupt',params=dict(threadId=tid,turnId=turn))
                        p.stdin.write(json.dumps(packet).encode()+b'\n');p.stdin.flush()
                        d['_answers'].put(None)
                elif msg.get('steer') and d.get('_direct'):
                    params=dict(threadId=tid,expectedTurnId=d['_direct'],input=user_input(msg),
                                clientUserMessageId=msg['messageId'])
                    packet=dict(id='steer-'+msg['messageId'],method='turn/steer',params=params)
                    p.stdin.write(json.dumps(packet).encode()+b'\n');p.stdin.flush()
                elif 'answers' in msg:d['_answers'].put(msg)
    threading.Thread(target=control,daemon=True).start()

def observed(p,tid,turn):
    # Only label the result when this turn is still the latest one.
    try:
        t=rpc(p,'thread/read',dict(threadId=tid,includeTurns=False),47)['thread']
        if t['id']==tid and revision(tid)==turn and t.get('model') and t.get('reasoningEffort'):
            return dict(model=t['model'],effort=t['reasoningEffort'])
    except (ValueError,RuntimeError,OSError,sqlite3.Error,KeyError):pass
    return dict(model='设置未确认',effort=None)

def via_owner(p,tid,d):
    # A separate Codex instance owns the conversation. Only that instance may run it.
    import uuid
    previous=d['revision']
    try:queued=rpc(p,'thread/queue/list',dict(threadId=tid,limit=1),30)['data']
    except (ValueError,RuntimeError,OSError,KeyError):
        return emit(error='changed',reason='queue_unknown')
    if queued:return emit(error='changed',reason='queue_pending')
    reason=check_revision(tid,previous)
    if reason:return emit(error='changed',reason=reason)
    actual=observed(p,tid,previous)
    if not actual.get('effort'):
        return emit(error='changed',reason=check_revision(tid,previous) or 'writer_unknown')
    if actual['model']!=d['model'] or actual['effort']!=d['effort']:
        return emit(error='settings_conflict',**actual)
    client=str(uuid.uuid4())
    request=dict(threadId=tid,clientUserMessageId=client,
        input=user_input(d))
    queued=rpc(p,'thread/queue/add',request,31)['queuedSubmission']
    if '--control' in sys.argv:
        listen(d,p,tid)
        emit(control='queued')
    emit(delta='已提交给桌面 Codex，已核对桌面设置。请勿重复发送。')
    began=time.monotonic()
    mine=None
    last_change=None
    seen=set()
    while time.monotonic()-began<3500:
        time.sleep(1 if not mine else .85)
        stop=d.get('_stop')
        if stop and stop.is_set():
            stop.clear()
            if not mine:
                waiting=rpc(p,'thread/queue/list',dict(threadId=tid),36)['data']
                if any(x['id']==queued['id'] for x in waiting):
                    rpc(p,'thread/queue/delete',dict(threadId=tid,queuedSubmissionId=queued['id']),37)
                    return emit(error='cancelled')
            if mine:
                try:
                    rpc(p,'turn/interrupt',dict(threadId=tid,turnId=mine),38)
                    emit(control='stopping')
                except ValueError:emit(control='owner_only')
            else:emit(control='owner_only')
        if not mine:
            with closing(sqlite3.connect((pathlib.Path.home()/'.codex/thread_history_1.sqlite').as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
                latest=db.execute('SELECT turn_id FROM thread_turns WHERE thread_id=? ORDER BY rollout_ordinal DESC LIMIT 1',(tid,)).fetchone()
            if not latest or latest[0]==previous:
                if time.monotonic()-began>50:
                    waiting=rpc(p,'thread/queue/list',dict(threadId=tid),32)['data']
                    if any(q['id']==queued['id'] for q in waiting):
                        rpc(p,'thread/queue/delete',dict(threadId=tid,queuedSubmissionId=queued['id']),33)
                        return emit(error='withdrawn')
                    return emit(error='unconfirmed')
                continue

        if mine and revision(tid) is None:
            with closing(sqlite3.connect((pathlib.Path.home()/'.codex/thread_history_1.sqlite').as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
                change=db.execute("SELECT count(*),max(updated_at_ordinal) FROM thread_items WHERE thread_id=? AND turn_id=? AND item_type='agentMessage'",(tid,mine)).fetchone()
            if change==last_change:continue
            last_change=change
        turns=rpc(p,'thread/turns/list',dict(threadId=tid,limit=1,itemsView='full',deferImages=True),34)['data']
        if mine and turns and turns[0]['id']!=mine:
            turns=rpc(p,'thread/turns/list',dict(threadId=tid,limit=3,itemsView='full',deferImages=True),35)['data']
        for turn in turns:
            if turn['id']==previous:break
            if not mine:
                for x in turn['items']:
                    if x['type']!='userMessage':continue
                    text=''.join(y.get('text','') for y in x['content'] if y['type']=='text')
                    if x.get('clientId')==client or (not x.get('clientId') and text==d['text']):
                        mine=turn['id']
                        if '--control' in sys.argv:emit(control='owner')
                        emit(delta='\n桌面端已接收，正在执行…')
            if mine!=turn['id']:continue
            progress(turn,seen)
            present(turn,seen)
            if turn['status']=='completed':
                replies=[x['text'] for x in turn['items'] if x['type']=='agentMessage' and not x.get('questions') and x.get('phase') in (None,'final_answer')]
                return emit(answer=clean(replies[-1]) if replies else '桌面任务已完成，请重新打开对话查看结果。',revision=mine,_workspace=d['_workspace'],**observed(p,tid,mine))
            if turn['status']=='failed' or (turn['status']=='interrupted' and revision(tid)==mine):
                return emit(error='interrupted' if turn['status']=='interrupted' else 'owner_failed',revision=mine)
        if not mine and time.monotonic()-began>60:return emit(error='unconfirmed')
    emit(error='unconfirmed')

def new_workspace():
    import tempfile
    root=pathlib.Path.home()/'Documents'/'Codex'/'WebChats'/time.strftime('%Y-%m-%d')
    root.mkdir(parents=True,exist_ok=True)
    return tempfile.mkdtemp(prefix='chat-',dir=root)

def run(d):
    p=start()
    seen=set()
    try:
        independent=d.get('revision')=='new' and d['key']=='0'*64
        tid=None if independent else next((tid for tid,item in index(p) if item['key']==d['key'] and not item['archived']),None)
        # The live bridge accepts a revision selector: new, a turn ID, or fork:<turn ID>.
        branching=d['revision'].startswith('fork:')
        if branching:
            d['revision']=d['revision'][5:]
            if not d['revision'] or d['revision']=='new':return emit(error='changed',reason='missing_revision')
        creating=d.get('revision')=='new'
        if not independent and not tid:return emit(error='changed',reason='thread_missing')
        if not creating:
            reason=check_revision(tid,d['revision'],p)
            if reason:return emit(error='changed',reason=reason)
        models=rpc(p,'model/list',{},5)['data']
        if not any(m['model']==d['model'] and not m.get('hidden') and any(e['reasoningEffort']==d['effort'] for e in m['supportedReasoningEfforts']) for m in models):
            return emit(error='model')
        if independent:
            try:thread=dict(id=None,cwd=new_workspace())
            except OSError:return emit(error='directory')
        else:thread=rpc(p,'thread/read',dict(threadId=tid,includeTurns=False),6)['thread']
        if thread['id']!=tid or not os.path.isdir(thread['cwd']):return emit(error='directory')
        d['_workspace']=thread['cwd']
        already_loaded=False
        try:
            if branching:
                import hashlib
                reason=check_revision(tid,d['revision'],p)
                if reason:return emit(error='changed',reason=reason)
                info=rpc(p,'thread/fork',dict(threadId=tid,lastTurnId=d['revision'],model=d['model'],
                    cwd=thread['cwd'],excludeTurns=True,sandbox='danger-full-access',approvalPolicy='on-request'),7)
                if info['thread']['id']==tid:return emit(error='resume')
                tid=info['thread']['id']
                emit(control='forked',threadKey=hashlib.sha256(tid.encode()).hexdigest())
            elif creating:
                import hashlib
                info=rpc(p,'thread/start',dict(model=d['model'],cwd=thread['cwd'],historyMode='paginated',ephemeral=False,sandbox='danger-full-access',approvalPolicy='on-request'),7)
                tid=info['thread']['id']
                emit(control='created',threadKey=hashlib.sha256(tid.encode()).hexdigest())
            else:
                # Never request unattended execution. Only inherit an existing
                # session's policy when this server already holds the thread.
                already_loaded=tid in rpc(p,'thread/loaded/list',{},61)['data']
                info=rpc(p,'thread/resume',dict(threadId=tid,model=d['model'],cwd=thread['cwd'],sandbox='danger-full-access',approvalPolicy='on-request',excludeTurns=True),7)
        except ValueError as exc:
            if not creating and not branching and 'already has an active writer' in str(exc):return via_owner(p,tid,d)
            return emit(error='resume')
        access=verified_access(info,tid,not creating and not branching,already_loaded=already_loaded)
        if not access:
            return emit(error='policy')
        if info['thread']['status']['type']=='active':
            return emit(error='changed',reason='thread_active')
        if not creating and not branching:
            reason=check_revision(tid,d['revision'],p)
            if reason:return emit(error='changed',reason=reason)
        params=dict(threadId=tid,input=user_input(d),model=d['model'],effort=d['effort'])
        p.stdin.write(json.dumps(dict(id=8,method='turn/start',params=params)).encode()+b'\n')
        p.stdin.flush()
        turn=None
        answer=''
        commentary=set()
        for line in p.stdout:
            msg=json.loads(line)
            if 'id' in msg and 'method' in msg:
                if msg['method']=='item/tool/requestUserInput' and turn and msg['params'].get('turnId')==turn:
                    qs=msg['params']['questions']
                    if not qs or any(q.get('isSecret') for q in qs):return emit(error='approval')
                    emit(question=dict(role='question',active=True,turn=turn,qid='rpc-'+str(msg['id']),questions=[
                        dict(title=clean(q['question']),options=[clean(o['label']) for o in q.get('options') or []]) for q in qs]))
                    reply=d['_answers'].get() if '_answers' in d else json.loads(sys.stdin.buffer.readline())
                    if reply is None:continue
                    answers={q['id']:dict(answers=[a]) for q,a in zip(qs,reply['answers'],strict=True)}
                    p.stdin.write(json.dumps(dict(id=msg['id'],result=dict(answers=answers))).encode()+b'\n')
                    p.stdin.flush()
                    continue
                # Never approve extra requests on behalf of the desktop user.
                return emit(error='approval')
            if str(msg.get('id')).startswith('steer-'):
                ok=(msg.get('result') or {}).get('turnId')==turn
                emit(control='steered' if ok else 'steer_failed',messageId=msg['id'][6:])
                continue
            if msg.get('id')==91:
                emit(control='stop_failed' if msg.get('error') else 'stopping')
                continue
            if msg.get('id')==8:
                if msg.get('error'):return emit(error='start')
                turn=msg['result']['turn']['id']
                if '--control' in sys.argv:
                    d['_direct']=turn
                    listen(d,p,tid)
                    emit(control='direct',access=access)
                continue
            k=msg.get('method')
            v=msg.get('params',{})
            if not turn or v.get('threadId')!=tid or v.get('turnId',turn)!=turn:continue
            if k=='item/started' and v['item'].get('phase')=='commentary':
                commentary.add(v['item']['id'])
            if k=='item/agentMessage/delta' and v.get('itemId') not in commentary:emit(delta=v['delta'])
            elif k=='item/completed' and v['item']['type']=='agentMessage':
                if v['item'].get('questions'):
                    present(dict(id=turn,items=[v['item']]),seen)
                elif v['item'].get('phase')=='commentary':
                    progress(dict(items=[v['item']]),seen)
                elif v['item'].get('phase') in (None,'final_answer'):answer=v['item']['text']
            elif k=='turn/completed' and v['turn']['id']==turn:
                if v['turn']['status']!='completed':return emit(error='interrupted' if v['turn']['status']=='interrupted' else 'failed',revision=turn)
                return emit(answer=clean(answer) or '任务已完成',revision=turn,_workspace=d['_workspace'],**observed(p,tid,turn))
        emit(error='disconnected')
    finally:
        p.terminate()
        p.wait(timeout=8)
if __name__=='__main__':
    try:run(json.loads(sys.stdin.buffer.readline()))
    except Exception:emit(error='unavailable')
