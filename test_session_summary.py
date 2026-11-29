"""Offline session label tests. Load private module copies for safe self-edit testing."""
import json
import unittest
from unittest.mock import Mock, patch

from test_recovery import ROOT, load


class SummaryTests(unittest.TestCase):
    def test_labels_round_trip_without_touching_conversation(self):
        api = load(ROOT / 'api.py')
        session = api.AgentSession('gemini')
        session._record_history('user', 'Help with this')
        session._record_history('assistant', 'The indexing bug is fixed; review pending.')
        session.name = 'My project'
        session.last_interaction_id = 'real-chat'
        before = session.snapshot()
        with patch.object(api, 'call_interactions_api', return_value={
                'output_text': json.dumps({'title': 'Indexing bug', 'status': 'Review pending.'})}) as send:
            session.refresh_summary()
        payload = send.call_args.args[0]
        self.assertNotIn('tools', payload)
        self.assertNotIn('previous_interaction_id', payload)
        self.assertIn('indexing bug', payload['input'])
        self.assertEqual(session.snapshot(), before)
        restored = api.AgentSession()
        restored.load_from_dict(session.to_dict())
        self.assertEqual(restored.display_title, 'My project')
        self.assertEqual(restored.auto_title, 'Indexing bug')
        self.assertEqual(restored.status_line, 'Review pending.')
        restored.reset()
        self.assertFalse(restored.status_line or restored.auto_title)

    def test_refresh_schedule_and_failed_refresh(self):
        api = load(ROOT / 'api.py')
        engine = load(ROOT / 'engine.py')
        session = api.AgentSession('gemini')
        cb = Mock()
        with patch.object(engine, 'is_self_edit_mode', return_value=False), \
             patch.object(engine, 'build_system_prompt', return_value='test'), \
             patch.object(engine, 'persist_session', return_value=(True, None)) as save, \
             patch.object(session, '_send_gemini', return_value={'text': 'Answer'}), \
             patch.object(api, 'call_interactions_api', side_effect=[
                 {'output_text': '{"title":"First topic","status":"Under review"}'},
                 {'output_text': 'invalid JSON'}]) as summarize:
            for turn in range(1, 6):
                self.assertTrue(engine.run_turn(session, 'Question', callbacks=cb))
                self.assertEqual(summarize.call_count, sum(turn >= n for n in (2, 5)))
        self.assertEqual(session.turn_count, 5)
        self.assertEqual(session.status_line, 'Under review')
        self.assertEqual(save.call_count, 6)  # Five answers plus one valid refresh
        cb.on_warning.assert_called_once()


if __name__ == '__main__':
    unittest.main(exit=False, argv=['test_session_summary'])
