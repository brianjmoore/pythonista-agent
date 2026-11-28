# Custom views, touch, drawing, images, animation

## Custom View subclass — every hook

```python
import ui

class Canvas(ui.View):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)      # optional; also called with no args when loaded from .pyui (before attrs are set)
        self.points = []
    def did_load(self): pass                    # after .pyui attributes applied
    def layout(self): pass                      # on resize — position subviews here
    def draw(self):                             # never call directly; use self.set_needs_display()
        ui.set_color('black')
        p = ui.Path()
        for i, (x, y) in enumerate(self.points):
            p.move_to(x, y) if i == 0 else p.line_to(x, y)
        p.line_width = 3
        p.stroke()
    def touch_began(self, touch): self.points = [touch.location]; self.set_needs_display()
    def touch_moved(self, touch): self.points.append(touch.location); self.set_needs_display()
    def touch_ended(self, touch): pass
    def update(self): pass                      # needs self.update_interval > 0
    def will_close(self): pass                  # save state here
    def keyboard_frame_will_change(self, frame): pass   # screen coords
    def keyboard_frame_did_change(self, frame): pass

Canvas(background_color='white').present('full_screen')
```

`ui.Touch`: `location, prev_location, phase ('began'|'moved'|'stationary'|'ended'|'cancelled'), timestamp, touch_id`.

## Drawing functions (inside draw() or an ImageContext)

- `ui.set_color(c)`, `ui.fill_rect(x, y, w, h)`, `ui.set_blend_mode(ui.BLEND_*)`, `ui.set_shadow(color, dx, dy, blur)`, `ui.concat_ctm(ui.Transform.rotation(rad))`.
- Text: `ui.draw_string(s, rect=(x,y,w,h), font=('<system>',12), color='black', alignment=ui.ALIGN_LEFT, line_break_mode=ui.LB_WORD_WRAP)`; `ui.measure_string(s, max_width=0, font=..., alignment=..., line_break_mode=...)` → (w, h).
- Paths: `ui.Path.rect(x,y,w,h)`, `ui.Path.oval(...)`, `ui.Path.rounded_rect(x,y,w,h,r)`, `ui.Path()` + `move_to, line_to, add_arc(cx, cy, r, start, end, clockwise=True), add_curve(ex,ey,c1x,c1y,c2x,c2y), add_quad_curve(ex,ey,cx,cy), close(), append_path(p)`; then `fill()`, `stroke()`, `add_clip()`, `hit_test(x,y)`. Attrs: `line_width, line_cap_style (ui.LINE_CAP_BUTT/ROUND/SQUARE), line_join_style (ui.LINE_JOIN_*), eo_fill_rule, set_line_dash([5,2], phase)`, `bounds`.
- Save/restore state: `with ui.GState(): ...`.

## Off-screen image rendering

```python
with ui.ImageContext(200, 200) as ctx:           # (width, height, scale=0)
    ui.set_color('white'); ui.fill_rect(0, 0, 200, 200)
    ui.Path.oval(20, 20, 160, 160).fill()
    img = ctx.get_image()                       # ui.Image
img.show()                                      # into console
open('out.png', 'wb').write(img.to_png())
```

## ui.Image

- `ui.Image.named('name')` — built-in asset (no extension; e.g. `'test:Pythonista'`, `'ionicons-beaker-256'`) or a file path with extension.
- `ui.Image.from_data(bytes, scale=1.0)`.
- `size, scale`, `draw(x,y,w,h)`, `draw_as_pattern(...)`, `clip_to_mask(...)`, `resizable_image(top,left,bottom,right)`, `with_rendering_mode(mode)` (template mode = tintable icons; get exact constant names via `[n for n in dir(ui) if 'RENDERING' in n]`), `to_png()`, `show()`.
- PIL ↔ ui: `ui.Image.from_data(buf.getvalue())` after saving the PIL image to a `BytesIO` as PNG; reverse: `PIL.Image.open(io.BytesIO(uiimg.to_png()))`.

Browse built-in image names via the "+" asset picker in the editor; don't invent names — if unsure, draw with Paths instead.

## Animation

```python
def anim():
    v.alpha = 0.0
    v.frame = (100, 100, 50, 50)
    v.transform = ui.Transform.rotation(3.14).concat(ui.Transform.scale(2, 2))
ui.animate(anim, duration=0.5, delay=0.0, completion=lambda: print('done'))
```

Animatable: `frame, bounds, center, alpha, background_color, transform` etc. `ui.Transform.rotation(rad) / scale(sx, sy) / translation(tx, ty)`, `.concat(t)`, `.invert()`. When a transform is set, `frame` is undefined — use `center`/`bounds`.

For game-like per-frame animation use `scene` instead (`pythonista-scene`); `scene.SceneView` can be embedded inside a ui view hierarchy.
