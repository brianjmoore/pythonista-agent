---
name: pythonista-sensors
description: Device sensors in Pythonista — motion (gravity, user acceleration, attitude, magnetometer), location (GPS fixes, geocoding, reverse geocoding, map snapshot images), and Bluetooth LE central via the cb module. Read when a script needs orientation/tilt, position/addresses/maps, or talks to BLE peripherals.
---

# Sensors

## motion

Must bracket reads with start/stop; values are meaningless before the first update arrives (sleep briefly after starting).

```python
import motion, time
motion.start_updates()
time.sleep(0.2)
try:
    for _ in range(50):
        gx, gy, gz = motion.get_gravity()
        ax, ay, az = motion.get_user_acceleration()   # minus gravity, in g
        roll, pitch, yaw = motion.get_attitude()      # radians
        mx, my, mz, accuracy = motion.get_magnetic_field()
        time.sleep(0.1)
finally:
    motion.stop_updates()
```

For games, `scene.gravity()` is a simpler tilt source (no start/stop needed).

## location

```python
import location, time
location.start_updates()
time.sleep(2)                                  # give it time to get a fix
loc = location.get_location()                  # dict or None: 'latitude', 'longitude', 'timestamp', also altitude/accuracy keys
location.stop_updates()
if loc:
    addr = location.reverse_geocode(loc)       # list of address dicts (usually 1)
    print(addr[0] if addr else 'no address')
```

- `get_location()` returns the most recent fix (None if none yet or unauthorized). Inspect `loc.keys()` for available fields.
- `geocode({'Street': 'Infinite Loop', 'City': 'Cupertino', 'Country': 'USA'})` → list of `{'latitude', 'longitude'}`.
- `reverse_geocode({'latitude': …, 'longitude': …})` → list of address dicts.
- `render_map_snapshot(lat, lng, width=1000, height=1000, map_type='standard'|'satellite'|'hybrid', show_poi=True, img_width=240, img_height=240, img_scale=0)` → `ui.Image`. `width`/`height` are meters of map span; `img_*` are output pixels.
- `is_authorized()`.

Geocoding needs network. For distances use haversine yourself (no built-in).

## cb — Bluetooth LE (central role only)

No peripheral role, no classic Bluetooth. Event-driven via a delegate; keep references to discovered peripherals. Full API and example flow: `reference/bluetooth.md`.

Module functions: `set_central_delegate(d)`, `scan_for_peripherals()`, `stop_scan()`, `connect_peripheral(p)`, `cancel_peripheral_connection(p)`, `get_state()`, `set_verbose(flag)`, `reset()` (disconnect all; call when done).
