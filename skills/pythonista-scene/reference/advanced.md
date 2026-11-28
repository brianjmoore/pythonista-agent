# scene — shaders and the classic render loop

## Shaders (`Shader(glsl_src)`)

Attach to `SpriteNode.shader` or `EffectNode.shader`. GLSL ES fragment shader. Declare the automatic inputs you use:

```glsl
precision highp float;
varying vec2 v_tex_coord;        // UV
uniform sampler2D u_texture;     // sprite texture (EffectNode: its rendered children)
uniform float u_time;            // scene time
uniform vec2  u_sprite_size;     // points
uniform float u_scale;           // screen scale
uniform vec4  u_tint_color;      // premultiplied SpriteNode.color
uniform vec4  u_fill_color;      // used when the sprite has no texture
uniform vec2  u_offset;          // a custom uniform
void main(void) {
    vec2 p = -1.0 + 2.0 * v_tex_coord + (u_offset / u_sprite_size * 2.0);
    float len = length(p);
    vec2 uv = v_tex_coord + (p/len) * 1.5 * cos(len*50.0 - u_time*10.0) * 0.03;
    gl_FragColor = texture2D(u_texture, uv);
}
```

Python side: `node.shader = Shader(src)`, `node.shader.set_uniform('u_offset', (dx, dy))`, `get_uniform(name)`. Custom uniforms may be float, vec2/3/4, or `sampler2D` (pass a `Texture`). Animate with `Action.set_uniform(name, value, duration)`.

A `Scene` is an `EffectNode` with `effects_enabled = False` by default; enable it and set `self.shader` for full-screen post-processing.

## Classic render loop (legacy, slower)

Override `draw()` in the Scene instead of adding nodes; it's called every frame on a blank canvas. Drawing functions come from `scene_drawing` (available via `from scene import *`): `background(color)`, `fill(color)`, `stroke(color)`, `stroke_weight(w)`, `no_fill()`, `no_stroke()`, `rect(x, y, w, h)`, `ellipse(x, y, w, h)`, `line(x1, y1, x2, y2)`, `image(name, x, y, w, h)`, `text(txt, font_name, font_size, x, y, alignment)`, `translate(x, y)`, `rotate(deg)`, `scale(x, y)`, `push_matrix()`, `pop_matrix()`, `tint(color)`.

Note `rotate()` here takes degrees, unlike node rotation (radians). Verify signatures with `help(scene_drawing)` before relying on less common ones. Old `Layer`/`Animation` classes still exist for compatibility — don't use them in new code.
