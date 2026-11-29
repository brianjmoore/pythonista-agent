"""Run after repairing the agent to import a self-edit transcript as a new session."""
from recovery import read_transcript, recovery_dir


def import_transcript(path, sessions_dir=None):
    from api import AgentSession
    from sessions import save_session
    from tools import describe_workspace

    header, history = read_transcript(path)
    session = AgentSession(header['provider'], header['model'])
    session.history = history
    session.recovered_context_pending = True
    from pathlib import Path
    meta = describe_workspace(str(Path(__file__).resolve().parent))
    return save_session(session, workspace_meta=meta, name='Recovered ' + path.stem,
                        sessions_dir=sessions_dir)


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
