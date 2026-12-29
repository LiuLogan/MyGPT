"""Offline binding tests. Never use the installed credential directory."""
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from aiohttp.test_utils import TestClient,TestServer
import header,binding

class TestBinding(unittest.IsolatedAsyncioTestCase):
    def test_nodes(self):
        host='pc.example.ts.net'
        self.assertTrue(header.node_list([],host)[0]['local'])
        self.assertEqual(len(header.node_list([dict(name='work',host='two.example.ts.net')],host)),2)
        for bad in ['evil.invalid','two.example.ts.net/a','user@two.example.ts.net','two.example.ts.net?x']:
            with self.assertRaises(ValueError):
                header.node_list([dict(name='x',host=bad)],host)

    async def test_independent(self):
        with tempfile.TemporaryDirectory() as d, patch.object(binding,'root',Path(d)):
            binding.save('session','existing',None)
            binding.save('trusted','t'*43,900)
            app=header.web.Application()
            app.router.add_route('*','/{path:.*}',header.handle)
            async with TestClient(TestServer(app)) as c:
                h={'Host':'localhost','Origin':'https://localhost'}
                r=await c.post('/claim',headers=h,data='t'*43)
                raw=r.cookies[binding.cookie].value
                with patch('binding.time.time',return_value=10**10):
                    self.assertTrue(binding.grant(raw))
                self.assertFalse(binding.grant(raw+'X'))
                self.assertEqual(binding.grant('existing'),'session')
                h['Cookie']=binding.cookie+'='+raw
                self.assertEqual((await c.post('/end',headers=h,data='end')).status,204)
                self.assertIsNone(binding.grant(raw))
                self.assertEqual(binding.grant('existing'),'session')

    async def test_owner(self):
        with tempfile.TemporaryDirectory() as d, patch.object(binding,'root',Path(d)):
            app=header.web.Application()
            app.router.add_route('*','/{path:.*}',header.handle)
            marker=Path(d)/'legacy'
            marker.write_text('a'*32)
            async with TestClient(TestServer(app)) as c:
                h={'Host':'localhost','Cookie':'__Host-codex-trial='+'x'*43}
                with patch('binding.legacy_valid',return_value=False):
                    self.assertFalse((await c.get('/',headers=h)).cookies)
                with patch('binding.legacy_valid',return_value=True):
                    r=await c.get('/',headers=h)
                self.assertFalse(marker.exists())
                raw=r.cookies[binding.cookie].value
                with patch('binding.time.time',return_value=10**10):
                    self.assertTrue(binding.valid('session',raw))
                binding.revoke()
                self.assertFalse(binding.valid('session',raw))

    async def test_lifecycle(self):
        with tempfile.TemporaryDirectory() as d, patch.object(binding,'root',Path(d)):
            binding.save('pair','x'*43,900)
            app=header.web.Application()
            app.router.add_route('*','/{path:.*}',header.handle)
            async with TestClient(TestServer(app)) as c:
                url='/codex-lab/'
                h={'Host':'localhost','Origin':'https://localhost'}
                self.assertEqual((await c.get(url+'models',headers=h)).status,401)
                r=await c.post(url+'claim',headers=h,data='x'*43)
                self.assertEqual(r.status,204)
                self.assertEqual((await c.post(url+'claim',headers=h,data='x'*43)).status,403)
                h['Cookie']=binding.cookie+'='+r.cookies[binding.cookie].value
                self.assertEqual((await c.get(url+'models',headers=h)).status,200)
                self.assertEqual((await c.post(url+'end',headers=dict(h,Origin='https://other.invalid'),data='end')).status,403)
                with patch('binding.time.time',return_value=10**10):
                    self.assertEqual((await c.get(url+'models',headers=h)).status,401)
                self.assertEqual((await c.post(url+'end',headers=h,data='end')).status,204)
                self.assertEqual((await c.get(url+'models',headers=h)).status,401)

if __name__=='__main__':unittest.main()
