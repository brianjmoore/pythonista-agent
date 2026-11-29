"""Independent self-edit transcript. No agent or provider imports here."""
import json
import os
from datetime import datetime
from pathlib import Path
from uuid import uuid4


def recovery_dir():
    return Path.home() / 'Documents' / 'Agent Recovery'


class Journal:
    def __init__(self, session, prompt, images):
        directory = recovery_dir()
        directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        self.path = directory / f'{stamp}-{uuid4().hex[:8]}.pending.jsonl'
        self.record('turn', session=session.session_id, provider=session.provider,
                    model=session.model, history=session.history, prompt=prompt,
                    images=[{'label': i.get('label', 'image'), 'mime_type': i.get('mime_type'),
                             'thumb_b64': i.get('thumb_b64') or i.get('data', '')} for i in images or []])

    def finish(self, state):
        self.path = mark_journal(self.path, state)

    def record(self, event, **fields):
        try:
            line = json.dumps({'event': event, **fields}, ensure_ascii=False)
            with self.path.open('a', encoding='utf-8') as stream:
                stream.write(line + '\n')
                stream.flush()
                os.fsync(stream.fileno())
        except Exception as exc:
            raise RuntimeError(f'Recovery write failed ({self.path}): {exc}. Stopping turn.') from exc


def mark_journal(path, state):
    """Rename atomically; keep all transcripts available for manual recovery."""
    if state not in ('saved', 'cancelled', 'recovered') or not path.name.endswith('.pending.jsonl'):
        raise ValueError('Invalid recovery state transition')
    return path.rename(path.with_name(path.name.removesuffix('.pending.jsonl') + f'.{state}.jsonl'))


def read_transcript(path):
    """Return (header, display history); never interpret entries as executable calls."""
    header = None
    history = []
    pending = {}
    with Path(path).open('rb') as stream:
        for line in stream:
            if not line.endswith(b'\n'):  # interrupted append (possibly mid-UTF-8)
                break
            row = json.loads(line)
            event = row['event']
            if header is None:
                if event != 'turn':
                    raise ValueError('Missing transcript header')
                header = row
                history.extend(row['history'])
                history.append({'role': 'user', 'text': row['prompt'], 'images': row['images']})
            elif event == 'response':
                if row['text']:
                    history.append({'role': 'assistant', 'text': row['text']})
                for cid, name, args in row['calls']:
                    entry = {'role': 'assistant', 'text': f'Requested {name}: {json.dumps(args, ensure_ascii=False)} (not dispatched)'}
                    history.append(entry)
                    pending[cid] = entry
            elif event == 'start':
                entry = pending[row['id']]
                entry['text'] = entry['text'].removesuffix(' (not dispatched)') + ' (outcome unknown; do not replay)'
            elif event == 'result':
                entry = pending.pop(row['id'])
                entry['text'] = entry['text'].removesuffix(' (outcome unknown; do not replay)')
                label = 'Tool error' if row['error'] else 'Tool result'
                history.append({'role': 'assistant', 'text': f'{label} ({row["id"]}): ' + json.dumps(row['result'], ensure_ascii=False)})
    if header is None:
        raise ValueError('No complete recovery header')
    return header, history
