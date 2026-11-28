# cb — Bluetooth LE central

## Delegate callbacks (all optional)

- `did_update_state(self)`
- `did_discover_peripheral(self, p)` — may fire repeatedly per device; store `p`
- `did_connect_peripheral(self, p)`
- `did_fail_to_connect_peripheral(self, p, error)` — `error = (code, description)`
- `did_disconnect_peripheral(self, p, error)`
- `did_discover_services(self, p, error)`
- `did_discover_characteristics(self, s, error)`
- `did_write_value(self, c, error)`
- `did_update_value(self, c, error)` — new bytes in `c.value`

## Objects

Peripheral: `name` (str|None), `uuid`, `state` (0 disconnected, 1 connecting, 2 connected), `manufacturer_data` (readable before connecting), `services`; methods `discover_services()`, `discover_characteristics(service)`, `read_characteristic_value(c)`, `write_characteristic_value(c, data_bytes, with_response)`, `set_notify_value(c, flag=True)`.

Service: `uuid`, `primary`, `characteristics`.

Characteristic: `uuid`, `value` (bytes|None), `notifying`, `properties` (bitmask of `cb.CH_PROP_READ, CH_PROP_WRITE, CH_PROP_WRITE_WITHOUT_RESPONSE, CH_PROP_NOTIFY, CH_PROP_INDICATE, CH_PROP_BROADCAST, …`).

States from `get_state()`: `cb.CM_STATE_UNKNOWN, CM_STATE_RESETTING, CM_STATE_UNSUPPORTED, CM_STATE_UNAUTHORIZED, CM_STATE_POWERED_OFF, CM_STATE_POWERED_ON`.

UUIDs are uppercase hex strings; compare case-insensitively (`c.uuid.upper() == '2A37'`).

## Flow: subscribe to a heart-rate-style notify characteristic

```python
import cb, time

class D:
    def __init__(self): self.p = None
    def did_discover_peripheral(self, p):
        if p.name and 'Polar' in p.name and not self.p:
            self.p = p; cb.connect_peripheral(p)
    def did_connect_peripheral(self, p):
        p.discover_services()
    def did_discover_services(self, p, error):
        for s in p.services:
            p.discover_characteristics(s)
    def did_discover_characteristics(self, s, error):
        for c in s.characteristics:
            if c.properties & cb.CH_PROP_NOTIFY:
                self.p.set_notify_value(c, True)
    def did_update_value(self, c, error):
        print(c.uuid, c.value.hex() if c.value else None)

cb.set_central_delegate(D())
cb.scan_for_peripherals()
try:
    while True: time.sleep(0.1)       # keep the script alive; stop with the X button
except KeyboardInterrupt:
    cb.reset()
```

Call `cb.stop_scan()` once you've found your device to save power. The script must stay running (a loop or a presented ui view) for callbacks to arrive.
