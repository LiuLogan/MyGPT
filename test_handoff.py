"""Two isolated cookie jars, actual HTTP handler + job dispatcher, no model calls."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase,main
from unittest.mock import patch
from aiohttp import web
from aiohttp.test_utils import TestClient,TestServer
import binding,header,quota

class Handoff(IsolatedAsyncioTestCase):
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
