import os
import sys
import json
import importlib
import requests

# Ensure sibling modules in 'agent/' are importable regardless of current working directory
_AGENT_DIR = os.path.dirname(os.path.abspath(__file__))
if _AGENT_DIR not in sys.path:
    sys.path.insert(0, _AGENT_DIR)

try:
    import console
    import editor
    import dialogs
    is_pythonista = True
except ImportError:
    is_pythonista = False

import skills_loader as _skills_mod
import tools as _tools_mod
import api as _api_mod
importlib.reload(_skills_mod)
importlib.reload(_tools_mod)
importlib.reload(_api_mod)

from api import (
    AgentSession,
    PROVIDER_MODELS,
    cprint,
    fetch_provider_models,
    get_api_key,
    set_api_key,
)
from tools import (
    DOCUMENTS_ROOT,
    SKILL_LIB,
    TOOL_DISPATCH,
    format_workspace_path,
    get_workspace_root,
    set_workspace_root,
)


def print_help(session: AgentSession):
    print("Commands:")
    print("  /dir [path|--pick|--mkdir <path>]           - Show or change workspace directory")
    print("  /provider <gemini|anthropic|openai> [model] - Switch AI provider (resets session)")
    print("  /model <model_name|auto>                    - Set specific model or 'auto' fallback")
    print("  /models [live|gemini|anthropic|openai]      - List default or live API models")
    print("  /key <gemini|anthropic|openai> [api_key]    - Save API key to keychain")
    print("  /clear                                      - Reset conversation history")
    print("  /help                                       - Show this help message")
    print("  quit / exit                                 - Exit agent")
    cprint(
        f"\nActive: {session.active_model_label} | Workspace: {format_workspace_path()}\n",
        0.4, 0.8, 1.0,
    )


def print_models(session: AgentSession, arg: str = None):
    if arg:
        arg = arg.lower()
        targets = list(PROVIDER_MODELS.keys()) if arg in ("live", "all", "--live") else [arg]
        for prov in targets:
            if prov not in PROVIDER_MODELS:
                cprint(f"Unknown provider '{prov}'. Choose from: {', '.join(PROVIDER_MODELS)}", 1.0, 0.3, 0.3)
                continue
            try:
                live = fetch_provider_models(prov)
                print(f"\nLive {prov} models ({len(live)}):")
                print("  " + ", ".join(live[:25]) + (" ..." if len(live) > 25 else ""))
            except Exception as e:
                cprint(f"\n[{prov} live fetch failed]: {e}", 1.0, 0.5, 0.0)
        cprint(f"\nActive: {session.active_model_label}\n", 0.4, 0.8, 1.0)
        return

    print("\nConfigured Providers & Default Fallback Chains (use '/models live' to query APIs):")
    for prov, models in PROVIDER_MODELS.items():
        marker = "*" if prov == session.provider else " "
        has_key = bool(get_api_key(prov, required=False))
        key_status = "key set" if has_key else "no key"
        print(f" {marker} {prov} ({key_status}): {', '.join(models)}")
    cprint(f"\nActive: {session.active_model_label}\n", 0.4, 0.8, 1.0)


def ensure_provider_key(provider: str) -> bool:
    """Checks if an API key exists for `provider`; prompts the user to enter one if missing."""
    if get_api_key(provider, required=False):
        return True

    cprint(f"[No API key found for '{provider}']", 1.0, 0.6, 0.0)
    try:
        if is_pythonista and hasattr(console, "password_alert"):
            key = console.password_alert(f"{provider.capitalize()} API Key", f"Enter your {provider} API key:")
        else:
            key = input(f"Enter API key for {provider} (or press Enter to cancel): ").strip()
    except (KeyboardInterrupt, Exception):
        key = ""

    if key and key.strip():
        set_api_key(provider, key.strip())
        cprint(f"[Saved API key for '{provider}' in keychain]\n", 0.0, 0.8, 0.2)
        return True

    cprint(f"[Skipped — set a key anytime with '/key {provider} <YOUR_KEY>']\n", 1.0, 0.5, 0.0)
    return False


def _list_available_dirs(base_dir: str, max_depth: int = 2) -> list:
    """Returns a sorted list of relative directory paths under `base_dir` up to `max_depth`."""
    results = ["."]
    base_dir = os.path.realpath(base_dir)
    for root, dirs, _ in os.walk(base_dir):
        # Skip hidden directories and __pycache__
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "__pycache__")
        rel_root = os.path.relpath(root, base_dir)
        depth = 0 if rel_root == "." else rel_root.count(os.sep) + 1
        if depth >= max_depth:
            dirs[:] = []
            continue
        for d in dirs:
            rel_path = d if rel_root == "." else os.path.join(rel_root, d)
            results.append(rel_path)
    return results


def handle_dir_command(arg_str: str):
    """Handles `/dir` to view, pick, create, or switch the workspace root directory."""
    arg_str = (arg_str or "").strip()
    current_ws = get_workspace_root()

    # No arguments: display current workspace + subdirectories, and offer picker in Pythonista
    if not arg_str:
        cprint(f"\nCurrent workspace: {format_workspace_path(current_ws)}", 0.4, 0.8, 1.0)
        print(f"  Full path: {current_ws}")
        try:
            subdirs = sorted(
                d for d in os.listdir(current_ws)
                if os.path.isdir(os.path.join(current_ws, d)) and not d.startswith(".")
            )
        except OSError:
            subdirs = []
        if subdirs:
            print("  Subdirectories: " + ", ".join(f"{d}/" for d in subdirs[:25]))
        print("  Usage: /dir <path> | /dir .. | /dir ~ | /dir --pick | /dir --mkdir <path>\n")
        return

    # Interactive directory picker in Pythonista
    if arg_str in ("--pick", "-p", "pick"):
        if not is_pythonista:
            cprint("[Interactive picker requires Pythonista; pass a path instead: /dir <path>]\n", 1.0, 0.6, 0.0)
            return
        rel_dirs = _list_available_dirs(DOCUMENTS_ROOT, max_depth=3)
        items = [
            f"~/Documents ({'current' if current_ws == DOCUMENTS_ROOT else 'root'})"
            if d == "."
            else f"~/Documents/{d}"
            for d in rel_dirs
        ]
        if current_ws != DOCUMENTS_ROOT:
            parent_rel = os.path.relpath(os.path.dirname(current_ws), DOCUMENTS_ROOT)
            items.insert(0, ".. (Parent directory)")
        choice = dialogs.list_dialog("Select Workspace Directory", items)
        if not choice:
            cprint("[Cancelled — workspace unchanged]\n", 1.0, 0.6, 0.0)
            return
        if choice.startswith(".."):
            target_arg = ".."
        elif choice.startswith("~/Documents ("):
            target_arg = "~/Documents"
        else:
            target_arg = choice
        try:
            new_ws = set_workspace_root(target_arg)
            cprint(f"[Workspace set to: {format_workspace_path(new_ws)}]\n", 0.0, 0.8, 0.2)
        except Exception as e:
            cprint(f"[Error changing directory]: {e}\n", 1.0, 0.3, 0.3)
        return

    # Create directory and switch to it
    if arg_str.startswith(("--mkdir ", "-m ", "mkdir ")):
        _, _, new_dir_arg = arg_str.partition(" ")
        new_dir_arg = new_dir_arg.strip().strip("\"'")
        if not new_dir_arg:
            cprint("Usage: /dir --mkdir <new_folder_path>\n", 1.0, 0.6, 0.0)
            return
        target_path = (
            os.path.join(DOCUMENTS_ROOT, new_dir_arg[len("~/Documents/"):])
            if new_dir_arg.startswith("~/Documents/")
            else os.path.expanduser(new_dir_arg)
            if new_dir_arg.startswith("~")
            else os.path.join(current_ws, new_dir_arg)
        )
        try:
            os.makedirs(target_path, exist_ok=True)
            new_ws = set_workspace_root(target_path)
            cprint(f"[Created & switched workspace to: {format_workspace_path(new_ws)}]\n", 0.0, 0.8, 0.2)
        except Exception as e:
            cprint(f"[Error creating directory]: {e}\n", 1.0, 0.3, 0.3)
        return

    # Standard path switch (supports quotes, '..', '~', relative or absolute paths)
    cleaned_arg = arg_str.strip("\"'")
    try:
        new_ws = set_workspace_root(cleaned_arg)
        cprint(f"[Workspace set to: {format_workspace_path(new_ws)}]\n", 0.0, 0.8, 0.2)
    except Exception as e:
        cprint(f"[Error changing directory]: {e}\n", 1.0, 0.3, 0.3)


def handle_slash_command(cmd: str, session: AgentSession) -> bool:
    """Handles slash commands. Returns True if the input was handled as a command."""
    parts = cmd.strip().split()
    if not parts or not parts[0].startswith("/"):
        return False

    verb = parts[0].lower()

    if verb in ("/dir", "/cd", "/pwd", "/workspace"):
        _, _, raw_arg = cmd.strip().partition(" ")
        if verb == "/pwd" and not raw_arg.strip():
            handle_dir_command("")
        else:
            handle_dir_command(raw_arg)
        return True

    if verb == "/clear":
        session.reset()
        cprint("[Session reset — starting fresh conversation]\n", 0.5, 0.5, 0.5)
        return True

    if verb == "/help":
        print_help(session)
        return True

    if verb == "/models":
        print_models(session, parts[1] if len(parts) >= 2 else None)
        return True

    if verb == "/provider":
        if len(parts) < 2:
            cprint(
                f"Usage: /provider <{'|'.join(PROVIDER_MODELS)}> [model_name]\n"
                f"Current: {session.active_model_label}\n",
                1.0, 0.6, 0.0,
            )
            return True
        target_provider = parts[1].lower()
        target_model = parts[2] if len(parts) >= 3 else None
        if target_provider not in PROVIDER_MODELS:
            cprint(
                f"Unknown provider '{target_provider}'. Choose from: {', '.join(PROVIDER_MODELS)}\n",
                1.0, 0.3, 0.3,
            )
            return True
        session.set_provider(target_provider, target_model)
        cprint(f"[Switched to {session.active_model_label} — session reset]\n", 0.4, 0.8, 1.0)
        ensure_provider_key(target_provider)
        return True

    if verb == "/model":
        if len(parts) < 2:
            cprint(
                f"Usage: /model <model_name|auto>\n"
                f"Current: {session.active_model_label}\n"
                f"Defaults for {session.provider}: {', '.join(PROVIDER_MODELS[session.provider])}\n",
                1.0, 0.6, 0.0,
            )
            return True
        arg = parts[1].strip()
        if arg.lower() in ("auto", "default"):
            session.set_model(None)
        elif ":" in arg and arg.split(":", 1)[0].lower() in PROVIDER_MODELS:
            prov, mod = arg.split(":", 1)
            session.set_provider(prov.lower(), mod or None)
            ensure_provider_key(prov.lower())
        else:
            session.set_model(arg)
        cprint(f"[Active model: {session.active_model_label}]\n", 0.4, 0.8, 1.0)
        return True

    if verb == "/key":
        if len(parts) < 2:
            cprint(f"Usage: /key <{'|'.join(PROVIDER_MODELS)}> [api_key]\n", 1.0, 0.6, 0.0)
            return True
        target_provider = parts[1].lower()
        if target_provider not in PROVIDER_MODELS:
            cprint(
                f"Unknown provider '{target_provider}'. Choose from: {', '.join(PROVIDER_MODELS)}\n",
                1.0, 0.3, 0.3,
            )
            return True
        if len(parts) >= 3:
            raw_key = parts[2].strip()
        else:
            try:
                if is_pythonista and hasattr(console, "password_alert"):
                    raw_key = console.password_alert(
                        f"{target_provider.capitalize()} API Key",
                        f"Enter your {target_provider} API key:",
                    )
                else:
                    raw_key = input(f"Enter API key for {target_provider}: ").strip()
            except (KeyboardInterrupt, Exception):
                raw_key = ""
        if raw_key:
            set_api_key(target_provider, raw_key)
            cprint(f"[Saved API key for '{target_provider}' in keychain]\n", 0.0, 0.8, 0.2)
        else:
            cprint("[Cancelled — API key not changed]\n", 1.0, 0.6, 0.0)
        return True

    cprint(f"Unknown command '{verb}'. Type '/help' for available commands.\n", 1.0, 0.6, 0.0)
    return True


def _get_active_editor_file(ws_root: str) -> str:
    """Returns the open editor file path relative to `ws_root` if inside the workspace, or notes if outside."""
    if not (is_pythonista and editor.get_path()):
        return "None"
    ed_path = os.path.realpath(editor.get_path())
    ws_real = os.path.realpath(ws_root)
    try:
        if os.path.commonpath([ws_real, ed_path]) == ws_real:
            return os.path.relpath(ed_path, ws_real)
    except ValueError:
        pass
    return f"None (open file '{os.path.basename(ed_path)}' is outside current workspace)"


def run_agent(default_provider: str = "gemini", default_model: str = None, initial_dir: str = None):
    MAX_TOOL_STEPS = 20
    session = AgentSession(provider=default_provider, model=default_model)

    # Allow setting initial workspace via parameter or command-line argument
    startup_dir = initial_dir or (sys.argv[1] if len(sys.argv) > 1 else None)
    if startup_dir:
        try:
            set_workspace_root(startup_dir)
        except Exception as e:
            cprint(f"[Warning: Could not set initial workspace '{startup_dir}': {e}]", 1.0, 0.6, 0.0)
    else:
        try:
            os.chdir(get_workspace_root())
        except OSError:
            pass

    if is_pythonista:
        console.set_font("Menlo", 14)

    print("=== Pythonista Coding Agent (Gemini / Anthropic / OpenAI) ===")
    print_help(session)

    while True:
        turn_snapshot = session.snapshot()
        try:
            ws_root = get_workspace_root()
            ws_label = format_workspace_path(ws_root)
            if is_pythonista:
                console.set_color(0.2, 0.6, 1.0)
            user_input = input(f"You ({session.provider} @ {ws_label}): ")
            if is_pythonista:
                console.set_color()

            cmd = user_input.strip()
            if cmd.lower() in ["quit", "exit"]:
                print("Goodbye!")
                break
            if not cmd:
                continue
            if cmd.startswith("/"):
                handle_slash_command(cmd, session)
                continue

            if not ensure_provider_key(session.provider):
                continue

            ws_root = get_workspace_root()
            active_file = _get_active_editor_file(ws_root)
            base_sys_prompt = (
                "You are an expert Python assistant running inside the Pythonista iOS app. "
                f"Current workspace root: '{ws_root}' ({format_workspace_path(ws_root)}). "
                f"Currently open file in editor: '{active_file}'. "
                "All file and script tools operate relative to the current workspace root and block access outside it. "
                "Prefer `patch_local_file` for small edits to existing files, `run_python_script` to run workspace files, and `run_python_code` to run arbitrary temporary Python snippets. "
                "Because you can execute code via `run_python_code` directly inside the live Pythonista interpreter, the skills' advice to verify APIs with `dir()` and `help()` is meant literally—run a quick inspection snippet whenever unsure."
            )
            sys_prompt = base_sys_prompt + "\n\n" + SKILL_LIB.system_prompt()

            response = session.send_user_message(user_input, sys_prompt)

            for step_idx in range(MAX_TOOL_STEPS):
                text = (response.get("text") or "").strip()
                tool_calls = response.get("tool_calls") or []

                if not text and not tool_calls:
                    cprint("\n[Warning]: Model returned an empty response.\n", 1.0, 0.6, 0.0)
                    break

                if text:
                    cprint(f"\nAgent: {text}\n", 0.0, 0.8, 0.2)

                if not tool_calls:
                    break

                tool_results = []
                for tc in tool_calls:
                    call_id = tc.get("id")
                    fname = tc.get("name")
                    fargs = tc.get("arguments") or {}
                    if isinstance(fargs, str):
                        fargs = json.loads(fargs)

                    cprint(f"  -> [Tool: {fname}({json.dumps(fargs)})]", 0.5, 0.5, 0.5)

                    is_err = False
                    try:
                        if fname in SKILL_LIB.tool_names:
                            result = SKILL_LIB.handle_tool(fname, fargs)
                            if isinstance(result, str) and result.startswith("Error:"):
                                is_err = True
                        elif fname not in TOOL_DISPATCH:
                            result = {"status": "error", "message": f"Unknown tool: {fname}"}
                            is_err = True
                        else:
                            result = TOOL_DISPATCH[fname](**fargs)
                            if isinstance(result, dict) and result.get("status") == "error":
                                is_err = True
                    except Exception as tool_err:
                        result = {"status": "error", "message": str(tool_err)}
                        is_err = True

                    tool_results.append({
                        "call_id": call_id,
                        "name": fname,
                        "is_error": is_err,
                        "result": result,
                    })

                response = session.send_tool_results(tool_results, sys_prompt)
            else:
                cprint("\n[Stopped: Reached maximum tool call depth for a single turn.]\n", 1.0, 0.5, 0.0)

        except KeyboardInterrupt:
            print("\nGoodbye!")
            break
        except requests.exceptions.RequestException as e:
            cprint(f"\n[Network Error]: {e}\n", 1.0, 0.3, 0.3)
            session.restore(turn_snapshot)
        except Exception as e:
            cprint(f"\n[Error]: {e}\n", 1.0, 0.3, 0.3)
            session.restore(turn_snapshot)


if __name__ == "__main__":
    run_agent()
