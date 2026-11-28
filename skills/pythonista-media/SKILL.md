---
name: pythonista-media
description: Photos, camera, audio and speech in Pythonista — photo library access via photos.Asset/AssetCollection (fetch, pick, save, edit, delete, albums), camera capture, sound effects/music playback/microphone recording (sound), text-to-speech and speech recognition (speech). Read when a script touches images from the library, takes a photo, plays or records audio, or speaks/transcribes.
---

# Photos, audio, speech

All of these trigger an iOS permission prompt on first use. If denied, photo functions behave as if the library were empty.

## photos (Asset-based API)

```python
import photos
assets = photos.get_assets(media_type='image')     # 'image' | 'video'; oldest first
img = assets[-1].get_image()                        # newest → PIL.Image
picked = photos.pick_asset(title='Choose', multi=True)   # grid picker; None if cancelled
shot = photos.capture_image(camera='rear')          # camera UI → PIL.Image or None ('front' for selfie)
img.save('out.jpg', quality=90); photos.create_image_asset('out.jpg')   # save to library
```

Functions: `get_assets(media_type='image', include_hidden=False)`, `get_asset_with_local_id(id)`, `get_albums()`, `get_smart_albums()`, `get_moments()`, `get_favorites_album()`, `get_recently_added_album()`, `get_selfies_album()`, `get_screenshots_album()`, `create_album(title)`, `create_image_asset(path)` (JPEG/PNG/GIF), `pick_asset(assets=None, title='', multi=False)` (default: Recently Added), `capture_image(camera='rear')`, `batch_delete(assets)`, `batch_revert(assets)`.

`Asset`:
- Data: `get_image(original=False)` → PIL; `get_image_data(original=False)` → BytesIO with `.uti` (cheapest way to save the original file); `get_ui_image(size=None, crop=False)` → ui.Image (pass `size=(w, h)` for thumbnails).
- Metadata: `local_id, media_type, media_subtypes, pixel_width, pixel_height, creation_date, modification_date, duration, location ({'latitude','longitude',...}), favorite, hidden`.
- Permissions: `can_edit_content, can_edit_properties, can_delete`.
- Mutations (each shows a system confirm dialog): `edit_content(jpeg_path)` (JPEG only), `revert()`, `delete()`. Use `batch_delete`/`batch_revert` for many at once (one dialog).

`AssetCollection`: `assets` (list snapshot — modifying it does nothing), `title`, `type` ('album'|'smart_album'|'moment'), `subtype`, `start_date`, `end_date`, `local_id`, `add_assets(list)`, `remove_assets(list)`, `delete()`, flags `can_add_assets, can_remove_assets, can_delete, can_rename`.

Do NOT use deprecated `photos.pick_image`, `get_image(index)`, `save_image`, `get_count`, `get_thumbnail`, `get_metadata`.

Camera is unavailable in app extensions. Silent/background capture isn't supported without `objc_util`.

Large images: phone photos are 12–48 MP. Downscale before heavy PIL/numpy work: `img.thumbnail((2048, 2048))`.

## sound

```python
import sound
fx = sound.play_effect('arcade:Laser_1', volume=0.8, pitch=1.0, pan=0.0, looping=False)  # async → Effect or None
fx.stop()
p = sound.Player('song.m4a'); p.number_of_loops = 0; p.finished_handler = lambda: print('done'); p.play()
```

- Functions: `play_effect(name_or_path, volume, pitch=1.0, pan=0.0, looping=False)`, `stop_effect(effect)`, `stop_all_effects()`, `set_volume(v)` (default for new effects, 0.5), `set_honors_silent_switch(flag)` (default True — set False to be audible on mute).
- `Effect`: `stop()`, `volume, pitch, pan, looping, position (x, y, z)`.
- `Player(path)`: `play(), pause(), stop()`, `current_time, duration, playing, number_of_loops (-1 = forever), pan, finished_handler`.
- `Recorder(path)` — `.m4a` (AAC, small) or `.wav` (PCM, for `wave`/numpy): `record(duration=None)`, `pause()`, `stop()`, `recording, current_time, meters` (`{'average': (L, R), 'peak': (L, R)}` in dB; enables metering).
- `MIDIPlayer(path, sound_bank_path=None)` (.sf2 bank): `play(), stop(), current_time, duration, rate`.

Effect names (e.g. `'arcade:Laser_1'`) come from the editor's asset picker. Don't invent names — if unsure an asset exists, play a file path instead, or generate a WAV with the `wave` module / bundled `wavebender`.

Keep a reference to `Player`/`Recorder` objects (module-level or on `self`) or playback can stop when garbage-collected.

## speech

- `speech.say(text, language=None, rate=0.5)` — async; language like `'en-US'`; rate 0.0–1.0.
- `speech.is_speaking()`, `speech.stop()`, `speech.get_synthesis_languages()`.
- `speech.recognize(file_path, language=None)` → list of `(text, segments)` ordered by confidence; best = `result[0][0]`. Audio ≤ ~1 min. Raises `RuntimeError` on failure, `ValueError` for bad language, `IOError` for unreadable file. `get_recognition_languages()`.

```python
import sound, speech, dialogs
rec = sound.Recorder('q.m4a'); rec.record()
dialogs.alert('Recording…', '', 'Stop', hide_cancel_button=True)
rec.stop()
print(speech.recognize('q.m4a')[0][0])
```

To wait for TTS to finish: `while speech.is_speaking(): time.sleep(0.1)`.
