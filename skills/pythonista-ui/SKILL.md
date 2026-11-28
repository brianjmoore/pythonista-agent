---
name: pythonista-ui
description: Building native iOS GUIs in Pythonista with the `ui` module — views, layout, presenting, buttons/text/tables/web views, actions and delegates, custom drawing, animation. Read when a script needs any on-screen interface beyond a simple prompt (for one-off prompts use pythonista-io instead).
---

# Pythonista `ui` module

UIKit-like, simplified. `ui.View` is the base of every control; **only `ui.View` itself may be subclassed** (not Button, Label, etc.).

## Minimal working app

```python
import ui

def tapped(sender):              # actions take exactly one arg: the control
    sender.superview['out'].text = 'Hello'

v = ui.View(name='Demo', background_color='white')   # name = title bar text
b = ui.Button(title='Tap me', action=tapped)
b.frame = (20, 20, 120, 40)
b.flex = 'R'                     # autoresize flags
v.add_subview(b)
v.add_subview(ui.Label(name='out', frame=(20, 80, 280, 40), flex='W'))
v.present('sheet')               # returns immediately
v.wait_modal()                   # optional: block script until closed
```

Constructors accept any attribute as a keyword (`ui.Label(text='x', font=('<system-bold>', 18))`).

## Layout essentials

- `frame=(x, y, w, h)` in the parent's coordinates, origin top-left. Also `x, y, width, height, center, bounds`.
- `flex`: string of `W H L R T B` (flexible width/height/left/right/top/bottom margin). `'WH'` = fill parent; `'LRTB'` = stay centered.
- Before `present()`, a fresh `ui.View()` is 100×100. For exact sizing, override `layout()` in a `ui.View` subclass and position subviews from `self.width/self.height` (called on every resize/rotation).
- Find subviews by name: `view['name']`. `subviews`, `superview` are read-only.
- Colors: CSS names, `'#rrggbb'`, `(r,g,b[,a])` floats 0–1, or a single gray float.
- Fonts: `('<system>', 17)`, `('<system-bold>', 17)`, or a font name like `('Menlo', 14)`.

## present()

`present(style='default', animated=True, popover_location=None, hide_title_bar=False, title_bar_color=None, title_color=None, orientations=None, hide_close_button=False)`

Styles: `'full_screen'`, `'sheet'` (swipe-down dismiss), `'popover'` (iPad only), `'panel'` (slides in beside the console). On iPhone everything is effectively full-screen. In the share extension, style is ignored. Close programmatically with `view.close()`. Use `will_close()` in a subclass to save state.

Title-bar buttons: `view.right_button_items = [ui.ButtonItem(title='Save', action=f)]` (ButtonItem is NOT a View).

## Threading rules (critical)

All actions and delegate callbacks run on the main UI thread.
- Anything blocking (network, `time.sleep`, `console.alert`, `dialogs.*`) inside a callback → decorate with `@ui.in_background`.
- Delegate methods that return a value must NOT be backgrounded.
- `ui.delay(func, seconds)` schedules on the UI thread; `ui.cancel_delays()` cancels all.
- For periodic updates in a custom view: implement `update()` and set `self.update_interval = 0.5`.

## Choosing a control

| Need | Use | Key attrs |
|---|---|---|
| Tap target | `Button` | `title, image, action, enabled, font, tint_color` |
| Static text | `Label` | `text, font, text_color, alignment, number_of_lines (0 = unlimited)` |
| One-line input | `TextField` | `text, placeholder, secure, keyboard_type, action (on end editing), delegate` |
| Multi-line text | `TextView` | `text, editable, font, delegate, selected_range` |
| Lists | `TableView` + `ListDataSource` | see `reference/tables.md` |
| Toggle | `Switch` | `value, action` |
| Slider 0–1 | `Slider` | `value, continuous, action` |
| Tabs/segments | `SegmentedControl` | `segments, selected_index, action` |
| Dates | `DatePicker` | `date, mode, action` |
| Images | `ImageView` | `image, content_mode, load_from_url(url)` |
| Scrolling | `ScrollView` | `content_size, content_offset, delegate` |
| HTML / web | `WebView` | `load_url, load_html, eval_js, delegate` |
| Drill-down navigation | `NavigationView(root_view)` | `push_view, pop_view` |
| Spinner | `ActivityIndicator` | `start(), stop(), style` |

Full attribute/delegate details: `reference/controls.md`.
Tables: `reference/tables.md`.
Custom views, touch, drawing, images, animation: `reference/drawing.md`.

## .pyui files

`ui.load_view('MyUI')` loads a UI designed in Pythonista's visual editor (`MyUI.pyui`, path relative to the script; omitted path = script name + `.pyui`). Action names in the file are resolved in the caller's namespace, so **define action functions before calling `load_view`**. `ui.load_view_str(json)` / `ui.dump_view(view)` round-trip JSON. When generating code from scratch, prefer building views in code — the agent cannot use the visual designer.

## Utilities

`ui.get_screen_size()`, `ui.get_window_size()` (differs in iPad split view), `ui.get_ui_style()` → `'dark'|'light'`, `ui.parse_color(c)`, `ui.convert_point(pt, from_view, to_view)`, `ui.animate(fn, duration=0.25, delay=0.0, completion=None)`.

To match the user's editor theme: `import editor; editor.present_themed(view, style='sheet')`.

## Common mistakes

- Subclassing `ui.Button`/`ui.Label` → not allowed; compose inside a `ui.View` subclass.
- Calling `console.alert` in an action without `@ui.in_background` → deadlock/freeze.
- Layout math in `__init__` using `self.width` → still 100; do it in `layout()`.
- Forgetting the script exits: presenting is fine (view stays up), but code after `present()` runs immediately unless you `wait_modal()`.
