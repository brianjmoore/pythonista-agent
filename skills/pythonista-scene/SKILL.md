---
name: pythonista-scene
description: 2D games and hardware-accelerated animation in Pythonista with the `scene` module — Scene subclasses, node tree (SpriteNode, LabelNode, ShapeNode), Actions, per-frame update(), touch handling, tilt control, GLSL shaders, embedding in ui. Read when a script needs a game, simulation, or continuously animated graphics.
---

# Pythonista `scene` module

Subclass `Scene`, add nodes, call `run()`. **Origin (0, 0) is the bottom-left** (unlike `ui`, which is top-left). Angles are radians; positive = counter-clockwise.

## Skeleton

```python
from scene import *
import sound

class Game(Scene):
    def setup(self):                         # size/bounds already valid here
        self.background_color = 'midnightblue'
        self.player = SpriteNode('spc:PlayerShip1Orange', position=self.size / 2, parent=self)
        self.score = LabelNode('0', font=('Menlo', 24), position=(40, self.size.h - 40), parent=self)

    def did_change_size(self):               # rotation: re-layout here
        pass

    def update(self):                        # ~60x/sec; self.dt = seconds since last frame, self.t = total
        x, y, z = gravity()                  # tilt, for motion control
        p = self.player.position + (x * 15, y * 15)
        p.x = max(0, min(self.size.w, p.x)); p.y = max(0, min(self.size.h, p.y))
        self.player.position = p

    def touch_began(self, touch):
        laser = SpriteNode('spc:LaserBlue9', position=self.player.position, z_position=-1, parent=self)
        laser.run_action(Action.sequence(Action.move_by(0, 1000), Action.remove()))
        sound.play_effect('arcade:Laser_1')

    def touch_moved(self, touch): pass
    def touch_ended(self, touch): pass
    def pause(self): pass                    # app backgrounded
    def resume(self): pass
    def stop(self): pass                     # user closed scene — save state

run(Game(), PORTRAIT)                        # or LANDSCAPE / DEFAULT_ORIENTATION
```

Built-in asset names like `'spc:PlayerShip1Orange'`, `'arcade:Laser_1'`, `'test:Pythonista'` come from Pythonista's asset picker. Do not invent asset names; if you need art you are not sure exists, use `ShapeNode` / `SpriteNode(color=..., size=...)` instead.

`run(scene, orientation=DEFAULT_ORIENTATION, frame_interval=1, anti_alias=False, show_fps=False, multi_touch=True)`. `frame_interval=2` → 30 fps. Orientation lock is ignored on iPad.

`print()` output and exceptions appear in a status line at the bottom of the scene view while debugging.

## Nodes

All nodes: `position, z_position (draw order), rotation, x_scale, y_scale, alpha, speed, paused, parent, children (read-only list), scene, frame, bbox` and `add_child(n), remove_from_parent(), run_action(a, key=None), remove_action(key), remove_all_actions(), point_to_scene(p), point_from_scene(p), render_to_texture(crop_rect)`. Passing `parent=self` in the constructor adds the node.

- `SpriteNode(texture=None, position=…, size=None, color='white', blend_mode=…, parent=…)` — texture can be an asset name, a `Texture`, or None (solid colored rect). Attrs: `anchor_point` (default (0.5, 0.5) = centered), `color` (tint), `size`, `texture`, `shader`, `blend_mode`.
- `LabelNode(text, font=('Helvetica', 20), …)` — `text`, `font`; re-renders on change (avoid changing every frame for many labels).
- `ShapeNode(path=ui.Path…, fill_color='white', stroke_color='clear', shadow=None, …)` — `path` is a `ui.Path`; stroke width = `path.line_width`; `shadow=(color, dx, dy, radius)`.
- `EffectNode` — renders children to an offscreen buffer; `shader`, `crop_rect`, `effects_enabled`, `blend_mode`.
- `Texture(asset_name_or_ui_Image)`; `subtexture((x, y, w, h))` in unit coords (sprite sheets); `filtering_mode = FILTERING_NEAREST` for pixel art; `size`.

Scene attrs: `size`, `bounds`, `t`, `dt`, `touches` (dict touch_id → Touch), `background_color`, `view`. Modal overlays: `present_modal_scene(other)`, `dismiss_modal_scene()`.

Touch: `touch.location`, `touch.prev_location`, `touch.touch_id`. Hit-test: `if touch.location in node.frame:`.

## Actions (declarative animation)

Default duration 0.5 s. Timing modes: `TIMING_LINEAR` (default), `TIMING_EASE_IN/_OUT/_IN_OUT` (+ `_2` variants), `TIMING_SINODIAL`, `TIMING_ELASTIC_IN/OUT/IN_OUT`, `TIMING_BOUNCE_IN/OUT/IN_OUT`, `TIMING_EASE_BACK_IN/OUT/IN_OUT`.

`Action.move_to(x, y, dur, timing)`, `move_by(dx, dy, …)`, `rotate_to/rotate_by(rad, …)`, `scale_to/scale_by(s, …)`, `scale_x_to`, `scale_y_to`, `fade_to/fade_by(alpha, …)`, `wait(sec)`, `remove()`, `call(func)` (or `call(func, duration)` → `func(node, progress)`), `sequence(a, b, …)`, `group(a, b, …)`, `repeat(a, count)` (≤0 = forever), `repeat_forever(a)`, `set_uniform(name, value, dur, timing)`.

Use `run_action(a, key='move')` so a new action with the same key replaces the old one.

## Geometry

`Point`, `Size` (`.w`, `.h`), `Vector2` support `+ - * /` with vectors or scalars; `abs(p2 - p1)` = distance. `Rect(x, y, w, h)`: `contains_point, contains_rect, intersects, intersection, union, inset, translate, center(), min_x, max_x, min_y, max_y`. Any 2-/4-tuple works where a Point/Rect is expected.

## Module functions

`gravity()` → (x, y, z), `get_screen_size()`, `get_screen_scale()`, `get_image_path(name)`, `get_controllers()` (MFi gamepads; also override `controller_changed(self, key, value)`).

## Embedding in a ui layout

```python
import ui
from scene import SceneView
sv = SceneView(frame=(0, 0, 400, 400), flex='WH')
sv.scene = Game()
container = ui.View(); container.add_subview(sv); container.present('sheet')
```
SceneView attrs: `scene, paused, frame_interval, anti_alias, shows_fps`. From a running scene, `self.view` is its SceneView.

## Shaders and classic drawing

Custom GLSL fragment shaders and the legacy immediate-mode `draw()` loop: see `reference/advanced.md`. Prefer nodes + actions — much faster.
