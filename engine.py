import json
import os
import sys
import threading
import time
import requests

_AGENT_DIR = os.path.dirname(os.path.abspath(__file__))
if _AGENT_DIR not in sys.path:
    sys.path.insert(0, _AGENT_DIR)

try:
    import editor
    is_pythonista = True
except ImportError:
    is_pythonista = False

from sessions import save_session
from tools import (
    SKILL_LIB,
    TOOL_DISPATCH,
    describe_workspace,
    format_workspace_path,
    get_workspace_root,
    is_self_edit_mode,
)


def get_active_editor_file(ws_root: str = None) -> str:
    """Returns the open editor file path relative to `ws_root` if inside the workspace."""
    ws_root = ws_root or get_workspace_root()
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


def build_system_prompt(ws_root: str = None) -> str:
    ws_root = ws_root or get_workspace_root()
    active_file = get_active_editor_file(ws_root)
    self_edit_note = (
        "Self-Edit Mode is active: you are editing the Pythonista Coding Agent's own source code. "
        if is_self_edit_mode(ws_root)
        else ""
    )
    with open(os.path.join(_AGENT_DIR, "system_prompt.txt"), encoding="utf-8") as f:
        base_sys_prompt = f.read().rstrip("\n").format(
            self_edit_note=self_edit_note,
            ws_root=ws_root,
            workspace_label=format_workspace_path(ws_root),
            active_file=active_file,
        )
    return base_sys_prompt + "\n\n" + SKILL_LIB.system_prompt()


def persist_session(session, name: str = None) -> tuple:
    """Saves the current session to disk. Returns (ok: bool, error_msg: str | None)."""
    try:
        ws_meta = describe_workspace()
        save_session(
            session,
            workspace=ws_meta["workspace"],
            workspace_label=ws_meta["workspace_label"],
            workspace_meta=ws_meta,
            name=name,
        )
        return True, None
    except Exception as e:
        return False, str(e)


DEFAULT_CHECKPOINT_STEPS = 25
DUPLICATE_CALL_THRESHOLD = 3
CONSECUTIVE_ERROR_THRESHOLD = 4


class TurnCallbacks:
    """Optional callback hooks for driving a UI or CLI from `run_turn`."""

    def on_status(self, message: str):
        pass

    def on_assistant_text(self, text: str):
        pass

    def on_tool_start(self, call_id: str, name: str, args: dict):
        pass

    def on_tool_end(self, call_id: str, name: str, args: dict, result, is_error: bool, duration: float):
        pass

    def on_pause(self, reason: str, detail: str, step_count: int, next_chunk: int) -> str:
        """
        Called when the turn hits a soft checkpoint or detects a likely loop while
        the model still has pending tool calls.

        `reason` is one of: 'checkpoint', 'loop_duplicate', 'loop_errors'.
        Must return one of:
          - 'continue': continue running for another `next_chunk` steps
          - 'wrap_up':  tell the model to stop calling tools and summarize progress
          - 'stop':     cancel the turn and restore pre-turn snapshot
        """
        return "wrap_up"

    def on_warning(self, message: str):
        pass

    def on_error(self, message: str):
        pass

    def on_cancelled(self):
        pass

    def on_done(self, ok: bool):
        pass


def _is_cancelled(cancel_event: threading.Event) -> bool:
    return bool(cancel_event is not None and cancel_event.is_set())


def _tool_call_signature(name: str, args: dict) -> str:
    try:
        return f"{name}:{json.dumps(args, sort_keys=True, default=str)}"
    except Exception:
        return f"{name}:{repr(args)}"


def _parse_tool_calls(tool_calls: list, step_idx: int) -> list:
    """Normalizes provider tool_calls into a list of (call_id, name, args_dict)."""
    parsed = []
    for tc_idx, tc in enumerate(tool_calls):
        call_id = tc.get("id") or f"tool_{step_idx}_{tc_idx}_{int(time.time() * 1000)}"
        fname = tc.get("name") or "unknown"
        fargs = tc.get("arguments") or {}
        if isinstance(fargs, str):
            try:
                fargs = json.loads(fargs)
            except json.JSONDecodeError:
                fargs = {"_raw": fargs}
        if not isinstance(fargs, dict):
            fargs = {"_raw": fargs}
        parsed.append((call_id, fname, fargs))
    return parsed


def run_turn(
    session,
    user_input: str,
    callbacks: TurnCallbacks = None,
    cancel_event: threading.Event = None,
    checkpoint_steps: int = DEFAULT_CHECKPOINT_STEPS,
    max_tool_steps: int = None,
    images: list = None,
) -> bool:
    """
    Executes one complete agent turn with soft checkpoints, stuck-loop detection,
    and graceful wrap-up so responses are never dropped and tool calls are never
    left dangling in session history.

    - `checkpoint_steps`: pause and ask `callbacks.on_pause(...)` every N tool rounds
      (set to 0 or None to disable step checkpoints and rely only on loop detection
      and `cancel_event`).
    - `max_tool_steps`: deprecated alias for `checkpoint_steps` if explicitly passed.

    Safe to run on a background thread. Restores session snapshot on error or cancellation.
    Returns True if the turn completed normally, False otherwise.
    """
    cb = callbacks or TurnCallbacks()
    turn_snapshot = session.snapshot()
    ok = False

    if max_tool_steps is not None and checkpoint_steps == DEFAULT_CHECKPOINT_STEPS:
        checkpoint_steps = max_tool_steps

    chunk_size = checkpoint_steps if (checkpoint_steps and checkpoint_steps > 0) else None
    next_checkpoint = chunk_size
    step_count = 0
    call_counts = {}
    consecutive_error_rounds = 0

    try:
        journal = None
        if is_self_edit_mode():
            from recovery import Journal
            journal = Journal(session, user_input, images)
        sys_prompt = build_system_prompt()
        cb.on_status(f"Calling model ({session.active_model_label})...")

        if _is_cancelled(cancel_event):
            session.restore(turn_snapshot)
            if journal:
                journal.finish("cancelled")
            cb.on_cancelled()
            return False

        response = session.send_user_message(user_input, sys_prompt, images=images)

        while True:
            text = (response.get("text") or "").strip()
            tool_calls = response.get("tool_calls") or []

            parsed_calls = _parse_tool_calls(tool_calls, step_count)
            if journal:
                journal.record('response', text=text, calls=parsed_calls)
            if _is_cancelled(cancel_event):
                session.restore(turn_snapshot)
                if journal:
                    journal.finish("cancelled")
                cb.on_cancelled()
                return False

            if not text and not tool_calls:
                cb.on_warning("Model returned an empty response.")
                break

            if text:
                cb.on_assistant_text(text)

            if not tool_calls:
                break

            # Check stuck-loop and soft-checkpoint conditions BEFORE executing pending tools
            pause_reason = None
            pause_detail = ""

            dup_name = None
            for _, fname, fargs in parsed_calls:
                sig = _tool_call_signature(fname, fargs)
                if call_counts.get(sig, 0) + 1 >= DUPLICATE_CALL_THRESHOLD:
                    dup_name = fname
                    break

            if dup_name:
                pause_reason = "loop_duplicate"
                pause_detail = (
                    f"Possible loop: `{dup_name}` called with identical arguments "
                    f"{DUPLICATE_CALL_THRESHOLD} times."
                )
            elif consecutive_error_rounds >= CONSECUTIVE_ERROR_THRESHOLD:
                pause_reason = "loop_errors"
                pause_detail = (
                    f"Possible loop: {consecutive_error_rounds} consecutive tool rounds failed."
                )
            elif next_checkpoint is not None and step_count >= next_checkpoint:
                pause_reason = "checkpoint"
                pause_detail = f"Completed {step_count} tool rounds. More tool calls are pending."

            if pause_reason:
                next_chunk = chunk_size or DEFAULT_CHECKPOINT_STEPS
                cb.on_status(f"Paused ({step_count} steps)...")
                action = (cb.on_pause(pause_reason, pause_detail, step_count, next_chunk) or "wrap_up").strip().lower()

                if _is_cancelled(cancel_event) or action == "stop":
                    session.restore(turn_snapshot)
                    if journal:
                        journal.finish("cancelled")
                    cb.on_cancelled()
                    return False

                if action == "continue":
                    call_counts.clear()
                    consecutive_error_rounds = 0
                    if next_checkpoint is not None:
                        next_checkpoint = step_count + next_chunk
                else:
                    # Graceful wrap-up: reply to pending tool calls so session history stays valid
                    wrap_results = [
                        {
                            "call_id": cid,
                            "name": fname,
                            "is_error": True,
                            "result": {
                                "status": "stopped",
                                "message": (
                                    f"Execution paused ({pause_detail}). "
                                    "Do not call any more tools. Briefly summarize what you "
                                    "accomplished so far and what remains."
                                ),
                            },
                        }
                        for cid, fname, _ in parsed_calls
                    ]
                    cb.on_status("Wrapping up...")
                    final_resp = session.send_tool_results(wrap_results, sys_prompt, allow_tools=False)
                    final_text = (final_resp.get("text") or "").strip()
                    if journal:
                        journal.record('response', text=final_text, calls=_parse_tool_calls(final_resp.get('tool_calls') or [], step_count))
                    if final_text:
                        cb.on_assistant_text(final_text)
                    else:
                        cb.on_warning(f"Paused after {step_count} tool rounds ({pause_detail}).")
                    break

            step_count += 1
            tool_results = []
            for call_id, fname, fargs in parsed_calls:
                if _is_cancelled(cancel_event):
                    session.restore(turn_snapshot)
                    if journal:
                        journal.finish("cancelled")
                    cb.on_cancelled()
                    return False

                sig = _tool_call_signature(fname, fargs)
                call_counts[sig] = call_counts.get(sig, 0) + 1

                cb.on_status(f"Step {step_count}: {fname}...")
                cb.on_tool_start(call_id, fname, fargs)

                if journal:
                    journal.record('start', id=call_id)
                t0 = time.monotonic()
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

                elapsed = time.monotonic() - t0
                if journal:
                    journal.record('result', id=call_id, result=result, error=is_err)
                cb.on_tool_end(call_id, fname, fargs, result, is_err, elapsed)

                tool_results.append({
                    "call_id": call_id,
                    "name": fname,
                    "is_error": is_err,
                    "result": result,
                })

            if tool_results and all(r["is_error"] for r in tool_results):
                consecutive_error_rounds += 1
            else:
                consecutive_error_rounds = 0

            if _is_cancelled(cancel_event):
                session.restore(turn_snapshot)
                if journal:
                    journal.finish("cancelled")
                cb.on_cancelled()
                return False

            cb.on_status(f"Calling model (step {step_count + 1})...")
            response = session.send_tool_results(tool_results, sys_prompt)

        turns = session.turn_count
        if turns > 0:
            if journal:
                session.saved_turn_journal = journal.path.name
            saved_ok, save_err = persist_session(session)
            if not saved_ok:
                cb.on_warning(f"Auto-save failed: {save_err}" + (f". Recovery transcript: {journal.path}" if journal else ""))
            elif journal:
                try:
                    journal.finish('saved')
                except OSError as exc:
                    cb.on_warning(f'Turn saved, but recovery marker was not updated: {exc}')
            if saved_ok and turns % 3 == 2 and not _is_cancelled(cancel_event):
                # Save the answer first: iOS may suspend us during this optional request.
                cb.on_status("Updating session title and status...")
                try:
                    session.refresh_summary()
                except Exception:
                    cb.on_warning("Couldn't refresh the session summary; keeping the previous label.")
                else:
                    saved_ok, save_err = persist_session(session)
                    if not saved_ok:
                        cb.on_warning(f"Turn saved, but the new session summary wasn't saved: {save_err}")

        ok = True
        return True

    except requests.exceptions.RequestException as e:
        session.restore(turn_snapshot)
        cb.on_error(f"Network error: {e}")
        return False
    except Exception as e:
        session.restore(turn_snapshot)
        cb.on_error(f"Error: {e}")
        return False
    finally:
        cb.on_done(ok)
