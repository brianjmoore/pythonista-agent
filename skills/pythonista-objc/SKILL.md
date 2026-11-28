---
name: pythonista-objc
description: Calling native iOS Objective-C APIs from Pythonista via objc_util — ObjCClass/ObjCInstance proxies, selector naming, ns() conversions, main-thread dispatch, blocks, creating delegate classes, bridging to ui views. Read ONLY when no built-in Pythonista module covers the need (e.g. screen brightness, haptics, flashlight, UIKit tweaks); it is easy to crash the app.
---

# objc_util — Objective-C bridge

**Last resort.** Wrong argument types crash Pythonista outright (no traceback). Check whether `ui`, `photos`, `sound`, `location`, etc. already do the job first.

## Calling methods

```python
from objc_util import *
UIScreen = ObjCClass('UIScreen')
UIScreen.mainScreen().setBrightness_(0.6)          # [[UIScreen mainScreen] setBrightness:0.6]
```

- Selector → Python name: replace every `:` with `_` (trailing underscore included): `doFoo:withBar:` → `doFoo_withBar_(a, b)`.
- Keyword form often works: `UIColor.colorWithRed_green_blue_alpha_(1, 0, 0, 1)` ≈ `UIColor.colorWithRed(1.0, green=0.0, blue=0.0, alpha=1.0)`. Fall back to the underscore form if ambiguous.
- Returned objects are `ObjCInstance`s; chain freely. `print(obj)` calls `description`. NSArray/NSDictionary/NSSet instances support iteration, `len`, and `[]`.
- Python str/int/float/list/dict/set/bytearray convert automatically when passed as object args; explicit: `ns(obj)`, `nsurl('https://…' or '/path')`.
- Back to Python: `str(nsstring)`, `nsdata_to_bytes(nsdata)`, `uiimage_to_png(uiimage)`; NSNumber → `.intValue()` / `.doubleValue()` / `.boolValue()`.
- Structs available: `CGPoint, CGSize, CGRect, CGVector, CGAffineTransform, UIEdgeInsets, NSRange`. Also pre-wrapped: `NSString, NSArray, NSMutableArray, NSDictionary, NSMutableDictionary, NSSet, NSData, NSNumber, NSURL, NSObject`, and `UIApplication`.
- C functions: use `ctypes` (`c.SomeFunction`, set `.restype` / `.argtypes` first). `load_framework('SceneKit')` for frameworks not loaded by default.
- `sel('name:')` makes a selector; `with autoreleasepool(): …` for tight loops creating many objects.

## Threading

UIKit must run on the main thread: decorate with `@on_main_thread` (or `on_main_thread(f)(args)`). Don't call it from code that's already blocking the main thread waiting on the result.

## ui ↔ UIKit

- `ObjCInstance(ui_view)` wraps the underlying `UIView` of any `ui` view; explore its hierarchy with `print(ObjCInstance(v))` and `.subviews()` before poking at it.
- Root view controller: `UIApplication.sharedApplication().keyWindow().rootViewController()`.

## Blocks (experimental)

No-arg/no-return blocks: pass a Python function directly. Otherwise:
```python
def handler(_cmd, arg_ptr):            # first hidden arg = the block itself
    obj = ObjCInstance(arg_ptr)
blk = ObjCBlock(handler, restype=None, argtypes=[c_void_p, c_void_p])
```
Keep a reference to `blk` until the callback has fired.

## New ObjC classes (delegates/subclasses)

`create_objc_class(name, superclass=NSObject, methods=[], classmethods=[], protocols=[], debug=True)`. Each method is a Python function named after the selector, with hidden params `_self, _cmd` first; object params arrive as raw pointers — wrap with `ObjCInstance(ptr)`. Pass `protocols=['UITableViewDataSource']` so types can be inferred; otherwise set `func.restype` / `func.argtypes` / `func.encoding`.

```python
def mailComposeController_didFinishWithResult_error_(_self, _cmd, ctrl, result, err):
    vc = ObjCInstance(ctrl)
    vc.dismissViewControllerAnimated_completion_(True, None)
Delegate = create_objc_class('MyMailDelegate', NSObject,
            methods=[mailComposeController_didFinishWithResult_error_],
            protocols=['MFMailComposeViewControllerDelegate'])
```

Class names must be unique per app session; with `debug=True` a fresh name is generated automatically on re-run.

## Snippets

```python
# Haptic tap
@on_main_thread
def haptic():
    g = ObjCClass('UIImpactFeedbackGenerator').alloc().initWithStyle_(1)   # 0 light, 1 medium, 2 heavy
    g.impactOccurred()

```

When an API name is uncertain, check it exists before calling: `ObjCClass('X').respondsToSelector_(sel('foo:'))` / `instancesRespondToSelector_`.
