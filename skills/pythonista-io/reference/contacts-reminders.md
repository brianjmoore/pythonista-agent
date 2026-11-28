# contacts and reminders — reference

## reminders

Functions: `get_reminders(calendar=None, completed=None)` (None = both), `get_all_calendars()`, `get_default_calendar()`, `get_calendar(calendar_id)` (None if missing), `delete_reminder(r)` → bool, `delete_calendar(c)` → bool.

- `Calendar()` (a reminder *list*): `title` (rw), `identifier` (ro), `save()`.
- `Reminder(calendar=None)`: `title, notes, url, due_date (datetime), completed (bool), completion_date, priority (0 none, 1 highest … 9 lowest), alarms (list — assign a new list to change)`, `save()`.
- `Alarm()`: `date` (datetime) for time alarms, or `location = (title, lat, lng[, radius_m])` with `proximity = 'enter' | 'leave' | 'none'`.

Nothing persists until `.save()`.

## contacts

Functions: `get_all_people()`, `find(name)` (prefix search) → list[Person], `get_person(id)`, `add_person(p)`, `remove_person(p)`, `get_all_groups()`, `get_group(id)`, `add_group(g)`, `remove_group(g)`, `save()` (persist ALL pending changes), `revert()`, `localized_label(label)`, `is_authorized()`.

`Person()` read/write: `first_name, middle_name, last_name, nickname, prefix, suffix, organization, job_title, department, note, birthday, kind, image_data, *_phonetic`, and multi-value lists `phone, email, url, address, instant_message, social_profile, related_names`. Read-only: `id, full_name, creation_date, modification_date, vcard`.

Multi-value attributes are lists of `(label, value)` (address/IM/social: `(label, dict)`), and they are **snapshots** — copy, modify, reassign:

```python
p = contacts.find('Ann')[0]
phones = p.phone
phones.append((contacts.IPHONE, '+1 555 0100'))
p.phone = phones
contacts.save()
```

Label constants: `HOME, WORK, OTHER, IPHONE, MAIN_PHONE, HOME_FAX, WORK_FAX, OTHER_FAX, PAGER, FATHER, MOTHER, PARENT, BROTHER, SISTER, CHILD, FRIEND, SPOUSE, PARTNER, ASSISTANT, MANAGER, HOMEPAGE`. Address dict keys: `STREET, CITY, STATE, ZIP, COUNTRY, COUNTRY_CODE`.

`Group()`: `name` (rw), `id` (ro, -1 until saved).
