"""Offline binding tests. Never use the installed credential directory."""
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from aiohttp.test_utils import TestClient,TestServer
import header,binding

class TestBinding(unittest.IsolatedAsyncioTestCase):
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

    async def test_second_browser(self):
        with tempfile.TemporaryDirectory() as d, patch.object(binding,'root',Path(d)):
            binding.save('session','primary',None)
            binding.save('test-pair','t'*43,900)
            app=header.web.Application()
            app.router.add_route('*','/{path:.*}',header.handle)
            async with TestClient(TestServer(app)) as c:
                h={'Host':'localhost','Origin':'https://localhost'}
                owner=dict(h,Cookie=binding.cookie+'=primary')
                url='/codex-lab/'
                async def claim(headers):
                    return await c.post(url+'claim',headers=headers,data='t'*43)
                async def models(headers):
                    return (await c.get(url+'models',headers=headers)).status
                self.assertEqual((await claim(owner)).status,403)
                response=await claim(h)
                self.assertEqual(response.status,204)
                self.assertEqual(int(response.cookies[binding.cookie]['max-age']),43200)
                test=dict(h,Cookie=binding.cookie+'='+response.cookies[binding.cookie].value)
                self.assertEqual((await claim(h)).status,403)
                self.assertEqual(await models(test),200)
                self.assertEqual(await models(owner),200)
                with patch('binding.time.time',return_value=10**10):
                    self.assertEqual(await models(test),401)
                    self.assertEqual(await models(owner),200)
                self.assertEqual((await c.post(url+'end',headers=test,data='logout')).status,204)
                self.assertEqual(await models(test),401)
                self.assertEqual(await models(owner),200)

if __name__=='__main__':unittest.main()
