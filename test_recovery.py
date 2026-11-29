"""Offline self-edit recovery checks; no edits to the live agent or saved sessions."""
import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import recovery

ROOT = Path(__file__).resolve().parent


def load(path):
    spec = importlib.util.spec_from_file_location('test_copy_' + path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class RecoveryTest(unittest.TestCase):
    def test_broken_saver(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            saver = root / 'sessions.py'
            shutil.copyfile(ROOT / 'sessions.py', saver)
            sessions = load(saver)
            api = load(ROOT / 'api.py')
            engine = load(ROOT / 'engine.py')
            original = api.AgentSession()
            original._record_history('user', 'Earlier question')
            original._record_history('assistant', 'Earlier answer')
            directory = root / 'journals'

            def break_save():
                path, = directory.iterdir()
                self.assertEqual(json.loads(path.read_bytes().splitlines()[-1])['event'], 'start')
                saver.write_text('raise RuntimeError("broken saver")\n', encoding='utf-8')
                return 'edited saver'

            calls = [{'id': '1', 'name': 'break_save', 'arguments': {}}]
            cb = Mock()
            with patch.object(recovery, 'recovery_dir', return_value=directory), \
                 patch.object(engine, 'is_self_edit_mode', return_value=True), \
                 patch.object(engine, 'build_system_prompt', return_value='test'), \
                 patch.object(engine, 'TOOL_DISPATCH', {'break_save': break_save}), \
                 patch.object(engine, 'save_session', side_effect=lambda *a, **k: load(saver)), \
                 patch.object(original, 'send_user_message', return_value={'text': 'Editing', 'tool_calls': calls}), \
                 patch.object(original, 'send_tool_results', return_value={'text': 'Done'}):
                self.assertTrue(engine.run_turn(original, 'Edit this', callbacks=cb))
            cb.on_warning.assert_called_once()
            with self.assertRaisesRegex(RuntimeError, 'broken saver'):
                load(saver)  # simulated restart
            path, = directory.iterdir()
            text = path.read_text(encoding='utf-8')  # no agent required
            for expected in ('Earlier question', 'Earlier answer', 'Edit this', 'Editing', 'break_save', 'edited saver', 'Done'):
                self.assertIn(expected, text)
            with patch.dict(sys.modules, {'api': api, 'sessions': sessions}):
                importer = load(ROOT / 'recover_session.py')
                data = sessions.load_session_file(importer.import_transcript(path, root / 'saved'))
            restored = api.AgentSession()
            restored.load_from_dict(data)
            self.assertNotEqual(original.session_id, restored.session_id)
            self.assertTrue(restored.recovered_context_pending)
            restored.provider = 'gemini'
            with patch.object(restored, '_send_gemini', return_value={'text': 'ok'}) as send:
                restored.send_user_message('Next', '')
                self.assertIn('edited saver', send.call_args.args[0])
                self.assertFalse(restored.recovered_context_pending)

    def test_failed_dispatch_record_stops_tool(self):
        engine = load(ROOT / 'engine.py')
        session = load(ROOT / 'api.py').AgentSession()
        tool = Mock()
        cb = Mock()
        calls = [{'id': 'a', 'name': 'edit', 'arguments': {}}]
        journal = Mock()
        journal.record.side_effect = [None, OSError('no space')]
        with patch.object(engine, 'is_self_edit_mode', return_value=True), patch.object(
                recovery, 'Journal', return_value=journal), patch.object(
                engine, 'TOOL_DISPATCH', {'edit': tool}), patch.object(
                engine, 'build_system_prompt', return_value='test'), patch.object(
                session, 'send_user_message', return_value={'tool_calls': calls}):
            self.assertFalse(engine.run_turn(session, 'test', callbacks=cb))
        tool.assert_not_called()
        cb.on_error.assert_called_once()

    def test_automatic_recovery_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            saved = root / 'sessions'
            api = load(ROOT / 'api.py')
            sessions = load(ROOT / 'sessions.py')
            with patch.object(recovery, 'recovery_dir', return_value=root), patch.dict(
                    sys.modules, {'api': api, 'sessions': sessions}):
                importer = load(ROOT / 'recover_session.py')
                source = api.AgentSession()
                original = Path(sessions.save_session(source, sessions_dir=saved))
                before = original.read_bytes()
                journal = recovery.Journal(source, 'Repair', [])
                journal.record('response', text='', calls=[('x', 'edit', {})])
                journal.record('start', id='x')
                self.assertEqual(importer.startup_recovery('other'), (None, None))
                # Simulate a second crash after the imported session was saved.
                with patch.object(importer, 'mark_journal', side_effect=OSError('interruption')):
                    _, warning = importer.startup_recovery(sessions_dir=saved)
                    self.assertIn('could not finish', warning)
                data, notice = importer.startup_recovery(sessions_dir=saved)
                self.assertIn('unknown', notice)
                self.assertNotEqual(source.session_id, data['id'])
                self.assertTrue(data['recovered_context_pending'])
                self.assertEqual(original.read_bytes(), before)
                self.assertEqual(importer.startup_recovery(sessions_dir=saved), (None, None))
                self.assertEqual(len(list(saved.glob('*.json'))), 2)

    def test_clean_save_and_legacy_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            saved = root / 'sessions'
            sessions = load(ROOT / 'sessions.py')
            with patch.object(recovery, 'recovery_dir', return_value=root), patch.dict(sys.modules, {'sessions': sessions}):
                importer = load(ROOT / 'recover_session.py')
                (root / 'legacy.jsonl').write_text('old journal', encoding='utf-8')
                self.assertEqual(importer.startup_recovery(sessions_dir=saved), (None, None))
                source = load(ROOT / 'api.py').AgentSession()
                j = recovery.Journal(source, 'done', [])
                source.saved_turn_journal = j.path.name
                sessions.save_session(source, sessions_dir=saved)  # crash before journal rename
                data, notice = importer.startup_recovery(sessions_dir=saved)
                self.assertIsNone(notice)
                self.assertEqual(source.session_id, data['id'])
                self.assertEqual(importer.startup_recovery(sessions_dir=saved), (None, None))
                self.assertEqual(len(list(saved.glob('*.json'))), 1)

    def test_interrupted_call(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(recovery, 'recovery_dir', return_value=Path(temp)):
            session = Mock(session_id='test', model='test', provider='gemini', history=[])
            j = recovery.Journal(session, 'prompt', [])
            j.record('response', text='', calls=[('a', 'first', {}), ('b', 'second', {})])
            j.record('start', id='a')
            with j.path.open('ab') as f:
                f.write(b'{"event":"result","value":"\xe2')
            _, history = recovery.read_transcript(j.path)
            self.assertIn('outcome unknown', history[-2]['text'])
            self.assertIn('not dispatched', history[-1]['text'])


if __name__ == '__main__':
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(RecoveryTest)
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
        raise AssertionError('Recovery tests failed')
