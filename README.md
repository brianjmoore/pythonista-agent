# Pythonista Coding Agent

An interactive, multi-provider AI coding assistant that runs directly inside **Pythonista 3.4** on iOS/iPadOS. It can inspect and edit files in a sandboxed workspace, execute Python scripts and ad-hoc snippets inside the live Pythonista interpreter, and consult a built-in library of Pythonista-specific reference skills on demand.

## Features

- **Multi-provider support** — Pick any model + provider in one tap from a flat, organized catalog grouped by **typical use** (Everyday Coding, Deep Reasoning, Fast & Light, Creative & Prose), **model family** (Claude, Gemini, GPT, Open Weights), or **provider** (**Gemini**, **Anthropic**, **OpenAI**, **OpenCode Console**, **OpenRouter**), with automatic retry/backoff on transient network errors.
- **Auto-save & session resume** — Conversations automatically save after every turn (protecting against iOS backgrounding) to `~/Documents/.pythonista-agent/sessions/`, with `/save`, `/resume` (including a native Pythonista picker), and `/sessions` commands.
- **Sandboxed workspace tools** — List directories, read/write/patch files (auto-reloading the open file in Pythonista's editor), run workspace scripts, and execute temporary Python snippets in memory.
- **Progressive-disclosure Pythonista skills** — Includes 9 reference skills (`pythonista-core`, `pythonista-ui`, `pythonista-scene`, `pythonista-io`, `pythonista-media`, `pythonista-sensors`, `pythonista-automation`, `pythonista-objc`, `pythonista-packages`) loaded on demand so the model knows iOS/Pythonista APIs and constraints without bloating the prompt.
- **Keychain-backed secrets** — API keys are stored securely in Pythonista's `keychain` (with environment variable fallbacks).
- **Conversation titles and status** — After turns 2, 5, 8, and so on, the active model gets a separate, tool-free request to suggest an overall title and a one-line progress update. Long conversations are sampled across their history, keeping recent messages. The chat header and Sessions list show the result. A name you set yourself takes precedence, and a failed refresh leaves the saved conversation and its previous labels intact.
- **One-tap launching** — Includes a minimal `launch_agent.py` shim that opens the UI immediately and resumes your last session (or starts fresh if none exist).

## Repository Layout

| File / Folder | Purpose |
| --- | --- |
| `main.py` | Interactive REPL, slash commands, tool-execution loop, and editor integration. |
| `api.py` | `AgentSession`, curated `MODEL_CATALOG` (grouped by use & family), and HTTP clients for Gemini, Anthropic, OpenAI, OpenCode, and OpenRouter with transient retries. |
| `sessions.py` | Atomic session persistence, search, listing, and deletion (`~/Documents/.pythonista-agent/sessions/`). |
| `tools.py` | Workspace sandboxing (`safe_path`) and tool implementations (`list_directory`, `read_local_file`, `write_local_file`, `patch_local_file`, `run_python_script`, `run_python_code`). |
| `skills_loader.py` | Progressive-disclosure loader for Markdown reference skills. |
| `skills/` | Built-in Pythonista reference skill library. |
| `launch_agent.py` | Minimal launcher shim that reloads modules, opens the UI, and auto-resumes the last session (pass `--console` for CLI mode). |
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
/key opencode
/key openrouter
```

In Pythonista, omitting the key argument opens a secure `console.password_alert` prompt and stores the key in Pythonista's `keychain` under `(provider, "api_key")`. You can also pass it inline (`/key openai sk-...`) or set environment variables (`GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `OPENCODE_API_KEY`, `OPENROUTER_API_KEY`). (`zen` aliases `opencode`; `or` aliases `openrouter`.)

### Optional: Tavily web search

Use `/key tavily` to enter a Tavily API key in the secure prompt, or set `TAVILY_API_KEY`. This enables `web_search(query)` with any tool-capable model. Each query is sent to Tavily and uses your Tavily quota; the model receives up to five source URLs, titles, and snippets, not full pages. Try: “Search the web for the latest Python release and cite the official announcement.”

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
| `/model [# \| provider:model \| model]` | Pick a `(provider, model)` directly from a flat list (opens interactive picker if no argument). |
| `/models [use \| family \| provider \| live \| <provider>]` | List the organized model catalog by typical use, family, or provider, or query live API models. |
| `/provider <gemini\|anthropic\|openai\|opencode\|openrouter> [model]` | Switch AI provider (starts a fresh session; `zen` aliases `opencode`, `or` aliases `openrouter`). |
| `/key <gemini\|anthropic\|openai\|opencode\|openrouter\|tavily> [api_key]` | Save an API key to Pythonista's keychain. |
| `/clear` | Save the current session (if non-empty) and start a fresh conversation. |
| `/help` | Show available commands and active provider/workspace. |
| `quit` / `exit` | Save and exit the agent. |

---

## Using `launch_agent.py`

If this repository lives in an external folder (such as Working Copy's File Provider Storage), copy `launch_agent.py` into Pythonista's `~/Documents/launch_agent.py` and verify that `AGENT_DIR` points to the repository path.

Running `launch_agent.py` opens the UI immediately and auto-resumes your most recent session (restoring its workspace, including Self-Edit mode) or starts a fresh chat if no saved sessions exist. Pass `--console` in `sys.argv` to launch the console REPL (`main.py`) instead.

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

## Self-edit conversation recovery

Each self-edit turn gets its own timestamped UTF-8 JSON Lines file in **This iPhone/iPad → Agent Recovery** (`~/Documents/Agent Recovery`), outside the repository. The first record contains the prior display history and current prompt. Later records contain this turn’s replies, requested calls, dispatch markers and results. These files do not depend on the normal session saver. If a recovery write fails the turn stops rather than dispatching another tool.

After a crash or failed save, launch the agent normally. The UI and console check for a pending self-edit transcript, open the latest interrupted conversation as a separate **Recovered …** session, and wait for your next message. Clean saves and intentional stops do not create recovery sessions. If you explicitly pick a session or workspace at startup, that choice wins. Recovery does not contact a provider or replay tools.

If the agent itself won’t launch, you can still read the transcript as text in Pythonista. Repair the code with Git, then launch normally. For an older transcript without recovery markers, or to choose a different turn, run `recover_session.py` and select its number. The next prompt includes the recovered text as context; image attachments from the recovered conversation are represented to the model by label, not re-uploaded. A started call with no recorded result has an unknown outcome: inspect the workspace before asking for further edits.

Transcripts may contain sensitive prompts, source, and tool output. They remain local and are not deleted by normal session saves or session deletion. Remove old files manually when no longer needed. No source-file backups are made.
