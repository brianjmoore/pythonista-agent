# ui controls — detailed reference

All controls inherit `ui.View` attributes: `alpha, background_color, border_color, border_width, corner_radius, bounds, center, frame, x, y, width, height, flex, hidden, name, subviews, superview, tint_color, touch_enabled, multitouch_enabled, transform, content_mode, on_screen, navigation_view, left_button_items, right_button_items, update_interval`.

View methods: `add_subview(v), remove_subview(v), bring_to_front(), send_to_back(), present(...), close(), wait_modal(), set_needs_display(), size_to_fit()`.

Hardware keyboard shortcuts (in a View subclass): return a list of dicts from `get_key_commands()` — `{'input': 'S', 'modifiers': 'cmd', 'title': 'Save'}` (arrows: `'up' 'down' 'left' 'right'`, `'esc'`, `'\r'`, `'\b'`; modifiers `ctrl, alt, cmd, shift` comma-separated) — and handle them in `key_command(self, sender)` where `sender` is that dict.

## Button
`action, title, image (ui.Image), background_image, font, enabled`. Setting `title` in the constructor auto-sizes it.

## ButtonItem (title bar only; not a View)
`ui.ButtonItem(title=None, image=None, action=None, enabled=True, tint_color=None)`. Use a title OR an image.

## Label
`text, text_color, font, alignment (ui.ALIGN_LEFT / ALIGN_CENTER / ALIGN_RIGHT …), number_of_lines, line_break_mode (ui.LB_WORD_WRAP, LB_CHAR_WRAP, LB_CLIP, plus truncation modes — list with `[n for n in dir(ui) if n.startswith('LB_')]`), scales_font, min_font_scale`.

## TextField
Attrs: `text, placeholder, text_color, font, alignment, secure, bordered, enabled, clear_button_mode ('never'|'always'|'while_editing'|'unless_editing'), keyboard_type, autocapitalization_type, autocorrection_type (None/True/False), spellchecking_type, action, delegate`.
Methods: `begin_editing(), end_editing()`.
Keyboard types: `ui.KEYBOARD_DEFAULT, KEYBOARD_ASCII, KEYBOARD_NUMBERS, KEYBOARD_NUMBER_PAD, KEYBOARD_DECIMAL_PAD, KEYBOARD_PHONE_PAD, KEYBOARD_NAME_PHONE_PAD, KEYBOARD_EMAIL, KEYBOARD_URL, KEYBOARD_TWITTER, KEYBOARD_WEB_SEARCH`.
Autocap: `ui.AUTOCAPITALIZE_NONE, AUTOCAPITALIZE_WORDS, AUTOCAPITALIZE_SENTENCES, AUTOCAPITALIZE_ALL`.

Delegate (all optional):
```python
class TFDelegate:
    def textfield_should_begin_editing(self, tf): return True
    def textfield_did_begin_editing(self, tf): pass
    def textfield_did_end_editing(self, tf): pass
    def textfield_should_return(self, tf):
        tf.end_editing(); return True
    def textfield_should_change(self, tf, range, replacement): return True
    def textfield_did_change(self, tf): pass
```

## TextView
Attrs: `text, editable, selectable, font, text_color, alignment, keyboard_type, autocapitalization_type, autocorrection_type, spellchecking_type, selected_range (start, end), auto_content_inset (default True — avoids keyboard), delegate`.
Methods: `begin_editing(), end_editing(), replace_range((start, end), text)`.
Delegate: `textview_should_begin_editing, textview_did_begin_editing, textview_did_end_editing, textview_should_change(tv, range, replacement), textview_did_change, textview_did_change_selection`.

## Switch / Slider / SegmentedControl
- `Switch`: `value (bool), enabled, action`. Fixed size.
- `Slider`: `value (0.0–1.0, scale it yourself), continuous (False = action only on release), action`.
- `SegmentedControl`: `segments (list of str), selected_index (-1 = none), enabled, action`.

## DatePicker
`date (datetime.datetime), mode, countdown_duration (seconds), enabled, action`.
Modes: `ui.DATE_PICKER_MODE_TIME, DATE_PICKER_MODE_DATE, DATE_PICKER_MODE_DATE_AND_TIME, DATE_PICKER_MODE_COUNTDOWN`.

## ImageView
`image`, `content_mode` (`ui.CONTENT_SCALE_ASPECT_FIT` is usually what you want; also `CONTENT_SCALE_TO_FILL, CONTENT_SCALE_ASPECT_FILL, CONTENT_CENTER, CONTENT_TOP…`), `load_from_url(url)` (async).

## ScrollView
`content_size (w, h)` must exceed `bounds` to scroll. Also `content_offset, content_inset (top,left,bottom,right), paging_enabled, scroll_enabled, bounces, always_bounce_vertical/horizontal, directional_lock_enabled, shows_vertical/horizontal_scroll_indicator, indicator_style, decelerating, dragging, tracking`. Delegate: `scrollview_did_scroll(self, scrollview)`.

## WebView
Methods: `load_url(url), load_html(html), go_back(), go_forward(), reload(), stop(), eval_js(js)` / `evaluate_javascript(js)` → result string. Attr: `scales_page_to_fit`.
Delegate:
```python
class WVDelegate:
    def webview_should_start_load(self, wv, url, nav_type): return True   # intercept custom schemes here
    def webview_did_start_load(self, wv): pass
    def webview_did_finish_load(self, wv): pass
    def webview_did_fail_load(self, wv, error_code, error_msg): pass
```
Pattern for JS→Python: have the page navigate to `myapp://payload` and catch it in `webview_should_start_load`, returning False.

## NavigationView
`nav = ui.NavigationView(root_view)`; `nav.push_view(v, animated=True)`, `nav.pop_view(animated=True)`; `navigation_bar_hidden, bar_tint_color, title_color`. Each pushed view's `name` is its title. Present the NavigationView, not the root.

## ActivityIndicator
`start(), stop(), hides_when_stopped, style` (`ui.ACTIVITY_INDICATOR_STYLE_GRAY`, `_WHITE`, `_WHITE_LARGE`). Not available in the visual designer.
