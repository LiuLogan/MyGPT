import sqlite3
import unittest
from unittest.mock import Mock, patch
import desktop_turn as turn


class Rejections(unittest.TestCase):
    def test_desktop_policy_only_on_resume(self):
        info = dict(thread=dict(id='a'), sandbox=dict(type='readOnly'), approvalPolicy='never')
        self.assertEqual(turn.verified_access(info, 'a', True), 'readOnly')
        self.assertIsNone(turn.verified_access(info, 'a', False))
        self.assertIsNone(turn.verified_access(info, 'b', True))
        info['sandbox']['type'] = 'dangerFullAccess'
        self.assertIsNone(turn.verified_access(info, 'a', True))
        self.assertEqual(turn.verified_access(info, 'a', True, already_loaded=True), 'full')
        self.assertIsNone(turn.verified_access(info, 'a', False, already_loaded=True))
        self.assertIsNone(turn.verified_access(info, 'b', True, already_loaded=True))
        info['approvalPolicy'] = 'on-request'
        self.assertEqual(turn.verified_access(info, 'a', False), 'full')
        info['sandbox']['type'] = 'unknown'
        self.assertIsNone(turn.verified_access(info, 'a', True))

    def test_revision(self):
        for row, expected in [
            (None,'history_missing'),
            (('a','inProgress'),'history_pending'),
            (('a','unknown'),'history_unknown'),
            (('b','completed'),'revision_mismatch'),
            (('a','completed'),None),
            (('a','interrupted'),None),
            (('a','failed'),None),
        ]:
            with self.subTest(row=row), patch.object(turn,'latest_turn',return_value=row):
                self.assertEqual(turn.check_revision('id','a'),expected)
        with patch.object(turn,'latest_turn',side_effect=sqlite3.OperationalError):
            self.assertEqual(turn.check_revision('id','a'),'history_unavailable')
            self.assertEqual(turn.check_revision('id','starting'),'missing_revision')

    def test_writer_checks_before_queue_add(self):
        for queue,reason in [([1],'queue_pending'),([],'writer_unknown'),(None,'queue_unknown')]:
            with patch.object(turn,'rpc',return_value={'data':queue},side_effect=ValueError if queue is None else None) as rpc, patch.object(turn,'latest_turn',return_value=('a','completed')), patch.object(turn,'observed',return_value={'effort':None}), patch.object(turn,'emit') as emit:
                turn.via_owner(None,'id',{'revision':'a'})
                emit.assert_called_once_with(error='changed',reason=reason)
                self.assertEqual(rpc.call_count,1)

    def test_launch_checks(self):
        d=dict(key='test',revision='a',model='test',effort='low')
        with patch.object(turn,'start',return_value=Mock()), patch.object(turn,'index',return_value=[]), patch.object(turn,'emit') as emit:
            turn.run(d)
            emit.assert_called_once_with(error='changed',reason='thread_missing')
        thread=dict(id='id',cwd='.',status={'type':'active'})
        responses=[{'data':[dict(model='test',supportedReasoningEfforts=[dict(reasoningEffort='low')])]},
                   dict(thread=thread),dict(data=['id']),dict(thread=thread,sandbox={'type':'dangerFullAccess'},approvalPolicy='never')]
        with patch.object(turn,'start',return_value=Mock()) as start, patch.object(turn,'index',return_value=[('id',dict(key='test',archived=False))]), patch.object(turn,'latest_turn',return_value=('a','completed')), patch.object(turn,'rpc',side_effect=responses), patch.object(turn,'emit') as emit:
            turn.run(d)
            emit.assert_called_once_with(error='changed',reason='thread_active')
            start.return_value.stdin.write.assert_not_called()
