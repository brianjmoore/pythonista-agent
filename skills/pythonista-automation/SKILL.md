---
name: pythonista-automation
description: Integrating Pythonista scripts with the rest of iOS — share sheet extension (appex), Shortcuts/Siri actions and output (shortcuts), the custom Pythonista keyboard (keyboard), the pythonista3:// URL scheme and opening other apps, and scripting Pythonista's own editor (editor). Read when a script receives shared content, runs from Shortcuts/automations, powers a keyboard, is launched by URL, or edits code in the editor.
---

# Automation and app integration

First decide **where the script will run** — each context has different limits (see table in `pythonista-core`). Write scripts that check context and fall back to test data in the main app.

## Share sheet — `appex`

User enables "Run Pythonista Script" once in the share sheet's Edit Actions. Input getters return None / [] when absent:

`appex.get_text()`, `get_url()`, `get_urls()`, `get_image(image_type='pil'|'ui')`, `get_images(...)`, `get_image_data()` → bytes, `get_images_data()`, `get_file_path()`, `get_file_paths()`, `get_vcard()`, `get_vcards()`, `get_attachments(uti='public.data')`, `get_web_page_info()` (Safari only → dict `url, title, html, selection_html, selection_text, cookie, referrer`).

`appex.is_running_extension()`, `appex.finish(js=None)` (close the sheet; in Safari, optional JS runs on the page afterwards).

In the extension: no `webbrowser.open`, no `notification`, no camera; `present()` style ignored; less RAM.

```python
import appex, clipboard
def main():
    if not appex.is_running_extension():
        url = 'https://example.com'                  # test input in main app
    else:
        url = appex.get_url()
    if not url:
        print('No URL shared'); return
    clipboard.set(f'[link]({url})')
    print('Copied markdown link')
main()
```

(`appex.set_widget_view`/`is_widget` belong to the deprecated Today widget — don't use.)

## Shortcuts — `shortcuts`

"Run Pythonista Script" action options: library script or **Inline Script**; **Run in Pythonista** (on = launches app, full features; off = runs inside Shortcuts in the background); **Auto-Return to Shortcuts**; **Show When Run** (result sheet).

- Inputs: Shortcut *Arguments* → strings in `sys.argv[1:]`; *Input Files* → absolute temp paths in `sys.argv`.
- Output (only when **Run in Pythonista is off**): anything `print()`ed, or `shortcuts.set_output_data(bytes, filename, uti=None)`, `set_output_image(path | PIL | ui.Image)`, `set_output_files([{'path': …} | {'data': b'…', 'filename': 'x.txt', 'uti': …}])`, and `set_result_html(html_snippet)` for the result sheet. With Run-in-Pythonista on, write a file and fetch it with the "Get Pythonista File" action.
- Background shortcut limits: **no UI/dialogs, very little memory, can't open URLs**. Avoid importing heavy modules (pandas, matplotlib) there.
- `shortcuts.is_running_shortcut()` — True only in background-shortcut mode.
- `shortcuts.open_shortcuts_app(name=None, shortcut_input='')` — run a named shortcut.
- `shortcuts.open_url(url)` — like `webbrowser.open`.
- `shortcuts.pythonista_url(path='', action='run'|'open'|'exec', args=None, argv=None)` → `pythonista3://…` URL (path relative to local root or `iCloud/…`).

Other Shortcuts actions: "Add File to Pythonista", "Get Pythonista File" (path like `Folder/file.py`, iCloud via `icloud/…`). Personal automations (time, location, app opened) can trigger scripts via "Run Pythonista Script".

```python
import sys, shortcuts, json
text = sys.argv[1] if len(sys.argv) > 1 else 'test'
result = {'words': len(text.split())}
if shortcuts.is_running_shortcut():
    shortcuts.set_output_data(json.dumps(result).encode(), 'result.json')
else:
    print(result)
```

## URL scheme

- `pythonista3://MyScript.py?action=run&argv=foo&argv=bar` → `sys.argv = [path, 'foo', 'bar']`. `args=a%20b` splits on spaces (quote args with spaces); any `argv` overrides `args`.
- `root=icloud` or an `iCloud/` path prefix for iCloud scripts. Without `action=run` the script just opens in the editor.
- `pythonista3://?exec=<urlencoded code>` shows embedded code; user must confirm before it runs.
- Build URLs with `shortcuts.pythonista_url(...)` rather than by hand.
- Open other apps: `webbrowser.open('shortcuts://…')` or `shortcuts.open_url(...)` (not in extensions/background shortcuts).

## Keyboard — `keyboard`

Scripts can be run from the Pythonista keyboard ("PyKeys") in any app. Network/clipboard/file-writes require **Full Access** (`keyboard.has_full_access()`); some modules aren't available.

Functions: `is_keyboard()`, `insert_text(s)`, `backspace(times=1)`, `move_cursor(offset)`, `get_input_context()` → (before, after), `get_selected_text()` (truncated for >~1000 chars / multi-line — don't use it to replace large selections), `has_text()`, `get_document_id()`, `get_text_replacements()`, `get_appearance()` → 'dark'|'light', `play_input_click()`, `set_view(view=None, mode='current'|'minimized'|'expanded')`.

Custom keyboard UI: subclass `ui.View` and implement any of `kb_should_insert(self, text)` (return the text to insert, possibly modified), `kb_should_delete(self)` → bool, `kb_text_changed(self)`; then `keyboard.set_view(MyView(), 'expanded')`.

## Editor scripting — `editor`

For "editor action" scripts (added to the wrench menu) that operate on the file open in Pythonista:
`get_path()`, `get_text()` (includes unsaved edits), `get_selection()` → (start, end), `get_line_selection()`, `set_selection(start, end=None, scroll=False)`, `replace_text(start, end, replacement)` (one undo step per call), `make_new_file(name, content)`, `open_file(name, new_tab=False)`, `annotate_line(lineno, text='', style='warning'|'success'|'error', expanded=True, filename=None, scroll=False)` (1-based line), `clear_annotations(filename=None)`, `apply_ui_theme(view, theme_name=None)`, `present_themed(view, theme_name=None, **present_kwargs)`.

Useful for an agent: `editor.annotate_line` to surface lint/test errors inline, `make_new_file` to hand the user generated code.
