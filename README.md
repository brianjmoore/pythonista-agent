# Pythonista Coding Agent

An interactive, multi-provider AI coding assistant that runs directly inside **Pythonista 3.4** on iOS/iPadOS. It can inspect and edit files in a sandboxed workspace, execute Python scripts and ad-hoc snippets inside the live Pythonista interpreter, and consult a built-in library of Pythonista-specific reference skills on demand.

## Features

- **Multi-provider support** — Switch seamlessly between **Gemini** (Interactions API), **Anthropic** (Messages API), and **OpenAI** (Responses API), with automatic retry/backoff and model fallback chains.
- **Auto-save & session resume** — Conversations automatically save after every turn (protecting against iOS backgrounding) to `~/Documents/.pythonista-agent/sessions/`, with `/save`, `/resume` (including a native Pythonista picker), and `/sessions` commands.
- **Sandboxed workspace tools** — List directories, read/write/patch files (auto-reloading the open file in Pythonista's editor), run workspace scripts, and execute temporary Python snippets in memory.
- **Progressive-disclosure Pythonista skills** — Includes 9 reference skills (`pythonista-core`, `pythonista-ui`, `pythonista-scene`, `pythonista-io`, `pythonista-media`, `pythonista-sensors`, `pythonista-automation`, `pythonista-objc`, `pythonista-packages`) loaded on demand so the model knows iOS/Pythonista APIs and constraints without bloating the prompt.
- **Keychain-backed secrets** — API keys are stored securely in Pythonista's `keychain` (with environment variable fallbacks).
- **One-tap launching** — Includes `launch_agent.py` for launching directly into the agent repo, a standalone project, or any folder via Pythonista's `pythonista3://` URL scheme or Apple Shortcuts.

## Repository Layout

| File / Folder | Purpose |
| --- | --- |
| `main.py` | Interactive REPL, slash commands, tool-execution loop, and editor integration. |
| `api.py` | `AgentSession` and HTTP clients for Gemini, Anthropic, and OpenAI with retries and model fallback. |
| `sessions.py` | Atomic session persistence, search, listing, and deletion (`~/Documents/.pythonista-agent/sessions/`). |
| `tools.py` | Workspace sandboxing (`safe_path`) and tool implementations (`list_directory`, `read_local_file`, `write_local_file`, `patch_local_file`, `run_python_script`, `run_python_code`). |
| `skills_loader.py` | Progressive-disclosure loader for Markdown reference skills. |
| `skills/` | Built-in Pythonista reference skill library. |
| `launch_agent.py` | Thin launcher script for choosing a target workspace (self-edit, standalone project, or custom path) — ideal for `pythonista3://` URLs. |
| `fetch_models.py` | Standalone utility to inspect configured fallback chains and query live models from each provider's API. |

## Setup

### 1. Place the Repository
Clone or copy this repository into Pythonista (e.g., `~/Documents/pythonista-agent`) or an external folder accessible to Pythonista (such as a Working Copy repository).

### 2. Configure API Keys
Start the agent and save a key for any provider using `/key`:

```text
/key gemini
/key anthropic
/key openai
```

In Pythonista, omitting the key argument opens a secure `console.password_alert` prompt and stores the key in Pythonista's `keychain` under `(provider, "api_key")`. You can also pass it inline (`/key openai sk-...`) or set environment variables (`GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`).

## Running the Agent

Run `main.py` directly in Pythonista to start the interactive console session.

### Slash Commands

| Command | Description |
| --- | --- |
| `/self [back]` | Enter **Self-Edit mode** (switches workspace to the agent repo itself; aliases: `/agent`, `/self-edit`). Pass `back` to return to your previous workspace. Also available in the UI workspace picker, `•••` menu, and `Cmd+Shift+E`. |
| `/dir [path \| --pick \| --mkdir <path>]` | Show or change the active workspace directory (aliases: `/cd`, `/pwd`, `/workspace`; supports `@self`). `--pick` opens a native Pythonista folder picker. |
| `/save [name]` | Explicitly save (and optionally name/rename) the current session. Sessions also auto-save after every turn. |
| `/resume [last \| # \| name \| id]` | Resume a saved session and restore its provider, model, history, and workspace. With no argument, opens a native Pythonista picker (alias: `/load`). |
| `/sessions [delete <# \| name \| id>]` | List saved sessions (most recent first) or delete a saved session. |
| `/provider <gemini\|anthropic\|openai> [model]` | Switch AI provider (starts a fresh session). |
| `/model <model_name\|auto>` | Pin a specific model or revert to `auto` fallback. Supports `provider:model` syntax. |
| `/models [live\|gemini\|anthropic\|openai]` | List configured default fallback chains, or query live API models. |
| `/key <gemini\|anthropic\|openai> [api_key]` | Save an API key to Pythonista's keychain. |
| `/clear` | Save the current session (if non-empty) and start a fresh conversation. |
| `/help` | Show available commands and active provider/workspace. |
| `quit` / `exit` | Save and exit the agent. |

---

## Using `launch_agent.py` with the `pythonista3://` URL Scheme

`launch_agent.py` is a thin entry point designed to launch the agent into a specific workspace with a single tap from **Apple Shortcuts**, **Home Screen bookmarks**, **launcher widgets**, or other iOS apps.

### Step 1: Place `launch_agent.py` in Pythonista's Script Library

Pythonista's `pythonista3://` URL scheme resolves script paths relative to Pythonista's **local** `~/Documents` folder (or **iCloud Drive** when `root=icloud` is specified).

- **If your repo lives in an external folder** (e.g. Working Copy's File Provider Storage):
  1. Copy `launch_agent.py` into `~/Documents/launch_agent.py` (Pythonista's "This iPhone/iPad" root) or into Pythonista's iCloud Drive root.
  2. Open `launch_agent.py` and verify that `AGENT_DIR` points to the full path of your `pythonista-agent` repository, and `PROJECTS_ROOT` points to where you want standalone projects stored (defaults to `~/Documents/Projects`).
- **If your repo already lives inside `~/Documents/pythonista-agent/`**:
  - Update `AGENT_DIR` in `launch_agent.py` to `os.path.expanduser('~/Documents/pythonista-agent')` (or `os.path.dirname(os.path.abspath(__file__))`), and use `pythonista-agent/launch_agent.py` as the script path in the URLs below.

### Step 2: URL Scheme Syntax

```text
pythonista3://<script_path>?action=run&argv=<arg1>&argv=<arg2>
```

Key rules for Pythonista URLs:
- **`action=run` is required** to execute the script. Without it, Pythonista only opens `launch_agent.py` in the editor.
- **`argv=...`** populates `sys.argv[1:]`. Repeat `&argv=...` for each additional argument (this is safer than `args=...` because it does not split on spaces).
- **URL-encode special characters** in arguments (for example, spaces as `%20`).
- **iCloud Drive scripts**: If `launch_agent.py` is stored in Pythonista's iCloud Drive folder instead of local `~/Documents`, add `&root=icloud` to the query string (e.g. `pythonista3://launch_agent.py?action=run&root=icloud&argv=self`).

### Supported Modes & URL Examples

Assuming `launch_agent.py` is at `~/Documents/launch_agent.py`:

| Goal | `sys.argv` | URL |
| --- | --- | --- |
| **Interactive mode picker** (Resume Last, Resume Session, Edit Agent, or Standalone Project) | *(none)* | `pythonista3://launch_agent.py?action=run` |
| **Resume the most recent session immediately** (`last` or `resume`, `last`) | `['last']` | `pythonista3://launch_agent.py?action=run&argv=last` |
| **Open the saved session picker** (`resume` or `continue`) | `['resume']` | `pythonista3://launch_agent.py?action=run&argv=resume` |
| **Resume a specific named session** | `['resume', 'my-session']` | `pythonista3://launch_agent.py?action=run&argv=resume&argv=my-session` |
| **Edit the agent repo itself** (`self`, `agent`, or `edit`) | `['self']` | `pythonista3://launch_agent.py?action=run&argv=self` |
| **Pick or create a standalone project** (`project`, `new`, or `standalone`) | `['project']` | `pythonista3://launch_agent.py?action=run&argv=project` |
| **Open or create a named project** in `~/Documents/Projects/<name>` | `['project', 'my-app']` | `pythonista3://launch_agent.py?action=run&argv=project&argv=my-app` |
| **Open a custom directory** (created automatically if missing) | `['~/Documents/Scripts']` | `pythonista3://launch_agent.py?action=run&argv=~/Documents/Scripts` |

#### Examples with spaces or iCloud Drive

- **Project name with spaces** (`My Cool App`):
  ```text
  pythonista3://launch_agent.py?action=run&argv=project&argv=My%20Cool%20App
  ```
- **Launcher stored in iCloud Drive**:
  ```text
  pythonista3://launch_agent.py?action=run&root=icloud&argv=project
  ```

### Generating URLs Programmatically in Pythonista

You can let Pythonista's `shortcuts.pythonista_url()` helper build properly encoded URLs for you:

```python
import os, shortcuts

launcher = os.path.expanduser('~/Documents/launch_agent.py')

print(shortcuts.pythonista_url(launcher, action='run'))
print(shortcuts.pythonista_url(launcher, action='run', argv=['self']))
print(shortcuts.pythonista_url(launcher, action='run', argv=['project', 'my-app']))
```

### Adding to Apple Shortcuts / Home Screen

1. Open the iOS **Shortcuts** app and create a new shortcut.
2. Add the **Open URLs** action and paste one of the `pythonista3://...` URLs above.
3. Tap the share/info menu and choose **Add to Home Screen** (or trigger it via Siri / Back Tap / Lock Screen widget).

---

## Agent Tools

All file and execution tools are sandboxed to the active workspace root (`WORKSPACE_ROOT`):

- `list_directory(dirpath=".")` — List visible files and subdirectories.
- `read_local_file(filepath)` — Read UTF-8 text files.
- `write_local_file(filepath, content)` — Create or overwrite files (reloads open file in Pythonista's editor).
- `patch_local_file(filepath, search_text, replace_text)` — Apply an exact unique search-and-replace edit.
- `run_python_script(filepath)` — Execute a workspace Python file and capture `stdout`, `stderr`, or tracebacks.
- `run_python_code(code)` — Execute temporary Python code directly in the live Pythonista interpreter.
- `read_skill(path)` / `list_skill_files(skill=None)` — Load reference docs from `skills/` on demand.
