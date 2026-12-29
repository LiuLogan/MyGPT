"""Two isolated cookie jars, actual HTTP handler + job dispatcher, no model calls."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase,main
from unittest.mock import patch
from aiohttp import web
from aiohttp.test_utils import TestClient,TestServer
import binding,header,quota

class Handoff(IsolatedAsyncioTestCase):
    def test_stable_reading_anchor(self):
        from history import messages
        item=dict(type='userMessage',id='original',content=[dict(type='text',text='private')])
        def anchors(items):
            return [row['anchor'] for row in messages(dict(turns=[dict(id='turn',items=items)]))]
        mark=anchors([item])[0]
        previous,current=anchors([dict(item,id='older'),item])
        self.assertNotEqual(mark,previous)
        self.assertEqual(mark,current)
        self.assertNotIn('private',mark)

    def test_prompt_replay_omits_local_attachment_paths(self):
        def attach(d):
            d['text']+=' [private attachment path]'
        start=dict(id='a'*36,action='start',key='b'*64,revision='v1',
                   text='Original prompt',model='sample',effort='medium')
        with patch.object(quota,'job',{}),patch.object(quota.relay_files,'attach',attach),patch.object(quota.threading,'Thread'):
            self.assertTrue(quota.desktop(start)['started'])
            self.assertNotIn('text',quota.desktop(dict(action='current')))
            read=dict(action='read',id=start['id'],offset=0,eventIndex=0)
            expected=dict(control='prompt',text='Original prompt',delta='')
            self.assertEqual(quota.desktop(read),expected)
            self.assertEqual(quota.desktop(read),expected)
            self.assertEqual(quota.desktop(dict(read,eventIndex=1)),dict(delta=''))

    def test_same_question_two_devices(self):
        from concurrent.futures import ThreadPoolExecutor
        from io import BytesIO
        import json
        stream=BytesIO()
        card=dict(qid='rpc-1',turn='turn1',questions=[{}])
        job=dict(input=stream,key='thread',questions=[card],running=True)
        def submit(value):
            return quota.desktop(dict(action='answer',key='thread',turn='turn1',qid='rpc-1',answers=[value]))
        with patch.object(quota,'job',job),patch.object(quota,'answered',set()),ThreadPoolExecutor(2) as pool:
            results=list(pool.map(submit,['one','two']))
            self.assertEqual(results.count({'sent':True}),1)
            self.assertEqual(results.count({'error':'expired'}),1)
            self.assertIn(json.loads(stream.getvalue())['answers'],[['one'],['two']])

    async def test_attach(self):
        job_id='a'*36
        key='b'*64
        job=dict(id=job_id,key=key,model='test',effort='medium',running=True,
                 text='partial',mode='direct',events=[],step=0)
        ops=[]
        async def rpc(data):
            ops.append(data['action'])
            return quota.desktop(data)
        with TemporaryDirectory() as d,patch.object(binding,'root',Path(d)),patch.object(header,'work_rpc',rpc),patch.object(quota,'job',job):
            binding.save('session','original',None)
            binding.save('trusted','b'*43,900)
            app=web.Application()
            app.router.add_route('*','/{path:.*}',header.handle)
            srv=TestServer(app)
            async with TestClient(srv) as client:
                common={'Host':'localhost','Origin':'https://localhost','Sec-Fetch-Site':'same-origin','X-Codex-Intent':'desktop-turn'}
                self.assertEqual((await client.get('/current',headers=common)).status,401)
                self.assertEqual((await client.get('/nodes',headers=common)).status,401)
                desktop=dict(common,Cookie=binding.cookie+'=original')
                r=await client.post('/claim',headers=common,data='b'*43)
                phone=dict(common,Cookie=binding.cookie+'='+r.cookies[binding.cookie].value)
                for h in (desktop,phone):
                    self.assertEqual((await (await client.get('/current',headers=h)).json())['id'],job_id)
                r=await client.post('/resume',json={'id':job_id},headers=phone)
                self.assertIn(b'partial',await r.content.readline())
                self.assertEqual((await client.post('/end',headers=phone,data='logout')).status,204)
                self.assertEqual(await r.content.read(),b'')
                self.assertEqual((await client.get('/current',headers=phone)).status,401)
                self.assertEqual((await client.get('/current',headers=desktop)).status,200)
                job.update(running=False,final=dict(answer='done'))
                self.assertEqual(await (await client.get('/current',headers=desktop)).json(),{'running':False})
                self.assertNotIn('start',ops)
if __name__=='__main__':main()
