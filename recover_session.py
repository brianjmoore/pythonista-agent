"""Run after repairing the agent to import a self-edit transcript as a new session."""
import json
import re
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from recovery import mark_journal, read_transcript, recovery_dir


def import_transcript(path, sessions_dir=None, *, recovered_id=None):
    from api import AgentSession
    from sessions import save_session
    from tools import describe_workspace

    header, history = read_transcript(path)
    session = AgentSession(header['provider'], header['model'])
    session.history = history
    session.recovered_context_pending = True
    if recovered_id:
        session.session_id = recovered_id
    meta = describe_workspace(str(Path(__file__).resolve().parent))
    # A recovery label is a fallback, not a name chosen by the user.
    session.auto_title = 'Recovered ' + path.stem
    return save_session(session, workspace_meta=meta, sessions_dir=sessions_dir)


def startup_recovery(resume=None, initial_dir=None, sessions_dir=None):
    """Return (session data, notice) or defer to ordinary startup. Never calls a model."""
    if initial_dir or resume not in (None, 'last', 'latest', '-1'):
        return None, None  # Honor an explicit workspace, session or picker.
    from sessions import get_default_sessions_dir, load_session_file
    try:
        # Legacy journals have no state suffix and must not trigger an import.
        path = max(recovery_dir().glob('*.pending.jsonl'), default=None)
        if path is None:
            return None, None
        handled = max(recovery_dir().glob('*.recovered.jsonl'), default=None)
        if handled and handled > path:
            return None, None  # Older interrupted turns remain available manually.
        saved_dir = Path(sessions_dir or get_default_sessions_dir())
        with path.open('rb') as stream:
            source_id = json.loads(stream.readline())['session']
        if re.fullmatch(r'[A-Za-z0-9._-]+', source_id):
            original = saved_dir / (source_id + '.json')
            if original.is_file():
                try:
                    saved = load_session_file(str(original))
                except (ValueError, OSError):
                    saved = {}  # A broken normal save is precisely why we journal.
                if saved.get('saved_turn_journal') == path.name:
                    mark_journal(path, 'saved')
                    return saved, None
        # If interrupted between importing and renaming, reuse that exact session.
        rid = 'recovered-' + uuid5(NAMESPACE_URL, path.name).hex
        target = saved_dir / (rid + '.json')
        if not target.is_file():
            import_transcript(path, saved_dir, recovered_id=rid)
        data = load_session_file(str(target))
        mark_journal(path, 'recovered')
        notice = 'Recovered an interrupted self-edit turn. The original was not changed. No tools were replayed.'
        if any('outcome unknown; do not replay' in h.get('text', '') for h in data['history']):
            notice += ' A tool outcome is unknown; check the workspace before continuing.'
        return data, notice
    except Exception as exc:
        return None, f'Automatic recovery could not finish: {exc}. The transcript is in Agent Recovery.'


def main():
    files = sorted(recovery_dir().glob('*.jsonl'), reverse=True)
    if not files:
        print('No self-edit transcripts in', recovery_dir())
        return
    for index, path in enumerate(files, 1):
        print(f'{index}. {path.name}')
    choice = input('Transcript number (Return to cancel): ').strip()
    if choice.isdecimal() and 1 <= int(choice) <= len(files):
        print('New session:', import_transcript(files[int(choice) - 1]))
        print('Open it from saved sessions to continue. No tool calls were replayed.')


if __name__ == '__main__':
    main()
