---
name: pythonista-core
description: ALWAYS read first before writing any code that will run in Pythonista on iOS. Covers the runtime (Python 3.10, single process, no subprocess), threading rules, file locations, run contexts (app vs share sheet vs Shortcuts vs keyboard), and an index of the deeper Pythonista skills to load next.
---

# Pythonista core

Code you write runs inside **Pythonista 3.4 on iOS/iPadOS**, interpreter **Python 3.10**.
It is NOT a desktop Python. Read this file fully, then load only the sub-skill(s) the task needs.

## Hard constraints (violating these = broken script)

- **No child processes.** `subprocess` and `multiprocessing` import fine but launching anything raises `PermissionError`. Everything runs in the app's own process. No shell, no `os.system`, no `pip` at runtime.
- **No terminal libs.** `readline` and `curses` are unavailable. `input()` works in the console.
- **No Tkinter / Qt / pygame.** GUIs use the `ui` module (see `pythonista-ui`); games/animation use `scene` (see `pythonista-scene`). A web GUI via bundled `bottle`/`flask` + `ui.WebView` is also an option.
- **No compiled third-party packages beyond what ships.** Only pure-Python packages can be added (copy into the script's folder or into "Python Modules › site-packages"). See `pythonista-packages` for what is already bundled (numpy, pandas, matplotlib, PIL, requests, bs4, …).
- **Background time is short.** When the app goes to the background, scripts may be suspended after ~30 s. Long-running work needs the app in the foreground.
- `turtle` is a partial custom port.

## Threading model (the #1 source of bugs)

- Top-level script code runs on the **interpreter thread**.
- `ui` actions and delegate callbacks run on the **main (UI) thread**. Anything slow or blocking there freezes the app.
- Blocking dialogs (`console.alert`, `dialogs.*`, `input_alert`, network calls, `time.sleep`) must NOT run on the UI thread. Decorate the callback with `@ui.in_background`.
- Delegate methods that must *return a value* (e.g. `textfield_should_change`, `tableview_number_of_rows`) must stay on the UI thread and return fast — never decorate those with `@ui.in_background`.
- `view.present()` returns immediately. To block until the view closes, call `view.wait_modal()` right after (only works from the interpreter thread).
- UIKit calls via `objc_util` usually need `@objc_util.on_main_thread`.

## Files and paths

- **Specify the encoding for text files, even in one-off inspection snippets.** Pythonista’s default can be ASCII. For UTF-8 files use `path.read_text(encoding="utf-8")`, `path.write_text(text, encoding="utf-8")`, or `open(path, encoding="utf-8")`. If a file uses another encoding, specify that encoding instead; don’t use `errors="ignore"` to hide a mismatch.

- A script's working directory is the folder containing the script, so relative paths are relative to the script.
- Local ("This iPhone") documents root: `os.path.expanduser('~/Documents')`. This folder is shared with the share-sheet/Shortcuts/keyboard extensions but is not visible in the Files app.
- iCloud Drive documents are separate (visible in Files). In `shortcuts.pythonista_url()` and the Shortcuts actions, iCloud paths use an `icloud/` / `iCloud/` prefix.
- Files returned by `dialogs.pick_document()` and Shortcuts "Input Files" are temporary — copy them if you need to keep them.
- `sys.argv` receives arguments from URL-scheme launches, Shortcuts, and long-press on the run button.

## Run contexts — check where you are

| Context | Detect with | Notable limits |
|---|---|---|
| Main app | default | everything available |
| Share sheet extension | `appex.is_running_extension()` | no `webbrowser.open`, no `notification`, no camera; `present()` style ignored; less memory |
| Shortcuts (background, "Run in Pythonista" off) | `shortcuts.is_running_shortcut()` | no UI except result sheet; very limited memory; cannot open URLs; output = `print()` or `shortcuts.set_output_*` |
| Pythonista keyboard | `keyboard.is_keyboard()` | network/clipboard/file writes need "Full Access"; not all modules available |

Write scripts that degrade gracefully, e.g. supply dummy input when `appex.is_running_extension()` is False.

## Getting output to the user

- `print()` goes to the console. `console.clear()`, `console.set_color(r,g,b)`, `console.hud_alert(msg)` for quick feedback.
- Images: `PIL_image.show()` or `ui.Image.show()` display inline in the console. `matplotlib`'s `plt.show()` also renders into the console.
- Files: `console.quicklook(path)` previews; `console.open_in(path)` shows "Open in…"; `dialogs.share_text/share_url/share_image` show the share sheet.

## When unsure about an API

You are running inside the real environment, so verify instead of guessing:
`import ui; print([n for n in dir(ui) if not n.startswith('_')])` or `help(ui.TableView)`.
Prefer documented APIs below over `objc_util` hacks.

## Sub-skill index — load the one(s) you need

| Need | Skill |
|---|---|
| Native GUI: views, buttons, tables, text input, web views, custom drawing, animation | `pythonista-ui` |
| 2D games, sprites, frame loop, touch-driven animation, shaders | `pythonista-scene` |
| Simple prompts/forms/pickers, alerts, console output, clipboard, keychain, local notifications, contacts, reminders | `pythonista-io` |
| Photo library, camera, audio playback/recording, text-to-speech, speech recognition | `pythonista-media` |
| Accelerometer/gyro, GPS/geocoding/map snapshots, Bluetooth LE | `pythonista-sensors` |
| Share sheet, Shortcuts/Siri, custom keyboard, URL scheme, scripting the editor | `pythonista-automation` |
| Calling arbitrary iOS (Objective-C) APIs | `pythonista-objc` |
| Which third-party packages exist (numpy, pandas, requests, matplotlib…), stdlib gaps, adding packages | `pythonista-packages` |

Less common built-in modules not covered in depth: `canvas` (legacy vector drawing — prefer `ui` drawing), `linguistictagger` (NL tagging). Use `help()` on them if needed.
