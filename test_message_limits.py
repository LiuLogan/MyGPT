import unittest
from unittest.mock import patch,AsyncMock
from aiohttp.test_utils import TestClient,TestServer
import header

class MessageLimits(unittest.IsolatedAsyncioTestCase):
 async def test_limits(self):
  app=header.web.Application()
  app.router.add_route('*','/{path:.*}',header.handle)
  h={'Host':'localhost','Origin':header.origin,'Sec-Fetch-Site':'same-origin','X-Codex-Intent':'desktop-turn'}
  model=next(iter(header.models))
  d=dict(id='a'*36,key='b'*64,revision='test',model=model,effort=header.models[model]['levels'][0],confirm='desktop-turn',messageId='c'*36)
  with patch.object(header,'access',AsyncMock(return_value=None)),patch.object(header,'work_rpc',AsyncMock(return_value={'started':True})) as rpc,patch.object(header,'stream_job',AsyncMock(side_effect=lambda *args:header.web.Response())):
   async with TestClient(TestServer(app)) as c:
    for route in ('work','queue','steer'):
     for text,status in [('中文\n'*6000,200),('字'*100000,200),('字'*100001,400),('😀'*50001,400)]:
      rpc.reset_mock()
      result=await c.post('/codex-lab/'+route,headers=h,json=dict(d,text=text))
      self.assertEqual(result.status,status,route)
      if status==200:self.assertEqual(rpc.await_args.args[0]['text'],text)
      else:rpc.assert_not_awaited()

