"""Deliver selected answers as user text, never as a permission response."""
import sys,json,uuid
from history import index,cards
from reader import start,rpc
from desktop_turn import revision

def send(d):
    p=start()
    try:
        tid=next((tid for tid,x in index(p) if x['key']==d['key'] and not x['archived']),None)
        if not tid:return dict(error='expired')
        turn=rpc(p,'thread/turns/list',dict(threadId=tid,limit=1,itemsView='full',deferImages=True),9)['data'][0]
        card=cards(turn,True).get(d['qid'])
        if turn['id']!=d['turn'] or not card or not card['active']:return dict(error='expired')
        text='\n'.join('针对「'+q['title']+'」，我的回答是：'+a for q,a in zip(card['questions'],d['answers'],strict=True))
        if len(text)>8000:return dict(error='length')
        msg=dict(threadId=tid,input=[dict(type='text',text=text,text_elements=[])],clientUserMessageId=str(uuid.uuid4()))
        current=revision(tid)
        if current is not None:
            if current==turn['id'] and turn['status']=='completed':
                return dict(error='followup',revision=current,text=text)
            return dict(error='expired')
        try:
            rpc(p,'turn/steer',dict(msg,expectedTurnId=turn['id']),10)
            return dict(sent=True)
        except ValueError as e:
            if not any(x in str(e).lower() for x in ('not found','not loaded','no active turn','resume','not running','no active thread')):return dict(error='unconfirmed')
        current=revision(tid)
        if current==turn['id']:return dict(error='followup',revision=current,text=text)
        if current is not None:return dict(error='expired')
        rpc(p,'thread/queue/add',msg,11)
        return dict(queued=True)
    finally:
        p.terminate();p.wait(timeout=8)
if __name__=='__main__':print(json.dumps(send(json.loads(sys.stdin.buffer.readline()))))
