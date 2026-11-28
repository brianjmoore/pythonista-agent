# notification — full reference

Local notifications only (no push).

`notification.schedule(message=None, delay=0, sound_name=None, action_url=None, title=None, subtitle=None, attachments=None, trigger=None, actions=None, identifier=None)` → identifier string.

- `delay`: seconds from now.
- `sound_name`: None = silent, `'default'` = system sound, or a built-in sound name / file.
- `action_url`: opened when tapped (e.g. a `pythonista3://` run URL — see pythonista-automation).
- `attachments`: list of file paths (copied immediately).
- `identifier`: scheduling again with the same id replaces the pending one.

## trigger dict

Calendar-based keys (use only what you need): `repeats, year, quarter, month, day, weekday, weekday_ordinal, week_of_month, week_of_year, hour, minute, second`. Repeats no more than once per minute.

```python
# Every day at 08:30
notification.schedule('Morning check', trigger={'hour': 8, 'minute': 30, 'repeats': True})
```

Location-based keys: `latitude, longitude, radius` (m, default 100), `entry`, `exit` (both default True), `repeats`. Requires location permission.

## actions list

Each dict: `title`, `url` (or `action_url`), `foreground` (bool — pythonista:// scripts run in background unless True), `destructive` (red), `text_input` (bool; put `{text_input}` in the URL), `text_input_button_title`, `text_input_placeholder`.

```python
notification.schedule('Log water?', delay=3600, actions=[
    {'title': 'Log', 'url': 'pythonista3://log.py?action=run&args={text_input}',
     'text_input': True, 'text_input_placeholder': 'ml'},
    {'title': 'Skip', 'url': 'pythonista3://', 'destructive': True},
])
```

## Management

`notification.get_scheduled()` → list of ids; `cancel(id)`; `cancel_all()`; `remove_delivered(id)`; `remove_all_delivered()`.
