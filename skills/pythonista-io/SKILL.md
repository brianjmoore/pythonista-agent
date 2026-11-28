---
name: pythonista-io
description: Quick user interaction and system services in Pythonista without building a full UI — console output/alerts/HUD, dialogs (forms, lists, text, date pickers, document picker, share sheet), clipboard text/images, keychain secrets, local notifications, plus contacts and reminders. Read when a script needs to ask the user something, show a result, store a secret, copy/paste, or schedule a notification.
---

# Pythonista I/O and system services

**Threading:** every function here that shows UI blocks until dismissed. Call them from top-level script code, or from a `ui` callback decorated with `@ui.in_background` — never directly on the UI thread.

## console — output and simple alerts

- `console.clear()`, `console.set_color(r, g, b)` (floats 0–1, affects following output; set your default color back explicitly afterwards), `console.set_font(name, size)` / `console.set_font()` to reset.
- `console.alert(title, message='', button1, button2, button3, hide_cancel_button=False)` → 1/2/3 for the tapped button. **Cancel raises `KeyboardInterrupt`** — catch it if cancel shouldn't end the script.
- `console.input_alert(title, message, input, ok_button_title, hide_cancel_button=False)` → str.
- `console.password_alert(title, message, password, ok_button_title, hide_cancel_button=False)` → str.
- `console.login_alert(title, message, login, password, ok_button_title)` → (login, password).
- `console.hud_alert(message, icon='success'|'error', duration=1.8)` — transient toast; blocks for duration (0.25–5 s).
- `console.secure_input(prompt)` — hidden `input()`.
- `console.show_image(path)`, `console.write_link(title, url)`, `console.hide_output()`.
- `console.quicklook(path_or_list)` — full-screen preview (PDF, images, Office, CSV, text…).
- `console.open_in(path)` → bundle id of chosen app or None.
- `console.show_activity()` / `hide_activity()` — status-bar spinner.
- `console.set_idle_timer_disabled(True)` — keep screen awake during long jobs.
- `console.is_in_background()`.

```python
import console
try:
    choice = console.alert('Export', 'Format?', 'CSV', 'JSON')
except KeyboardInterrupt:
    raise SystemExit
```

## dialogs — structured input (all return None on cancel)

- `dialogs.list_dialog(title='', items=None, multiple=False)` → item or list.
- `dialogs.edit_list_dialog(title='', items=None, move=True, delete=True)` → edited list.
- `dialogs.text_dialog(title='', text='', font=('<system>', 16), autocorrection=None, autocapitalization=ui.AUTOCAPITALIZE_SENTENCES, spellchecking=None)` → str.
- `dialogs.date_dialog(title)`, `time_dialog`, `datetime_dialog` → `datetime.datetime`; `duration_dialog` → seconds (float).
- `dialogs.form_dialog(title='', fields=None, sections=None)` → dict keyed by field `'key'` (falls back to `'title'`).
  - Field dict: `type` (required: `'switch' 'text' 'url' 'email' 'password' 'number' 'check' 'datetime' 'date' 'time'`), `key`, `title`, `value` (str for text-like incl. number, bool for switch, datetime for date types), optional `placeholder, autocorrection, autocapitalization, tint_color, icon`.
  - Multiple sections: `sections=[('Account', fields1), ('Options', fields2, 'footer text')]`.
  - `'number'` fields come back as **strings** — convert yourself.
- `dialogs.pick_document(types=['public.data'])` → temp file path (copy to keep). Use UTIs, e.g. `['public.image']`, `['com.adobe.pdf']`, `['public.comma-separated-values-text']`.
- Sharing: `dialogs.share_text(s)`, `share_url(url)`, `share_image(img)` (PIL or ui.Image).
- `dialogs.alert / input_alert / login_alert / password_alert / hud_alert` are re-exports of the console versions.

```python
import dialogs
r = dialogs.form_dialog('New entry', fields=[
    {'type': 'text', 'key': 'name', 'title': 'Name', 'placeholder': 'required'},
    {'type': 'number', 'key': 'qty', 'title': 'Qty', 'value': '1'},
    {'type': 'switch', 'key': 'urgent', 'title': 'Urgent', 'value': False},
    {'type': 'date', 'key': 'due', 'title': 'Due'},
])
if r: qty = int(r['qty'] or 0)
```

## clipboard

`clipboard.get()` → str ('' if empty), `clipboard.set(s)`, `clipboard.get_image(idx=0)` → PIL image or None, `clipboard.set_image(pil_img, format='png'|'jpeg', jpeg_quality=0.75)`.

## keychain — secrets (API keys, passwords)

`keychain.set_password(service, account, password)`, `get_password(service, account)` → str or None, `delete_password(service, account)`, `reset_keychain()` (wipes everything — never call casually). Pythonista-private; can't read other apps' secrets.

```python
import keychain, console
key = keychain.get_password('openai', 'api') or console.password_alert('API key')
keychain.set_password('openai', 'api', key)
```
Never hard-code secrets in generated scripts; use this pattern.

## notification — local notifications

Not available in the share-sheet extension. Delivered even after the script/app exits. Details and trigger/action formats: `reference/notifications.md`.

```python
import notification
nid = notification.schedule('Stretch!', delay=1800, title='Break', sound_name='default',
                            action_url='pythonista3://MyScript.py?action=run')
notification.cancel(nid)
```

## contacts and reminders

Both prompt for permission on first use. Full API: `reference/contacts-reminders.md`.

```python
import reminders, datetime
r = reminders.Reminder()                       # default list; or Reminder(calendar)
r.title = 'Buy flour'
r.due_date = datetime.datetime.now() + datetime.timedelta(hours=2)
a = reminders.Alarm(); a.date = r.due_date; r.alarms = [a]
r.save()
open_items = reminders.get_reminders(completed=False)

import contacts
for p in contacts.find('Ann'):                 # prefix search
    print(p.full_name, p.phone)                # phone = [(label, value), ...]
```
