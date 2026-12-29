"""Offline binding tests. Never use the installed credential directory."""
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from aiohttp.test_utils import TestClient,TestServer
import header,binding

class TestBinding(unittest.IsolatedAsyncioTestCase):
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
