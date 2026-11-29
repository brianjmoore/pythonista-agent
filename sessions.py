import datetime
import json
import os
import re


def get_default_sessions_dir() -> str:
    """Returns the default directory for saved agent sessions (outside the git repo)."""
    docs_dir = os.path.expanduser("~/Documents")
    if os.path.isdir(docs_dir):
        base = os.path.join(docs_dir, ".pythonista-agent", "sessions")
    else:
        base = os.path.join(os.path.expanduser("~"), ".pythonista-agent", "sessions")
    return base


def _ensure_dir(sessions_dir: str = None) -> str:
    target = sessions_dir or get_default_sessions_dir()
    os.makedirs(target, exist_ok=True)
    return target


def _safe_filename(session_id: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", (session_id or "").strip())
    return cleaned or "session"


def _session_path(session_id: str, sessions_dir: str = None) -> str:
    directory = _ensure_dir(sessions_dir)
    return os.path.join(directory, f"{_safe_filename(session_id)}.json")


def save_session(
    session,
    workspace: str = None,
    workspace_label: str = None,
    workspace_meta: dict = None,
    name: str = None,
    sessions_dir: str = None,
) -> str:
    """Atomically saves an AgentSession to disk and returns the saved file path."""
    if name is not None:
        cleaned = name.strip()
        if cleaned:
            session.name = cleaned

    meta = workspace_meta if isinstance(workspace_meta, dict) else {}
    ws_path = workspace if workspace is not None else meta.get("workspace")
    ws_label = workspace_label if workspace_label is not None else meta.get("workspace_label")

    try:
        payload = session.to_dict(
            workspace=ws_path,
            workspace_label=ws_label,
            workspace_meta=meta,
        )
    except TypeError:
        # Backwards-compatible fallback for live AgentSession instances created before reload
        payload = session.to_dict(workspace=ws_path, workspace_label=ws_label)
        if meta:
            payload["self_edit"] = bool(meta.get("self_edit", False))
            for key in ("workspace_rel_agent", "workspace_rel_docs", "workspace_rel_local"):
                if meta.get(key) is not None:
                    payload[key] = meta[key]
    if getattr(session, 'saved_turn_journal', None):
        payload['saved_turn_journal'] = session.saved_turn_journal
    filepath = _session_path(session.session_id, sessions_dir=sessions_dir)
    tmp_path = f"{filepath}.tmp"

    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    os.replace(tmp_path, filepath)
    return filepath


def load_session_file(filepath: str) -> dict:
    """Loads and returns a full session dictionary from a JSON file."""
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid session file format: {filepath}")
    data["_filepath"] = filepath
    return data


def list_sessions(sessions_dir: str = None, limit: int = None) -> list:
    """Lists saved sessions sorted by updated_at descending (most recent first)."""
    directory = sessions_dir or get_default_sessions_dir()
    if not os.path.isdir(directory):
        return []

    items = []
    for entry in os.listdir(directory):
        if not entry.endswith(".json"):
            continue
        full_path = os.path.join(directory, entry)
        if not os.path.isfile(full_path):
            continue
        try:
            with open(full_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                continue
        except (OSError, json.JSONDecodeError, ValueError):
            continue

        mtime_iso = datetime.datetime.fromtimestamp(
            os.path.getmtime(full_path), tz=datetime.timezone.utc
        ).isoformat()
        history = data.get("history") or []
        turn_count = data.get("turn_count")
        if turn_count is None:
            turn_count = sum(1 for h in history if h.get("role") == "user")

        items.append(
            {
                "id": data.get("id") or os.path.splitext(entry)[0],
                "name": data.get("name"),
                "status_line": data.get("status_line") or "",
                "title": data.get("title") or data.get("name") or os.path.splitext(entry)[0],
                "provider": data.get("provider", "gemini"),
                "model": data.get("model"),
                "workspace": data.get("workspace"),
                "workspace_label": data.get("workspace_label") or data.get("workspace") or "",
                "self_edit": bool(
                    data.get("self_edit")
                    or (data.get("workspace_label") or "").startswith("Self-Edit (Agent)")
                ),
                "created_at": data.get("created_at") or mtime_iso,
                "updated_at": data.get("updated_at") or mtime_iso,
                "turn_count": turn_count,
                "_filepath": full_path,
            }
        )

    items.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
    if limit is not None:
        return items[:limit]
    return items


def find_session(query: str, sessions_dir: str = None) -> dict:
    """
    Finds and loads a saved session by:
      - 'last' / 'latest' / '-1'
      - 1-based index from list_sessions() (e.g. '1', '2')
      - exact session id
      - exact name (case-insensitive)
      - prefix of id or substring of name/title (case-insensitive)
    Returns the full session dict or None if no match is found.
    """
    sessions = list_sessions(sessions_dir=sessions_dir)
    if not sessions:
        return None

    q = (query or "").strip()
    if not q or q.lower() in ("last", "latest", "-1"):
        return load_session_file(sessions[0]["_filepath"])

    # 1-based index match
    if q.isdigit():
        idx = int(q)
        if 1 <= idx <= len(sessions):
            return load_session_file(sessions[idx - 1]["_filepath"])

    q_lower = q.lower()

    # Exact id match
    for meta in sessions:
        if (meta.get("id") or "").lower() == q_lower:
            return load_session_file(meta["_filepath"])

    # Exact name match
    for meta in sessions:
        if (meta.get("name") or "").lower() == q_lower:
            return load_session_file(meta["_filepath"])

    # Prefix match on id
    for meta in sessions:
        if (meta.get("id") or "").lower().startswith(q_lower):
            return load_session_file(meta["_filepath"])

    # Substring match on name or title
    for meta in sessions:
        title = (meta.get("title") or "").lower()
        name = (meta.get("name") or "").lower()
        if q_lower in name or q_lower in title:
            return load_session_file(meta["_filepath"])

    return None


def delete_session(query: str, sessions_dir: str = None) -> dict:
    """Deletes a saved session matching `query` and returns its metadata dict, or None."""
    data = find_session(query, sessions_dir=sessions_dir)
    if not data:
        return None
    filepath = data.get("_filepath")
    if filepath and os.path.exists(filepath):
        os.remove(filepath)
    return data


def format_relative_time(iso_str: str) -> str:
    """Formats an ISO-8601 timestamp into a concise relative string like '5m ago'."""
    if not iso_str:
        return "unknown"
    try:
        dt = datetime.datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        now = datetime.datetime.now(datetime.timezone.utc)
        delta = max(0, int((now - dt).total_seconds()))
    except (ValueError, TypeError):
        return str(iso_str)[:16]

    if delta < 60:
        return "just now"
    if delta < 3600:
        return f"{delta // 60}m ago"
    if delta < 86400:
        return f"{delta // 3600}h ago"
    if delta < 86400 * 7:
        return f"{delta // 86400}d ago"
    return dt.astimezone().strftime("%Y-%m-%d")


def format_session_summary(meta: dict, index: int = None) -> str:
    """Formats a saved session's metadata into a readable one-line summary."""
    prefix = f"[{index}] " if index is not None else ""
    title = (meta.get("title") or meta.get("id") or "untitled").replace("\n", " ").strip()
    if len(title) > 42:
        title = title[:39] + "..."
    prov = meta.get("provider", "gemini")
    turns = meta.get("turn_count", 0)
    turn_label = "1 turn" if turns == 1 else f"{turns} turns"
    when = format_relative_time(meta.get("updated_at"))
    ws = meta.get("workspace_label") or ""
    ws_part = f" | {ws}" if ws else ""
    status = meta.get("status_line")
    return f"{prefix}{title} ({prov}, {turn_label}, {when}{ws_part})" + (f"\n    {status}" if status else "")
