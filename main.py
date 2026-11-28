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
import sessions as _sessions_mod
importlib.reload(_skills_mod)
importlib.reload(_tools_mod)
importlib.reload(_api_mod)
importlib.reload(_sessions_mod)

from api import (
    AgentSession,
    PROVIDER_MODELS,
    cprint,
    fetch_provider_models,
    get_api_key,
    set_api_key,
)
from sessions import (
    delete_session,
    find_session,
    format_relative_time,
    format_session_summary,
    list_sessions,
    load_session_file,
    save_session,
)
from tools import (
    AGENT_DIR,
    DOCUMENTS_ROOT,
    SKILL_LIB,
    TOOL_DISPATCH,
    describe_workspace,
    enter_self_edit_mode,
    exit_self_edit_mode,
    format_workspace_path,
    get_previous_workspace,
    get_workspace_root,
    is_self_edit_mode,
    restore_session_workspace,
    set_workspace_root,
)


def print_help(session: AgentSession):
    print("Commands:")
    print("  /self [back]                                - Switch to Self-Edit mode (agent repo) or return")
    print("  /dir [path|--pick|--mkdir <path>]           - Show or change workspace directory (supports @self)")
    print("  /save [name]                                - Save current session (auto-saves every turn)")
    print("  /resume [last|#|name|id]                    - Resume a saved session (picker if no arg)")
    print("  /sessions [delete <#|name|id>]              - List or delete saved sessions")
    print("  /provider <gemini|anthropic|openai> [model] - Switch AI provider (starts fresh session)")
    print("  /model <model_name|auto>                    - Set specific model or 'auto' fallback")
    print("  /models [live|gemini|anthropic|openai]      - List default or live API models")
    print("  /key <gemini|anthropic|openai> [api_key]    - Save API key to keychain")
    print("  /clear                                      - Start a fresh conversation")
    print("  /help                                       - Show this help message")
    print("  quit / exit                                 - Save & exit agent")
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
        in_self = is_self_edit_mode(current_ws)
        prev_ws = get_previous_workspace()
        items = []
        if in_self:
            items.append("✓ Self-Edit Agent (current)")
            if prev_ws:
                items.append(f"↩ Return to {format_workspace_path(prev_ws)}")
        else:
            items.append("🛠 Self-Edit Agent (Agent Repo)")
        if current_ws != DOCUMENTS_ROOT:
            items.append(".. (Parent directory)")
        rel_dirs = _list_available_dirs(DOCUMENTS_ROOT, max_depth=3)
        for d in rel_dirs:
            full = DOCUMENTS_ROOT if d == "." else os.path.join(DOCUMENTS_ROOT, d)
            if os.path.realpath(full) == AGENT_DIR:
                continue
            items.append(
                f"~/Documents ({'current' if current_ws == DOCUMENTS_ROOT else 'root'})"
                if d == "."
                else f"~/Documents/{d}"
            )
        choice = dialogs.list_dialog("Select Workspace Directory", items)
        if not choice:
            cprint("[Cancelled — workspace unchanged]\n", 1.0, 0.6, 0.0)
            return
        try:
            if choice.startswith("✓ Self-Edit Agent") or choice.startswith("🛠 Self-Edit Agent"):
                new_ws = enter_self_edit_mode()
            elif choice.startswith("↩ Return to "):
                new_ws = exit_self_edit_mode()
            elif choice.startswith(".."):
                new_ws = set_workspace_root("..")
            elif choice.startswith("~/Documents ("):
                new_ws = set_workspace_root("~/Documents")
            else:
                new_ws = set_workspace_root(choice)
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


def _persist_session(session: AgentSession, name: str = None, quiet: bool = True) -> bool:
    """Saves the current session to disk. Returns True on success."""
    try:
        ws_meta = describe_workspace()
        save_session(
            session,
            workspace=ws_meta["workspace"],
            workspace_label=ws_meta["workspace_label"],
            workspace_meta=ws_meta,
            name=name,
        )
        return True
    except Exception as e:
        if not quiet:
            cprint(f"[Error saving session]: {e}\n", 1.0, 0.3, 0.3)
        else:
            cprint(f"[Warning: auto-save failed: {e}]", 1.0, 0.6, 0.0)
        return False


def _print_resume_preview(session: AgentSession, max_items: int = 4):
    """Displays the last few messages from the resumed session so the user has context."""
    if not session.history:
        return
    recent = session.history[-max_items:]
    cprint("--- Recent conversation ---", 0.5, 0.5, 0.5)
    for item in recent:
        role = item.get("role", "")
        text = (item.get("text") or "").strip()
        if len(text) > 260:
            text = text[:257] + "..."
        if role == "user":
            cprint(f"You: {text}", 0.2, 0.6, 1.0)
        else:
            cprint(f"Agent: {text}", 0.0, 0.8, 0.2)
    cprint("---------------------------\n", 0.5, 0.5, 0.5)


def _apply_resumed_session(session: AgentSession, data: dict) -> bool:
    """Loads serialized session data into `session` and restores workspace if available."""
    try:
        session.load_from_dict(data)
    except Exception as e:
        cprint(f"[Error loading session]: {e}\n", 1.0, 0.3, 0.3)
        return False

    _, _, ws_warn = restore_session_workspace(data)
    ws_note = f" ({ws_warn})" if ws_warn else ""

    turns = session.turn_count
    turn_label = "1 turn" if turns == 1 else f"{turns} turns"
    when = format_relative_time(session.updated_at)
    cprint(
        f"\n[Resumed '{session.display_title}' | {session.active_model_label} | "
        f"{turn_label}, {when} | Workspace: {format_workspace_path()}{ws_note}]",
        0.4, 0.8, 1.0,
    )
    _print_resume_preview(session)
    ensure_provider_key(session.provider)
    return True


def handle_save_command(arg_str: str, session: AgentSession):
    """Handles `/save [name]` to explicitly save (and optionally rename) the current session."""
    name = (arg_str or "").strip().strip("\"'") or None
    if session.turn_count == 0 and not name:
        cprint("[Nothing to save yet — send a message first, or pass a name: /save <name>]\n", 1.0, 0.6, 0.0)
        return
    if _persist_session(session, name=name, quiet=False):
        cprint(
            f"[Saved session '{session.display_title}' (id: {session.session_id})]\n",
            0.0, 0.8, 0.2,
        )


def handle_resume_command(arg_str: str, session: AgentSession) -> bool:
    """Handles `/resume [last|#|name|id]` to restore a previously saved session."""
    query = (arg_str or "").strip().strip("\"'")
    saved = list_sessions()
    if not saved:
        cprint("[No saved sessions found]\n", 1.0, 0.6, 0.0)
        return False

    # Interactive picker when no argument (or explicit --pick) is provided
    if not query or query in ("--pick", "-p", "pick"):
        if is_pythonista:
            labels = [format_session_summary(m, index=i + 1) for i, m in enumerate(saved[:30])]
            choice = dialogs.list_dialog("Resume Session", labels)
            if not choice:
                cprint("[Cancelled — session unchanged]\n", 1.0, 0.6, 0.0)
                return False
            idx = labels.index(choice)
            data = load_session_file(saved[idx]["_filepath"])
            return _apply_resumed_session(session, data)
        else:
            print("\nSaved sessions:")
            for i, meta in enumerate(saved[:20], 1):
                print("  " + format_session_summary(meta, index=i))
            try:
                pick = input("Enter session # (or Enter to cancel): ").strip()
            except (KeyboardInterrupt, EOFError):
                pick = ""
            if not pick:
                cprint("[Cancelled — session unchanged]\n", 1.0, 0.6, 0.0)
                return False
            query = pick

    data = find_session(query)
    if not data:
        cprint(f"[No saved session matching '{query}'. Use '/sessions' to list saved sessions.]\n", 1.0, 0.6, 0.0)
        return False

    return _apply_resumed_session(session, data)


def handle_sessions_command(arg_str: str, session: AgentSession):
    """Handles `/sessions` to list saved sessions, or `/sessions delete <#|name|id>` to delete one."""
    raw = (arg_str or "").strip()
    if raw:
        sub_parts = raw.split(None, 1)
        sub = sub_parts[0].lower()
        target = sub_parts[1].strip().strip("\"'") if len(sub_parts) > 1 else ""
        if sub in ("delete", "del", "rm", "remove"):
            if not target:
                cprint("Usage: /sessions delete <#|name|id>\n", 1.0, 0.6, 0.0)
                return
            deleted = delete_session(target)
            if deleted:
                title = deleted.get("title") or deleted.get("id")
                cprint(f"[Deleted session '{title}' ({deleted.get('id')})]\n", 0.0, 0.8, 0.2)
            else:
                cprint(f"[No saved session matching '{target}']\n", 1.0, 0.6, 0.0)
            return

    saved = list_sessions()
    if not saved:
        cprint("[No saved sessions yet — sessions auto-save after each turn]\n", 0.5, 0.5, 0.5)
        return

    print(f"\nSaved sessions ({len(saved)}):")
    for i, meta in enumerate(saved[:25], 1):
        marker = "*" if meta.get("id") == session.session_id else " "
        print(f" {marker} {format_session_summary(meta, index=i)}")
    if len(saved) > 25:
        print(f"   ... and {len(saved) - 25} more")
    print("  Use '/resume <#>' or '/resume last' to resume, '/sessions delete <#>' to remove.\n")


def handle_slash_command(cmd: str, session: AgentSession) -> bool:
    """Handles slash commands. Returns True if the input was handled as a command."""
    parts = cmd.strip().split()
    if not parts or not parts[0].startswith("/"):
        return False

    verb = parts[0].lower()

    if verb in ("/self", "/agent", "/self-edit"):
        arg = parts[1].lower() if len(parts) >= 2 else ""
        if arg in ("back", "exit", "off", "return"):
            try:
                new_ws = exit_self_edit_mode()
                if session.turn_count > 0:
                    _persist_session(session, quiet=True)
                cprint(f"[Returned to workspace: {format_workspace_path(new_ws)}]\n", 0.0, 0.8, 0.2)
            except ValueError as e:
                cprint(f"[{e}]\n", 1.0, 0.6, 0.0)
        else:
            enter_self_edit_mode()
            if session.turn_count > 0:
                _persist_session(session, quiet=True)
            prev = get_previous_workspace()
            hint = f" (use '/self back' to return to {format_workspace_path(prev)})" if prev else ""
            cprint(f"[Self-Edit mode active: {format_workspace_path()}{hint}]\n", 0.0, 0.8, 0.2)
        return True

    if verb in ("/dir", "/cd", "/pwd", "/workspace"):
        _, _, raw_arg = cmd.strip().partition(" ")
        before_ws = get_workspace_root()
        if verb == "/pwd" and not raw_arg.strip():
            handle_dir_command("")
        else:
            handle_dir_command(raw_arg)
        if get_workspace_root() != before_ws and session.turn_count > 0:
            _persist_session(session, quiet=True)
        return True

    if verb == "/save":
        _, _, raw_arg = cmd.strip().partition(" ")
        handle_save_command(raw_arg, session)
        return True

    if verb in ("/resume", "/load"):
        _, _, raw_arg = cmd.strip().partition(" ")
        handle_resume_command(raw_arg, session)
        return True

    if verb == "/sessions":
        _, _, raw_arg = cmd.strip().partition(" ")
        handle_sessions_command(raw_arg, session)
        return True

    if verb == "/clear":
        if session.turn_count > 0:
            _persist_session(session, quiet=True)
        session.reset()
        cprint("[Started fresh conversation (previous session saved)]\n", 0.5, 0.5, 0.5)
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


def _parse_cli_startup(argv: list) -> tuple:
    """Parses optional startup arguments: [dir] or --resume [target]. Returns (initial_dir, resume_target)."""
    initial_dir = None
    resume_target = None
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("--resume", "-r"):
            if i + 1 < len(argv) and not argv[i + 1].startswith("-"):
                resume_target = argv[i + 1]
                i += 2
            else:
                resume_target = "--pick"
                i += 1
        elif arg.startswith("--resume="):
            resume_target = arg.split("=", 1)[1] or "--pick"
            i += 1
        elif initial_dir is None:
            initial_dir = arg
            i += 1
        else:
            i += 1
    return initial_dir, resume_target


def run_agent(
    default_provider: str = "gemini",
    default_model: str = None,
    initial_dir: str = None,
    resume: str = None,
):
    MAX_TOOL_STEPS = 20
    session = AgentSession(provider=default_provider, model=default_model)

    if initial_dir is None and resume is None:
        startup_dir, startup_resume = _parse_cli_startup(sys.argv[1:])
    else:
        startup_dir, startup_resume = initial_dir, resume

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

    if startup_resume:
        handle_resume_command(startup_resume, session)
    else:
        saved = list_sessions(limit=1)
        if saved:
            latest = saved[0]
            when = format_relative_time(latest.get("updated_at"))
            turns = latest.get("turn_count", 0)
            turn_label = "1 turn" if turns == 1 else f"{turns} turns"
            cprint(
                f"Tip: Type '/resume last' to continue '{latest.get('title')}' ({turn_label}, {when}), or '/resume' to pick.\n",
                0.5, 0.5, 0.5,
            )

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
                if session.turn_count > 0:
                    _persist_session(session, quiet=True)
                    cprint(
                        f"Saved '{session.display_title}' — resume anytime with '/resume last' or '/resume {session.session_id}'.",
                        0.5, 0.5, 0.5,
                    )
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
            self_edit_note = (
                "Self-Edit Mode is active: you are editing the Pythonista Coding Agent's own source code. "
                if is_self_edit_mode(ws_root)
                else ""
            )
            base_sys_prompt = (
                "You are an expert Python assistant running inside the Pythonista iOS app. "
                f"{self_edit_note}"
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

            # Auto-save after each completed turn so iOS backgrounding never loses progress
            if session.turn_count > 0:
                _persist_session(session, quiet=True)

        except KeyboardInterrupt:
            if session.turn_count > 0:
                _persist_session(session, quiet=True)
                cprint(
                    f"\nSaved '{session.display_title}' — resume anytime with '/resume last'.",
                    0.5, 0.5, 0.5,
                )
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
