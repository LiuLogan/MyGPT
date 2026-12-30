import unittest
from unittest.mock import patch,Mock
import history
import desktop_turn

class Recovery(unittest.TestCase):
    def test_pending(self):
        for status,turn,queue,expected in [
            ('idle','interrupted',[],None),
            ('notLoaded','interrupted',[],None),
            ('idle','completed',[1],'queue_pending'),
            ('active','inProgress',[],'thread_active'),
            ('active','interrupted',[],'history_unknown'),
            ('idle','inProgress',[],'history_unknown')]:
            replies=[{'data':[dict(id='r',status=turn)]},
                     {'thread':dict(id='t',status={'type':status})},{'data':queue}]
            with self.subTest(status=status,turn=turn),patch.object(history,'rpc',side_effect=replies),patch.object(desktop_turn,'latest_turn',return_value=('r','inProgress')),patch('pathlib.Path.exists',return_value=False):
                self.assertEqual(desktop_turn.check_revision('t','r',Mock()),expected)
                self.assertEqual(desktop_turn.check_revision('t','old',Mock()),'revision_mismatch')

    def test_interrupt_guard(self):
        for state,turn,allowed in [('unknown','r',False),('external','r',False),('active','old',False),('active','r',True),('tool','r',True)]:
            reader=history.HistoryReader()
            reader.process=Mock()
            reader.process.poll.return_value=None
            with patch.object(history,'index',return_value=[('t',dict(key='k',archived=False))]),patch.object(history,'activity',return_value=dict(turn=turn,state=state)),patch.object(history,'rpc') as rpc:
                result=reader.fetch('k',dict(interrupt='r'))
                self.assertEqual(bool(result.get('requested')),allowed)
                if allowed:rpc.assert_called_once_with(reader.process,'turn/interrupt',dict(threadId='t',turnId='r'),74)
                else:rpc.assert_not_called()
