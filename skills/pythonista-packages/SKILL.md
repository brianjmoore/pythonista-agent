---
name: pythonista-packages
description: What Python libraries are available in Pythonista 3.4 — standard library gaps on iOS, the full list of bundled third-party packages (numpy, pandas, matplotlib, Pillow, requests, bs4, flask, sympy, openpyxl, reportlab, paramiko, yaml, …), and how to add pure-Python packages. Read before importing anything outside the stdlib, or when choosing a library for data, plotting, HTTP, parsing, or file formats.
---

# Packages in Pythonista

Python **3.10** stdlib, plus a fixed set of bundled packages. There is **no pip at runtime** and no compiler: anything with C extensions that isn't bundled is unavailable. Pure-Python packages can be added by copying them into the script's folder or into "Python Modules › site-packages" (`site-packages` under the Pythonista documents tree).

Bundled versions are from Pythonista 3.4's release (2023-era); don't rely on very new APIs of these packages. Check at runtime: `import numpy; print(numpy.__version__)`.

## Standard library caveats

- `subprocess`, `multiprocessing`: import OK, spawning raises `PermissionError`. Use `threading` / `concurrent.futures.ThreadPoolExecutor` (not ProcessPoolExecutor).
- `readline`, `curses`, `tkinter`: unavailable. `turtle`: partial port.
- `sqlite3`, `json`, `csv`, `zipfile`, `urllib`, `http.server`, `socket`, `ssl`, `threading`, `asyncio`, `wave`, `ctypes` work.
- `webbrowser.open(url)` opens URLs (in-app browser for http(s), other apps for custom schemes); not available in extensions.

## Bundled third-party packages (import name)

| Area | Packages |
|---|---|
| Numeric / data | `numpy`, `pandas`, `sympy`, `mpmath`, `simpy` |
| Plotting / images | `matplotlib`, `PIL` (Pillow), `qrcode`, `images2gif` |
| HTTP / web | `requests`, `urllib3`, `httplib2`, `certifi`, `idna`, `bottle`, `flask`, `werkzeug`, `itsdangerous`, `jinja2`, `markupsafe`, `oauthlib`, `oauth2` |
| HTML / XML / markup | `bs4` (BeautifulSoup), `soupsieve`, `html5lib`, `html2text`, `cssselect`, `feedparser`, `xmltodict`, `markdown`, `markdown2`, `sgmllib`, `webencodings`, `docutils`, `pygments` |
| Config / serialization | `yaml` (PyYAML), `toml`, `tomli`, `iniconfig`, `jmespath`, `pyasn1` |
| Dates | `dateutil`, `arrow`, `pytz`, `isodate`, `parsedatetime`, `jdcal` |
| Text | `nltk`, `markovify`, `emoji`, `unidecode`, `text_unidecode`, `charset_normalizer`, `pyparsing` |
| File formats | `openpyxl` (xlsx), `PyPDF2`, `reportlab` (PDF generation), `et_xmlfile` |
| Crypto / networking | `rsa`, `ecdsa`, `Crypto` (pycrypto), `paramiko` (SSH/SFTP), `thrift` |
| API clients | `dropbox`, `evernote`, `s3transfer` |
| Audio | `midiutil`, `wavebender` |
| Dev tools | `pytest`, `pyflakes`, `pycodestyle`, `pep8`, `mccabe`, `yapf`, `jedi`, `pycparser`, `faker` |
| Misc / support | `attrs`/`attr`, `six`, `click`, `sqlalchemy`, `cachetools`, `decorator`, `wrapt`, `zipp`, `appdirs`, `platformdirs`, `pluggy`, `py`, `stone`, `cycler`, `libmodernize` |

Pythonista 3.4 also added `openai` and other packages beyond this list — verify with `import` before relying on anything not listed above.

**Not available** (C extensions, not bundled): scipy, scikit-learn, opencv, lxml, torch/tensorflow, cryptography (use `Crypto`/`rsa`), aiohttp, pydantic v2. Don't generate code that needs them; pick an alternative above or a pure-Python approach.

## Practical notes

- **matplotlib**: `plt.show()` renders the figure into the console. Or `plt.savefig('chart.png')` then `console.quicklook('chart.png')` / display via `ui.ImageView`. Close figures (`plt.close()`) in loops to save memory.
- **PIL**: `img.show()` displays in the console. Convert to `ui.Image` via PNG bytes (see `pythonista-ui/reference/drawing.md`).
- **requests**: blocking — never call from a `ui` callback without `@ui.in_background`. Use `timeout=`.
- **flask/bottle** local server: run it on a background thread and point a `ui.WebView` at `http://127.0.0.1:PORT`; the app must stay in the foreground.
- **pandas** is memory-hungry: avoid in Shortcuts background runs and the keyboard.
- **sqlite3**: store DB files under the script's folder or `~/Documents`.
- Secrets: never hard-code; use `keychain` (pythonista-io).
