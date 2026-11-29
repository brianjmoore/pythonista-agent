import base64
import difflib
import html
import importlib
import json
import os
import sys
import threading
import urllib.parse

_AGENT_DIR = os.path.dirname(os.path.abspath(__file__))
if _AGENT_DIR not in sys.path:
    sys.path.insert(0, _AGENT_DIR)

if __name__ == "__main__":
    for _mod_name in ("skills_loader", "images", "tools", "sessions", "api", "engine"):
        if _mod_name in sys.modules:
            importlib.reload(sys.modules[_mod_name])

import ui
import console
import dialogs
import clipboard
import editor
import markdown2
from pygments.formatters import HtmlFormatter

try:
    import photos
    _HAS_PHOTOS = True
except ImportError:
    _HAS_PHOTOS = False

try:
    from objc_util import ObjCClass, ObjCInstance, sel
    _HAS_OBJC = True
except ImportError:
    _HAS_OBJC = False

# Pythonista keeps imported siblings alive between launches.
for _name in ('recovery', 'recover_session'):
    if _name in sys.modules:
        importlib.reload(sys.modules[_name])
from recover_session import startup_recovery

from api import (
    AgentSession,
    MODEL_CATALOG,
    KEY_SERVICES,
    PROVIDER_LABELS,
    PROVIDER_MODELS,
    default_model_for_provider,
    fetch_provider_models,
    find_catalog_entry,
    get_api_key,
    get_grouped_models,
    normalize_provider,
    set_api_key,
)
from engine import DEFAULT_CHECKPOINT_STEPS, TurnCallbacks, persist_session, run_turn
from images import load_image_from_path, prepare_photo_asset, prepare_pil_image
from sessions import (
    delete_session,
    find_session,
    format_relative_time,
    list_sessions,
    load_session_file,
)
from tools import (
    AGENT_DIR,
    DOCUMENTS_ROOT,
    PROJECTS_ROOT,
    enter_self_edit_mode,
    exit_self_edit_mode,
    format_workspace_path,
    get_previous_workspace,
    get_workspace_root,
    is_self_edit_mode,
    restore_session_workspace,
    safe_path,
    set_workspace_root,
)


# ---------------------------------------------------------------------------
# Theme & HTML / Markdown Rendering
# ---------------------------------------------------------------------------

def _is_dark_mode() -> bool:
    try:
        return ui.get_ui_style() == "dark"
    except Exception:
        return False


def _theme_colors(dark: bool) -> dict:
    if dark:
        return {
            "bg": "#111317",
            "bar_bg": "#181b21",
            "surface": "#1e222a",
            "border": "#2d333f",
            "text": "#e6eaf0",
            "muted": "#9aa4b2",
            "accent": "#4c9aff",
            "danger": "#ef5350",
            "success": "#3fb950",
            "user_bg": "#1d3557",
            "user_border": "#2b4c7e",
            "asst_bg": "#1a1e26",
            "tool_bg": "#151922",
            "pill_bg": "#252b36",
            "input_bg": "#1e222a",
            "pygments_style": "monokai",
        }
    return {
        "bg": "#f5f7fa",
        "bar_bg": "#ffffff",
        "surface": "#ffffff",
        "border": "#dce1e8",
        "text": "#1a202c",
        "muted": "#5c6675",
        "accent": "#007aff",
        "danger": "#d93025",
        "success": "#1e8e3e",
        "user_bg": "#e7f1ff",
        "user_border": "#bfd7ff",
        "asst_bg": "#ffffff",
        "tool_bg": "#f0f3f8",
        "pill_bg": "#edf1f7",
        "input_bg": "#f8f9fb",
        "pygments_style": "default",
    }


_MD_EXTRAS = [
    "fenced-code-blocks",
    "tables",
    "code-friendly",
    "strike",
    "cuddled-lists",
]


def render_markdown_html(text: str) -> str:
    """Converts Markdown text to syntax-highlighted HTML offline using markdown2 + Pygments."""
    if not text:
        return ""
    try:
        return markdown2.markdown(text, extras=_MD_EXTRAS)
    except Exception:
        return f"<p>{html.escape(text).replace(chr(10), '<br>')}</p>"


def _render_user_message_html(text: str, images: list = None) -> str:
    parts = []
    if images:
        img_tags = []
        for img in images:
            b64 = img.get("thumb_b64") or img.get("data")
            if not b64:
                continue
            mime = img.get("mime_type", "image/jpeg")
            alt = html.escape(img.get("label", "image"))
            img_tags.append(f'<img src="data:{mime};base64,{b64}" alt="{alt}">')
        if img_tags:
            parts.append(f"<div class='msg-imgs'>{''.join(img_tags)}</div>")
    cleaned = (text or "").strip()
    if cleaned:
        parts.append(f"<div>{html.escape(cleaned).replace(chr(10), '<br>')}</div>")
    return "".join(parts)


def _render_patch_diff_html(search_text: str, replace_text: str) -> str:
    old_lines = (search_text or "").splitlines()
    new_lines = (replace_text or "").splitlines()
    diff = list(difflib.unified_diff(old_lines, new_lines, lineterm="", n=2))
    if not diff:
        return "<div class='diff-empty'>(no visible diff)</div>"
    rows = []
    for line in diff[2:]:  # skip --- / +++
        esc = html.escape(line)
        if line.startswith("+"):
            rows.append(f"<div class='diff-add'>{esc}</div>")
        elif line.startswith("-"):
            rows.append(f"<div class='diff-del'>{esc}</div>")
        elif line.startswith("@@"):
            rows.append(f"<div class='diff-hunk'>{esc}</div>")
        else:
            rows.append(f"<div class='diff-ctx'>{esc}</div>")
    return f"<div class='diff-box'>{''.join(rows)}</div>"


def _format_tool_args_html(name: str, args: dict) -> str:
    if not isinstance(args, dict) or not args:
        return ""
    if name == "patch_local_file":
        return _render_patch_diff_html(args.get("search_text", ""), args.get("replace_text", ""))
    if name == "run_python_code":
        code = args.get("code", "")
        return render_markdown_html(f"```python\n{code}\n```")
    if name == "write_local_file":
        content = args.get("content", "")
        preview = content if len(content) <= 1200 else content[:1200] + "\n... (truncated)"
        return f"<pre class='tool-pre'>{html.escape(preview)}</pre>"
    pretty = json.dumps(args, indent=2, ensure_ascii=False)
    if len(pretty) > 1000:
        pretty = pretty[:1000] + "\n..."
    return f"<pre class='tool-pre'>{html.escape(pretty)}</pre>"


def _format_tool_result_html(name: str, result, is_error: bool) -> str:
    if isinstance(result, str):
        text = result if len(result) <= 2000 else result[:2000] + "\n... (truncated)"
        return f"<pre class='tool-pre {'tool-err-pre' if is_error else ''}'>{html.escape(text)}</pre>"
    if isinstance(result, dict):
        parts = []
        if result.get("editor_synced"):
            parts.append("<div class='sync-note'>Mirrored into active editor buffer</div>")
        if result.get("message"):
            parts.append(f"<div class='tool-msg'>{html.escape(str(result['message']))}</div>")
        if isinstance(result.get("_image"), dict):
            img = result["_image"]
            b64 = img.get("thumb_b64") or img.get("data")
            if b64:
                mime = img.get("mime_type", "image/jpeg")
                alt = html.escape(str(result.get("filepath") or img.get("label", "image")))
                parts.append(
                    f"<div class='msg-imgs' style='margin-top:6px'>"
                    f"<img src='data:{mime};base64,{b64}' alt='{alt}'></div>"
                )
        if result.get("stdout"):
            parts.append(
                "<div class='tool-label'>stdout</div>"
                f"<pre class='tool-pre'>{html.escape(str(result['stdout'])[:2500])}</pre>"
            )
        if result.get("stderr"):
            parts.append(
                "<div class='tool-label'>stderr</div>"
                f"<pre class='tool-pre tool-err-pre'>{html.escape(str(result['stderr'])[:2500])}</pre>"
            )
        if result.get("traceback"):
            parts.append(
                "<div class='tool-label'>traceback</div>"
                f"<pre class='tool-pre tool-err-pre'>{html.escape(str(result['traceback'])[:2500])}</pre>"
            )
        if result.get("items") is not None:
            items = result["items"]
            parts.append(f"<pre class='tool-pre'>{html.escape(', '.join(items[:80]))}</pre>")
        if result.get("file_content") is not None and not parts:
            fc = result["file_content"]
            lines = fc.splitlines()
            parts.append(f"<div class='tool-msg'>Read {len(lines)} lines ({len(fc)} chars)</div>")
        if parts:
            return "".join(parts)
        pretty = json.dumps(result, indent=2, ensure_ascii=False)
        if len(pretty) > 1500:
            pretty = pretty[:1500] + "\n..."
        return f"<pre class='tool-pre'>{html.escape(pretty)}</pre>"
    return f"<pre class='tool-pre'>{html.escape(str(result)[:1500])}</pre>"


_TOOL_SHORT_VERBS = {
    "read_local_file": "read",
    "write_local_file": "write",
    "patch_local_file": "patch",
    "run_python_script": "run",
    "run_python_code": "python",
    "list_directory": "ls",
    "read_image": "image",
    "read_skill": "skill",
    "list_skill_files": "skills",
}


def _tool_summary_label(name: str, args: dict) -> tuple:
    """Returns (display_html, openable_filepath_or_None)."""
    verb = _TOOL_SHORT_VERBS.get(name, name)
    if not isinstance(args, dict):
        return f"<span class='tool-verb'>{html.escape(verb)}</span>", None

    fp = args.get("filepath")
    target = None
    open_fp = None
    if fp and name in ("read_local_file", "write_local_file", "patch_local_file", "run_python_script"):
        target = fp
        open_fp = fp
    elif fp and name == "read_image":
        target = fp
    elif name == "list_directory":
        target = args.get("dirpath", ".")
    elif name == "read_skill":
        target = args.get("path", "")
    elif name == "list_skill_files":
        target = args.get("skill") or "all"

    if target:
        title_html = (
            f"<span class='tool-verb'>{html.escape(verb)}</span>"
            f"<span class='tool-sep'> · </span>"
            f"<span class='tool-target'>{html.escape(str(target))}</span>"
        )
    else:
        title_html = f"<span class='tool-verb'>{html.escape(verb)}</span>"
    return title_html, open_fp


def _format_model_pill_label(session: AgentSession) -> str:
    """Compact, readable model label for the top pill."""
    prov = session.provider
    model = session.model
    entry = find_catalog_entry(prov, model)

    if entry:
        label = entry["label"]
        if prov == "opencode":
            return f"Zen · {label}"
        if prov == "openrouter":
            return f"OR · {label}"
        return label

    if prov == "gemini" and model.startswith("gemini"):
        return model
    if prov == "anthropic" and model.startswith("claude"):
        return model
    if prov == "openai" and (
        model.startswith("gpt")
        or model.startswith("o1")
        or model.startswith("o3")
        or model.startswith("o4")
    ):
        return model
    if prov == "opencode":
        return f"Zen · {model.split('/', 1)[-1]}"
    if prov == "openrouter":
        return f"OR · {model.split('/', 1)[-1]}"
    return f"{prov} · {model}"


def build_shell_html(dark: bool) -> str:
    c = _theme_colors(dark)
    try:
        pyg_css = HtmlFormatter(style=c["pygments_style"]).get_style_defs(".codehilite")
    except Exception:
        pyg_css = ""

    diff_add_bg = "rgba(63,185,80,0.16)" if dark else "rgba(30,142,62,0.12)"
    diff_del_bg = "rgba(239,83,80,0.16)" if dark else "rgba(217,48,37,0.12)"
    code_bg = "#0d1016" if dark else "#f2f4f8"
    code_hdr = "#1b202b" if dark else "#e6eaf0"

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, minimum-scale=1.0, maximum-scale=1.0, user-scalable=no">
<style>
  :root {{
    color-scheme: {'dark' if dark else 'light'};
  }}
  * {{ box-sizing: border-box; -webkit-tap-highlight-color: transparent; }}
  html, body {{
    margin: 0;
    padding: 0;
    width: 100%;
    overflow-x: hidden;
    -webkit-text-size-adjust: 100%;
    text-size-adjust: 100%;
    background: {c['bg']};
    color: {c['text']};
    font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Helvetica Neue", sans-serif;
    font-size: 15px;
    line-height: 1.5;
    word-wrap: break-word;
    overflow-wrap: break-word;
  }}
  #chat {{
    padding: 12px 12px 24px 12px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }}
  .empty-state {{
    text-align: center;
    color: {c['muted']};
    padding: 40px 20px;
    font-size: 14px;
  }}
  .empty-state h3 {{
    margin: 0 0 8px 0;
    color: {c['text']};
    font-size: 17px;
  }}
  .msg {{
    border-radius: 12px;
    padding: 10px 13px;
    border: 1px solid {c['border']};
    max-width: 100%;
  }}
  .msg-user {{
    background: {c['user_bg']};
    border-color: {c['user_border']};
    align-self: flex-end;
    max-width: 90%;
  }}
  .msg-asst {{
    background: {c['asst_bg']};
    align-self: stretch;
  }}
  .msg-role {{
    font-size: 11px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.4px;
    color: {c['muted']};
    margin-bottom: 4px;
  }}
  .msg-imgs {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-bottom: 6px;
  }}
  .msg-imgs img {{
    max-width: 180px;
    max-height: 180px;
    border-radius: 8px;
    border: 1px solid {c['border']};
    object-fit: cover;
    display: block;
  }}
  .msg-body p:first-child {{ margin-top: 0; }}
  .msg-body p:last-child {{ margin-bottom: 0; }}
  .msg-body ul, .msg-body ol {{
    padding-left: 20px;
    margin: 6px 0;
  }}
  .msg-body h1, .msg-body h2, .msg-body h3, .msg-body h4 {{
    margin: 10px 0 6px 0;
    line-height: 1.3;
  }}
  .msg-body h1 {{ font-size: 18px; }}
  .msg-body h2 {{ font-size: 16.5px; }}
  .msg-body h3 {{ font-size: 15.5px; }}
  .msg-body blockquote {{
    margin: 6px 0;
    padding: 4px 10px;
    border-left: 3px solid {c['accent']};
    color: {c['muted']};
  }}
  .msg-body code {{
    font-family: Menlo, "SF Mono", monospace;
    font-size: 13px;
    background: {code_bg};
    padding: 1px 5px;
    border-radius: 4px;
  }}
  .code-wrap {{
    margin: 8px 0;
    border: 1px solid {c['border']};
    border-radius: 8px;
    overflow: hidden;
    background: {code_bg};
  }}
  .code-hdr {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 4px 8px;
    background: {code_hdr};
    border-bottom: 1px solid {c['border']};
    font-size: 11px;
    color: {c['muted']};
  }}
  .copy-btn, .open-btn {{
    border: 1px solid {c['border']};
    background: {c['surface']};
    color: {c['accent']};
    font-size: 11px;
    font-weight: 600;
    padding: 2px 8px;
    border-radius: 5px;
    cursor: pointer;
  }}
  .code-wrap pre {{
    margin: 0;
    padding: 9px 10px;
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
    font-family: Menlo, "SF Mono", monospace;
    font-size: 12.5px;
    line-height: 1.45;
    background: transparent !important;
  }}
  .code-wrap code {{
    background: transparent;
    padding: 0;
    font-size: 12.5px;
  }}
  table {{
    border-collapse: collapse;
    width: 100%;
    margin: 8px 0;
    font-size: 13px;
    display: block;
    overflow-x: auto;
  }}
  th, td {{
    border: 1px solid {c['border']};
    padding: 5px 8px;
    text-align: left;
  }}
  th {{
    background: {c['pill_bg']};
    font-weight: 600;
  }}

  /* Tool call cards */
  details.tool-card {{
    background: {c['tool_bg']};
    border: 1px solid {c['border']};
    border-radius: 10px;
    padding: 7px 10px;
    font-size: 13px;
  }}
  details.tool-card summary {{
    list-style: none;
    display: flex;
    align-items: center;
    gap: 7px;
    cursor: pointer;
    font-family: Menlo, "SF Mono", monospace;
    font-size: 12.5px;
  }}
  details.tool-card summary::-webkit-details-marker {{ display: none; }}
  .tool-dot {{
    width: 8px;
    height: 8px;
    border-radius: 50%;
    flex-shrink: 0;
    background: #f59e0b;
  }}
  .tool-dot.running {{
    animation: pulse 1.1s infinite ease-in-out;
  }}
  .tool-dot.ok {{ background: {c['success']}; }}
  .tool-dot.err {{ background: {c['danger']}; }}
  @keyframes pulse {{
    0%, 100% {{ opacity: 0.35; transform: scale(0.9); }}
    50% {{ opacity: 1; transform: scale(1.15); }}
  }}
  .tool-title {{
    flex: 1;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }}
  .tool-verb {{
    color: {c['muted']};
  }}
  .tool-sep {{
    color: {c['muted']};
    opacity: 0.55;
  }}
  .tool-target {{
    color: {c['text']};
    font-weight: 500;
  }}
  .tool-meta {{
    font-size: 11px;
    color: {c['muted']};
    flex-shrink: 0;
  }}
  .tool-body {{
    margin-top: 8px;
    padding-top: 8px;
    border-top: 1px solid {c['border']};
  }}
  .tool-label {{
    font-size: 11px;
    font-weight: 600;
    color: {c['muted']};
    margin: 6px 0 3px 0;
    text-transform: uppercase;
  }}
  .tool-msg {{
    font-size: 12.5px;
    color: {c['muted']};
    margin: 4px 0;
  }}
  .sync-note {{
    display: inline-block;
    font-size: 11px;
    color: {c['success']};
    background: {diff_add_bg};
    padding: 2px 7px;
    border-radius: 5px;
    margin-bottom: 5px;
    font-weight: 600;
  }}
  .tool-pre {{
    margin: 4px 0;
    padding: 7px 9px;
    background: {code_bg};
    border-radius: 6px;
    overflow-x: auto;
    font-family: Menlo, "SF Mono", monospace;
    font-size: 12px;
    line-height: 1.4;
    white-space: pre-wrap;
  }}
  .tool-err-pre {{
    border: 1px solid {c['danger']};
  }}
  .diff-box {{
    font-family: Menlo, "SF Mono", monospace;
    font-size: 12px;
    border-radius: 6px;
    overflow-x: auto;
    border: 1px solid {c['border']};
    background: {code_bg};
    margin: 4px 0;
  }}
  .diff-add, .diff-del, .diff-ctx, .diff-hunk {{
    padding: 1px 8px;
    white-space: pre;
  }}
  .diff-add {{ background: {diff_add_bg}; color: {c['success']}; }}
  .diff-del {{ background: {diff_del_bg}; color: {c['danger']}; }}
  .diff-hunk {{ color: {c['accent']}; font-weight: 600; }}
  .diff-ctx {{ color: {c['muted']}; }}

  /* Notices & Working bar */
  .notice {{
    font-size: 13px;
    padding: 7px 11px;
    border-radius: 8px;
    border: 1px solid {c['border']};
    background: {c['pill_bg']};
    color: {c['muted']};
  }}
  .notice.warn {{ border-color: #f59e0b; color: #f59e0b; }}
  .notice.err {{ border-color: {c['danger']}; color: {c['danger']}; }}
  .notice.ok {{ border-color: {c['success']}; color: {c['success']}; }}

  #working-bar {{
    display: none;
    align-items: center;
    gap: 8px;
    padding: 8px 12px;
    margin: 0 12px 16px 12px;
    border-radius: 10px;
    background: {c['pill_bg']};
    border: 1px solid {c['border']};
    font-size: 13px;
    color: {c['muted']};
  }}
  #working-bar.active {{ display: flex; }}

  {pyg_css}
</style>
</head>
<body>
<div id="chat"></div>
<div id="working-bar"><span class="tool-dot running"></span><span id="working-text">Processing...</span></div>

<script>
  window.__codeBlocks = [];
  window.__toolEls = {{}};

  function nearBottom() {{
    var el = document.documentElement;
    return (el.scrollHeight - window.scrollY - window.innerHeight) < 120;
  }}

  function scrollToBottom(force) {{
    if (force || nearBottom()) {{
      window.scrollTo(0, document.body.scrollHeight);
    }}
  }}

  function removeEmptyState() {{
    var e = document.getElementById('empty-state');
    if (e) e.remove();
  }}

  function enhanceCodeBlocks(container) {{
    var pres = container.querySelectorAll('pre');
    for (var i = 0; i < pres.length; i++) {{
      var pre = pres[i];
      if (pre.classList.contains('tool-pre') || pre.dataset.enhanced) continue;
      pre.dataset.enhanced = '1';
      var parent = pre.parentElement;
      var target = (parent && parent.classList.contains('codehilite')) ? parent : pre;
      var raw = pre.innerText || pre.textContent || '';
      var cid = window.__codeBlocks.length;
      window.__codeBlocks.push(raw);

      var wrap = document.createElement('div');
      wrap.className = 'code-wrap';
      var hdr = document.createElement('div');
      hdr.className = 'code-hdr';
      hdr.innerHTML = '<span>code</span><button class="copy-btn" onclick="window.copyCode(' + cid + ')">Copy</button>';
      target.parentNode.insertBefore(wrap, target);
      wrap.appendChild(hdr);
      wrap.appendChild(target);
    }}
  }}

  window.copyCode = function(cid) {{
    window.location.href = 'agent://copy?cid=' + cid;
  }};

  window.openFile = function(ev, path) {{
    ev.preventDefault();
    ev.stopPropagation();
    window.location.href = 'agent://open?path=' + encodeURIComponent(path);
  }};

  window.clearChat = function(placeholderHtml) {{
    window.__codeBlocks = [];
    window.__toolEls = {{}};
    var chat = document.getElementById('chat');
    chat.innerHTML = placeholderHtml || '';
    scrollToBottom(true);
  }};

  window.appendUser = function(bodyHtml) {{
    removeEmptyState();
    var div = document.createElement('div');
    div.className = 'msg msg-user';
    div.innerHTML = '<div class="msg-role">You</div><div class="msg-body">' + bodyHtml + '</div>';
    document.getElementById('chat').appendChild(div);
    scrollToBottom(true);
  }};

  window.appendAssistant = function(bodyHtml) {{
    removeEmptyState();
    var div = document.createElement('div');
    div.className = 'msg msg-asst';
    div.innerHTML = '<div class="msg-role">Agent</div><div class="msg-body">' + bodyHtml + '</div>';
    document.getElementById('chat').appendChild(div);
    enhanceCodeBlocks(div);
    scrollToBottom(false);
  }};

  window.appendNotice = function(textHtml, kind) {{
    removeEmptyState();
    var div = document.createElement('div');
    div.className = 'notice ' + (kind || '');
    div.innerHTML = textHtml;
    document.getElementById('chat').appendChild(div);
    scrollToBottom(false);
  }};

  window.appendToolStart = function(id, title, argsHtml, openPath) {{
    removeEmptyState();
    var det = document.createElement('details');
    det.className = 'tool-card';
    var openBtn = openPath
      ? '<button class="open-btn" onclick="window.openFile(event, ' + JSON.stringify(openPath) + ')">Open</button>'
      : '';
    det.innerHTML =
      '<summary>' +
        '<span class="tool-dot running" data-role="dot"></span>' +
        '<span class="tool-title">' + title + '</span>' +
        openBtn +
        '<span class="tool-meta" data-role="meta">running</span>' +
      '</summary>' +
      '<div class="tool-body" data-role="body">' + (argsHtml || '') + '</div>';
    document.getElementById('chat').appendChild(det);
    enhanceCodeBlocks(det);
    window.__toolEls[id] = det;
    scrollToBottom(false);
  }};

  window.updateToolEnd = function(id, ok, durationText, resultHtml) {{
    var det = window.__toolEls[id];
    if (!det) return;
    var dot = det.querySelector('[data-role="dot"]');
    var meta = det.querySelector('[data-role="meta"]');
    var body = det.querySelector('[data-role="body"]');
    if (dot) {{
      dot.className = 'tool-dot ' + (ok ? 'ok' : 'err');
    }}
    if (meta) {{
      meta.textContent = ok ? durationText : ('err · ' + durationText);
    }}
    if (body && resultHtml) {{
      var resDiv = document.createElement('div');
      resDiv.innerHTML = resultHtml;
      body.appendChild(resDiv);
    }}
    if (!ok) {{
      det.open = true;
    }}
    scrollToBottom(false);
  }};

  window.setWorking = function(active, text) {{
    var bar = document.getElementById('working-bar');
    var lbl = document.getElementById('working-text');
    if (active) {{
      lbl.textContent = text || 'Processing...';
      bar.classList.add('active');
      scrollToBottom(false);
    }} else {{
      bar.classList.remove('active');
    }}
  }};
</script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Helpers for Workspace & Key Prompts
# ---------------------------------------------------------------------------

def _list_available_dirs(base_dir: str, max_depth: int = 3) -> list:
    results = ["."]
    base_dir = os.path.realpath(base_dir)
    for root, dirs, _ in os.walk(base_dir):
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


# ---------------------------------------------------------------------------
# Native Sessions Table View
# ---------------------------------------------------------------------------

class SessionsListView(ui.View):
    def __init__(self, current_session_id: str, on_select, on_new, on_delete=None):
        super().__init__()
        self.name = "Sessions"
        self.current_session_id = current_session_id
        self.on_select = on_select
        self.on_new = on_new
        self.on_delete = on_delete
        self.sessions = list_sessions()

        dark = _is_dark_mode()
        self.colors = _theme_colors(dark)
        self.background_color = self.colors["bg"]

        self.right_button_items = [
            ui.ButtonItem(title="+ New", action=self._tapped_new),
        ]

        self.table = ui.TableView(frame=self.bounds, flex="WH")
        self.table.background_color = self.colors["bg"]
        self.table.row_height = 72
        self.table.data_source = self
        self.table.delegate = self
        self.add_subview(self.table)

    def _tapped_new(self, sender):
        if self.navigation_view:
            self.navigation_view.pop_view()
        if self.on_new:
            self.on_new()

    def tableview_number_of_sections(self, tv):
        return 1

    def tableview_number_of_rows(self, tv, section):
        return len(self.sessions)

    def tableview_cell_for_row(self, tv, section, row):
        meta = self.sessions[row]
        cell = ui.TableViewCell("subtitle")
        cell.background_color = self.colors["surface"]
        is_current = meta.get("id") == self.current_session_id
        title = (meta.get("title") or meta.get("id") or "Untitled").replace("\n", " ").strip()
        cell.text_label.text = ("● " + title) if is_current else title
        cell.text_label.text_color = self.colors["accent"] if is_current else self.colors["text"]
        cell.text_label.font = ("<system-bold>" if is_current else "<system>", 15)

        turns = meta.get("turn_count", 0)
        turn_label = "1 turn" if turns == 1 else f"{turns} turns"
        when = format_relative_time(meta.get("updated_at"))
        ws = meta.get("workspace_label") or ""
        prov = meta.get("provider", "gemini")
        cell.detail_text_label.text = f"{prov} · {turn_label} · {when}" + (f" · {ws}" if ws else "")
        if meta.get("status_line"):
            cell.detail_text_label.number_of_lines = 2
            cell.detail_text_label.text = meta["status_line"] + "\n" + cell.detail_text_label.text
        cell.detail_text_label.text_color = self.colors["muted"]
        cell.detail_text_label.font = ("<system>", 12)
        cell.accessory_type = "checkmark" if is_current else "disclosure_indicator"
        return cell

    def tableview_can_delete(self, tv, section, row):
        return True

    def tableview_delete(self, tv, section, row):
        meta = self.sessions[row]
        sid = meta.get("id")
        delete_session(sid)
        del self.sessions[row]
        tv.delete_rows([row])
        if self.on_delete:
            self.on_delete(sid)

    def tableview_did_select(self, tv, section, row):
        meta = self.sessions[row]
        if self.navigation_view:
            self.navigation_view.pop_view()
        if self.on_select:
            self.on_select(meta)


# ---------------------------------------------------------------------------
# Native Flat Model & Provider Picker View
# ---------------------------------------------------------------------------

_MODEL_GROUP_MODES = ("use", "family", "provider")
_last_model_group_idx = 0


class ModelPickerView(ui.View):
    """Flat, sectioned (model + provider) picker grouped by typical use, family, or provider."""

    def __init__(self, current_provider: str, current_model: str, on_select):
        super().__init__()
        self.name = "Select Model"
        self.current_provider = normalize_provider(current_provider)
        self.current_model = current_model
        self.on_select = on_select

        dark = _is_dark_mode()
        self.colors = _theme_colors(dark)
        self.background_color = self.colors["bg"]

        self.right_button_items = [
            ui.ButtonItem(title="Custom / Live", action=self._tapped_custom_or_live),
        ]

        # Top grouping bar
        self.seg_bar = ui.View(background_color=self.colors["bar_bg"])
        self.seg = ui.SegmentedControl(
            segments=["By Use", "By Family", "By Provider"],
            selected_index=_last_model_group_idx,
            tint_color=self.colors["accent"],
            action=self._grouping_changed,
        )
        self.seg_border = ui.View(background_color=self.colors["border"])
        self.seg_bar.add_subview(self.seg)
        self.seg_bar.add_subview(self.seg_border)
        self.add_subview(self.seg_bar)

        # Grouped flat list of (model + provider) rows
        self.table = ui.TableView("grouped")
        self.table.background_color = self.colors["bg"]
        self.table.row_height = 56
        self.table.data_source = self
        self.table.delegate = self
        self.add_subview(self.table)

        self._key_status = {p: bool(get_api_key(p, required=False)) for p in PROVIDER_LABELS}
        self._sections = []
        self._rebuild_sections()

    def layout(self):
        w, h = self.width, self.height
        if w <= 0 or h <= 0:
            return
        bar_h = 46
        self.seg_bar.frame = (0, 0, w, bar_h)
        pad = 12
        self.seg.frame = (pad, 8, max(80, w - pad * 2), 30)
        self.seg_border.frame = (0, bar_h - 0.5, w, 0.5)
        self.table.frame = (0, bar_h, w, max(40, h - bar_h))

    def _current_mode(self) -> str:
        idx = self.seg.selected_index
        if 0 <= idx < len(_MODEL_GROUP_MODES):
            return _MODEL_GROUP_MODES[idx]
        return "use"

    def _rebuild_sections(self):
        mode = self._current_mode()
        sections = get_grouped_models(group_by=mode, prioritize_configured=True)

        # If active model is custom/live (not in curated catalog), show it in a "Current" section at top
        if not find_catalog_entry(self.current_provider, self.current_model):
            custom_entry = {
                "provider": self.current_provider,
                "model": self.current_model,
                "label": self.current_model,
                "family": "Custom",
                "use": "Custom",
                "note": "Custom / live model",
            }
            sections = [("Current", [custom_entry])] + sections

        self._sections = sections
        self.table.reload_data()

    def _grouping_changed(self, sender):
        global _last_model_group_idx
        _last_model_group_idx = sender.selected_index
        self._rebuild_sections()

    def _finish_selection(self, provider: str, model: str):
        if self.navigation_view:
            self.navigation_view.pop_view()
        else:
            self.close()
        if self.on_select:
            self.on_select(provider, model)

    @ui.in_background
    def _tapped_custom_or_live(self, sender):
        prov_items = []
        for prov, label in PROVIDER_LABELS.items():
            status = "key set" if self._key_status.get(prov) else "no key"
            prov_items.append(f"{label} ({status})")
        choice = dialogs.list_dialog("Custom / Live Model — Pick Provider", prov_items)
        if not choice:
            return
        prov_idx = prov_items.index(choice)
        prov = list(PROVIDER_LABELS.keys())[prov_idx]

        action = dialogs.list_dialog(
            PROVIDER_LABELS[prov],
            ["Query live API models...", "Enter custom model ID..."],
        )
        if not action:
            return

        picked_model = None
        if action.startswith("Query live"):
            try:
                console.show_activity()
                live = fetch_provider_models(prov)
            except Exception as e:
                console.hud_alert(f"Fetch failed: {e}", "error", 1.5)
                return
            finally:
                console.hide_activity()
            if not live:
                console.hud_alert("No models returned", "error", 1.2)
                return
            picked_model = dialogs.list_dialog(f"Live {PROVIDER_LABELS[prov]} Models", live[:60])
        else:
            try:
                picked_model = console.input_alert(
                    "Custom Model ID",
                    f"Model ID for {PROVIDER_LABELS[prov]}:",
                    self.current_model if prov == self.current_provider else "",
                    "Select",
                ).strip()
            except Exception:
                return

        if picked_model:
            ui.delay(lambda p=prov, m=picked_model: self._finish_selection(p, m), 0)

    def tableview_number_of_sections(self, tv):
        return len(self._sections)

    def tableview_title_for_header(self, tv, section):
        return self._sections[section][0]

    def tableview_number_of_rows(self, tv, section):
        return len(self._sections[section][1])

    def tableview_cell_for_row(self, tv, section, row):
        entry = self._sections[section][1][row]
        prov = entry["provider"]
        model = entry["model"]
        is_active = (prov == self.current_provider and model == self.current_model)
        has_key = self._key_status.get(prov, False)

        cell = ui.TableViewCell("subtitle")
        cell.background_color = self.colors["surface"]

        cell.text_label.text = entry["label"]
        cell.text_label.font = ("<system-bold>" if is_active else "<system>", 15)
        cell.text_label.text_color = (
            self.colors["accent"]
            if is_active
            else (self.colors["text"] if has_key else self.colors["muted"])
        )

        mode = self._current_mode()
        prov_name = PROVIDER_LABELS.get(prov, prov)
        note = entry.get("note") or model
        if mode == "provider":
            detail = f"{entry.get('use', '')} · {note}" if entry.get("use") else note
        else:
            key_hint = "" if has_key else " · no key"
            detail = f"{prov_name} · {note}{key_hint}"

        cell.detail_text_label.text = detail
        cell.detail_text_label.font = ("<system>", 12)
        cell.detail_text_label.text_color = self.colors["muted"]
        cell.accessory_type = "checkmark" if is_active else "none"
        return cell

    def tableview_did_select(self, tv, section, row):
        entry = self._sections[section][1][row]
        self._finish_selection(entry["provider"], entry["model"])


# ---------------------------------------------------------------------------
# WebView & TextView Delegates
# ---------------------------------------------------------------------------

class _WebDelegate:
    def __init__(self, owner):
        self.owner = owner

    def webview_did_finish_load(self, wv):
        self.owner._on_web_ready()

    def webview_should_start_load(self, wv, url, nav_type):
        if url.startswith("agent://"):
            self.owner._handle_web_action(url)
            return False
        return True


class _ComposerDelegate:
    def __init__(self, owner):
        self.owner = owner

    def textview_did_change(self, tv):
        self.owner._on_composer_changed()


# ---------------------------------------------------------------------------
# Main Hybrid Chat View
# ---------------------------------------------------------------------------

def _photo_stage(stage):
    # Native crashes and iOS memory kills bypass Python exception handlers.
    # Keep only the latest checkpoint, with no photo or session identifiers.
    path = os.path.expanduser('~/Documents/photo-add-stage.txt')
    try:
        with open(path + '.tmp', 'w', encoding='utf-8') as stream:
            stream.write(stage + '\n')
        os.replace(path + '.tmp', path)
    except OSError:
        pass  # Diagnostics must not prevent attaching an image.


def _attachment_ui(fn):
    # Do not post ephemeral ui.delay blocks from the attachment worker. Wait
    # for each UI handoff before releasing its assets or issuing another one.
    from objc_util import on_main_thread
    on_main_thread(fn)()


class _AttachmentMenu(ui.View):
    """An in-view action sheet; no modal presentation or dismissal to race."""
    def __init__(self, colors, options, choose, **kwargs):
        super().__init__(background_color=(0, 0, 0, 0.28), **kwargs)
        self.choose = choose
        self.backdrop = ui.Button(action=lambda _: self._finish('Cancel'))
        self.add_subview(self.backdrop)
        self.card = ui.View(background_color=colors['bar_bg'], corner_radius=18)
        self.add_subview(self.card)
        self.heading = ui.Label(text='Attach image', font=('<system-bold>', 19), text_color=colors['text'])
        self.cancel = ui.Button(title='Cancel', tint_color=colors['accent'],
                                action=lambda _: self._finish('Cancel'))
        self.card.add_subview(self.heading)
        self.card.add_subview(self.cancel)
        self.options = options
        self.colors = colors
        self.table = ui.TableView(row_height=48, background_color=colors['bar_bg'],
                                  separator_color=colors['border'])
        self.table.data_source = self.table.delegate = self
        self.card.add_subview(self.table)

    def tableview_number_of_rows(self, tv, section):
        return len(self.options)

    def tableview_cell_for_row(self, tv, section, row):
        title, icon = self.options[row]
        cell = ui.TableViewCell('default')
        cell.background_color = self.colors['bar_bg']
        cell.text_label.text = title
        cell.text_label.text_color = self.colors['text']
        cell.image_view.tint_color = self.colors['accent']
        cell.image_view.image = ui.Image.named('iob:' + icon + '_24').with_rendering_mode(ui.RENDERING_MODE_TEMPLATE)
        return cell

    def tableview_did_select(self, tv, section, row):
        self._finish(self.options[row][0])

    def layout(self):
        if not hasattr(self, 'table'):
            return
        self.backdrop.frame = self.bounds
        w = min(400, max(1, self.width - 24))
        header_h, bottom_pad = 56, 14
        h = min(header_h + self.table.row_height * len(self.options) + bottom_pad,
                max(header_h + bottom_pad, self.height - 26))
        self.card.frame = ((self.width-w)/2, max(4, self.height-h-22), w, h)
        self.heading.frame = (20, 4, w-112, 48)
        self.cancel.frame = (w-78, 4, 66, 48)
        # Native cells already inset their icons. Add just the remaining gutter
        # so icons line up with the heading and separators stop inside the card.
        gutter = 10
        self.table.frame = (gutter, header_h, w-2*gutter, h-header_h-bottom_pad)

    def _finish(self, title):
        if self.choose is None:
            return
        choose, self.choose = self.choose, None
        self.superview.remove_subview(self)
        choose(title)


class _PhotoBrowser(ui.View):
    """Non-modal library browser. Only fetch thumbnails for the visible page."""
    page_size = 12

    def __init__(self, colors, finish, **kwargs):
        super().__init__(background_color=colors['bg'], **kwargs)
        self.finish = finish
        self.assets = []
        self.selected = {}
        self.start = 0
        self.revision = 0
        self.status = ui.Label(text='Loading photos…', alignment=ui.ALIGN_CENTER,
                               text_color=colors['text'], number_of_lines=2)
        self.add_subview(self.status)
        self.controls = [ui.Button(title=t, action=a) for t, a in (
            ('Cancel', lambda s: self._close([])), ('Previous', lambda s: self._page(-1)),
            ('Next', lambda s: self._page(1)), ('Add', lambda s: self._close(list(self.selected.values()))))]
        for i, button in enumerate(self.controls):
            button.enabled = i == 0
            self.add_subview(button)
        self.tiles = []
        for i in range(self.page_size):
            tile = ui.Button(hidden=True, border_color=colors['accent'],
                             action=lambda s, i=i: self._toggle(i))
            self.tiles.append(tile)
            self.add_subview(tile)

    def layout(self):
        if not hasattr(self, 'tiles'):
            return
        w, h = self.width, self.height
        self.status.frame = (0, 0, w, 50)
        for i, b in enumerate(self.controls):
            b.frame = (i*w/4, h-56, w/4, 44)
        cell_h = max(1, (h-110)/4)
        for i, tile in enumerate(self.tiles):
            tile.frame = ((i%3)*w/3+2, 50+(i//3)*cell_h, max(1,w/3-4), max(1,cell_h-4))

    @ui.in_background
    def load(self):
        try:
            assets = photos.get_assets(media_type='image')[::-1]
            message = 'No visible photos. Check Pythonista’s Photos access.'
        except Exception as exc:
            assets, message = [], f'Cannot load photos: {exc}'
        def ready():
            if self.finish is None:
                return
            self.assets = assets
            self._page(0)
            if not assets:
                self.status.text = message
        _attachment_ui(ready)

    def _page(self, step):
        self.revision += 1
        self.start += step*self.page_size
        page = self.assets[self.start:self.start+self.page_size]
        self.controls[1].enabled = self.start > 0
        self.controls[2].enabled = self.start+len(page) < len(self.assets)
        self.status.text = f'Photos {self.start+1}–{self.start+len(page)} of {len(self.assets)}'
        for i, tile in enumerate(self.tiles):
            tile.hidden = i >= len(page)
            tile.background_image = None
            tile.title = str(self.start+i+1)
            tile.border_width = 4 if self.start+i in self.selected else 0
        self._load_thumbs(page, self.revision)

    @ui.in_background
    def _load_thumbs(self, page, revision):
        for i, asset in enumerate(page):
            if revision != self.revision:
                return
            try:
                image = asset.get_ui_image(size=(144, 144), crop=True)
            except Exception:
                continue
            def show(i=i, image=image):
                if image and revision == self.revision:
                    self.tiles[i].background_image = image
                    self.tiles[i].title = ''
            _attachment_ui(show)

    def _toggle(self, i):
        idx = self.start+i
        if idx in self.selected:
            del self.selected[idx]
        else:
            self.selected[idx] = self.assets[idx]
        self.tiles[i].border_width = 4 if idx in self.selected else 0
        self.controls[3].enabled = bool(self.selected)
        self.controls[3].title = f'Add ({len(self.selected)})'

    def _close(self, assets):
        if self.finish is None:
            return
        if assets:
            _photo_stage('Closing photo grid')
        finish, self.finish = self.finish, None
        self.revision += 1
        # Drop the catalog and visible thumbnails before starting the import.
        self.assets = []
        self.selected.clear()
        for tile in self.tiles:
            tile.background_image = None
        self.superview.remove_subview(self)
        if assets:
            _photo_stage('Starting photo import')
        finish(assets)


class AgentChatView(ui.View):
    def __init__(self, session: AgentSession, initial_resume_notice: str = None):
        super().__init__()
        self.session = session
        self.dark = _is_dark_mode()
        self.colors = _theme_colors(self.dark)
        self.background_color = self.colors["bg"]

        self._web_ready = False
        self._html_loaded = False
        self._js_queue = []
        self._working = False
        self._cancel_event = None
        self._checkpoint_steps = DEFAULT_CHECKPOINT_STEPS
        self._kb_height = 0.0
        self._composer_height = 42.0
        self._pending_images = []
        self._closed = False

        # Title-bar items (matching 24pt vector icons for crisp, even proportions)
        self.left_button_items = [
            ui.ButtonItem(image=ui.Image.named("iob:close_24"), action=self._close_app),
            ui.ButtonItem(title="Sessions", action=self._open_sessions),
        ]
        self.right_button_items = [
            ui.ButtonItem(image=ui.Image.named("iob:more_24"), action=self._open_menu),
            ui.ButtonItem(image=ui.Image.named("iob:plus_24"), action=self._new_chat),
        ]

        # Context header bar (Model pill | Workspace pill | Spinner)
        self.ctx_bar = ui.View(background_color=self.colors["bar_bg"])
        self.ctx_border = ui.View(background_color=self.colors["border"])
        self.ctx_bar.add_subview(self.ctx_border)

        self.model_btn = ui.Button(
            font=("<system-bold>", 12),
            tint_color=self.colors["accent"],
            background_color=self.colors["pill_bg"],
            border_color=self.colors["border"],
            border_width=1,
            corner_radius=8,
            action=self._open_model_picker,
        )
        self.ws_btn = ui.Button(
            font=("<system>", 12),
            tint_color=self.colors["text"],
            background_color=self.colors["pill_bg"],
            border_color=self.colors["border"],
            border_width=1,
            corner_radius=8,
            action=self._pick_workspace,
        )
        self.spinner = ui.ActivityIndicator(
            style=(
                ui.ACTIVITY_INDICATOR_STYLE_WHITE
                if self.dark
                else ui.ACTIVITY_INDICATOR_STYLE_GRAY
            ),
            hides_when_stopped=True,
        )
        self.summary_label = ui.Label(font=("<system>", 12), text_color=self.colors["muted"])
        self.ctx_bar.add_subview(self.summary_label)
        self.ctx_bar.add_subview(self.model_btn)
        self.ctx_bar.add_subview(self.ws_btn)
        self.ctx_bar.add_subview(self.spinner)
        self.add_subview(self.ctx_bar)

        # WebView transcript
        self.webview = ui.WebView(background_color=self.colors["bg"])
        self.webview.scales_page_to_fit = False
        self.webview.delegate = _WebDelegate(self)
        self.add_subview(self.webview)

        # Bottom composer bar
        self.composer_bar = ui.View(background_color=self.colors["bar_bg"])
        self.composer_border = ui.View(background_color=self.colors["border"])
        self.composer_bar.add_subview(self.composer_border)

        self.attach_strip = ui.ScrollView(
            background_color=self.colors["bar_bg"],
            shows_horizontal_scroll_indicator=False,
            shows_vertical_scroll_indicator=False,
            hidden=True,
        )

        self.attach_btn = ui.Button(
            image=ui.Image.named("iob:paperclip_24"),
            tint_color=self.colors["muted"],
            background_color=self.colors["pill_bg"],
            border_color=self.colors["border"],
            border_width=1,
            corner_radius=10,
            action=self._tapped_attach,
        )

        self.input_tv = ui.TextView(
            font=("<system>", 15),
            text_color=self.colors["text"],
            background_color=self.colors["input_bg"],
            border_color=self.colors["border"],
            border_width=1,
            corner_radius=10,
            auto_content_inset=False,
        )
        self.input_tv.delegate = _ComposerDelegate(self)

        self.placeholder_lbl = ui.Label(
            text="Message agent or /command...",
            font=("<system>", 15),
            text_color=self.colors["muted"],
            touch_enabled=False,
        )

        self.send_btn = ui.Button(
            title="Send",
            font=("<system-bold>", 14),
            tint_color="white",
            background_color=self.colors["accent"],
            corner_radius=10,
            action=self._tapped_send_or_stop,
        )

        self.composer_bar.add_subview(self.attach_strip)
        self.composer_bar.add_subview(self.attach_btn)
        self.composer_bar.add_subview(self.input_tv)
        self.composer_bar.add_subview(self.placeholder_lbl)
        self.composer_bar.add_subview(self.send_btn)
        self.add_subview(self.composer_bar)

        self._refresh_header()
        self._render_session_history(initial_notice=initial_resume_notice)

    # --- Layout & Keyboard ---

    def _get_bottom_safe_inset(self) -> float:
        """Returns the bottom safe-area inset (e.g. ~34pt for Face ID home indicator)."""
        if not _HAS_OBJC:
            return 0.0
        try:
            objc_view = ObjCInstance(self)
            if objc_view.respondsToSelector_(sel("safeAreaInsets")):
                ins = objc_view.safeAreaInsets()
                if ins.bottom and ins.bottom > 0:
                    return float(ins.bottom)
            app = ObjCClass("UIApplication").sharedApplication()
            win = app.keyWindow()
            if not win:
                wins = app.windows()
                if wins and len(wins) > 0:
                    win = wins[0]
            if win and win.respondsToSelector_(sel("safeAreaInsets")):
                ins = win.safeAreaInsets()
                return float(ins.bottom or 0.0)
        except Exception:
            pass
        return 0.0

    def layout(self):
        w, h = self.width, self.height
        if w <= 0 or h <= 0:
            return

        ctx_h = 60 if self.summary_label.text else 40
        self.summary_label.frame = (8, 37, max(0, w - 16), 19)
        self.ctx_bar.frame = (0, 0, w, ctx_h)
        self.ctx_border.frame = (0, ctx_h - 0.5, w, 0.5)

        spin_w = 24 if self._working else 0
        pad = 8
        gap = 8
        avail = max(80, w - pad * 2 - gap - (spin_w + (6 if spin_w else 0)))

        need_m = ui.measure_string(self.model_btn.title or "", font=self.model_btn.font)[0] + 22
        need_w = ui.measure_string(self.ws_btn.title or "", font=self.ws_btn.font)[0] + 22

        if need_m + need_w <= avail:
            extra = avail - (need_m + need_w)
            model_w = need_m + extra * 0.55
            ws_w = avail - model_w
        else:
            min_m = min(110.0, avail * 0.45)
            min_w = min(90.0, avail * 0.35)
            total_need = max(1.0, need_m + need_w)
            model_w = max(min_m, min(avail - min_w, avail * (need_m / total_need)))
            ws_w = max(60.0, avail - model_w)

        self.model_btn.frame = (pad, 6, model_w, 28)
        self.ws_btn.frame = (pad + model_w + gap, 6, ws_w, 28)
        if self._working:
            self.spinner.frame = (w - pad - 22, 9, 22, 22)

        bottom_safe = 0.0 if self._kb_height > 0 else self._get_bottom_safe_inset()
        strip_h = 58.0 if self._pending_images else 0.0
        comp_bar_h = strip_h + self._composer_height + 16 + bottom_safe
        bottom_y = max(ctx_h + 60, h - self._kb_height)
        comp_y = bottom_y - comp_bar_h

        self.webview.frame = (0, ctx_h, w, max(40, comp_y - ctx_h))
        self.composer_bar.frame = (0, comp_y, w, comp_bar_h)
        self.composer_border.frame = (0, 0, w, 0.5)

        self.attach_strip.hidden = not bool(self._pending_images)
        if self._pending_images:
            self.attach_strip.frame = (pad, 6, max(40, w - pad * 2), 50)

        input_y = 8 + strip_h
        attach_w = 38
        btn_w = 64
        tv_x = pad + attach_w + 6
        tv_w = max(80, w - tv_x - pad - btn_w - 6)
        self.attach_btn.frame = (pad, input_y + self._composer_height - 38, attach_w, 38)
        self.input_tv.frame = (tv_x, input_y, tv_w, self._composer_height)
        self.placeholder_lbl.frame = (tv_x + 7, input_y, tv_w - 14, 38)
        self.send_btn.frame = (tv_x + tv_w + 6, input_y + self._composer_height - 38, btn_w, 38)

        if not self._html_loaded and self.webview.width > 100:
            self._html_loaded = True
            self.webview.load_html(build_shell_html(self.dark))

    def keyboard_frame_did_change(self, frame):
        # `frame` is in screen coordinates: (x, y, w, h)
        if not frame or frame[3] <= 0:
            new_kb = 0.0
        else:
            screen_h = ui.get_screen_size()[1]
            # Overlap from bottom of screen
            overlap = max(0.0, screen_h - frame[1])
            new_kb = overlap
        if abs(new_kb - self._kb_height) > 1.0:
            self._kb_height = new_kb
            ui.animate(self.layout, duration=0.22)
            self._eval_js("window.scrollTo(0, document.body.scrollHeight);")

    def get_key_commands(self):
        return [
            {"input": "\r", "modifiers": "cmd", "title": "Send Message"},
            {"input": "N", "modifiers": "cmd", "title": "New Chat"},
            {"input": "O", "modifiers": "cmd", "title": "Sessions"},
            {"input": "E", "modifiers": "cmd,shift", "title": "Toggle Self-Edit Mode"},
            {"input": "esc", "modifiers": "", "title": "Dismiss Keyboard"},
        ]

    def key_command(self, sender):
        inp = sender.get("input")
        mods = sender.get("modifiers", "")
        if inp == "\r" and "cmd" in mods:
            if not self._working:
                self._tapped_send_or_stop(None)
        elif inp == "N" and "cmd" in mods:
            self._new_chat(None)
        elif inp == "O" and "cmd" in mods:
            self._open_sessions(None)
        elif inp == "E" and "cmd" in mods and "shift" in mods:
            if not self._working:
                if is_self_edit_mode() and get_previous_workspace():
                    self._exit_self_edit()
                else:
                    self._enter_self_edit()
        elif inp == "esc":
            self.input_tv.end_editing()

    def will_close(self):
        if self._closed:
            return
        self._closed = True
        if self._cancel_event:
            self._cancel_event.set()
        if self.session.turn_count > 0:
            persist_session(self.session)

    def _close_app(self, sender):
        self.will_close()
        container = getattr(self, "_container_view", None)
        if container is not None:
            container.close()
        elif self.navigation_view:
            self.navigation_view.close()
        else:
            self.close()

    # --- Header & Composer Helpers ---

    def _refresh_header(self):
        title = (self.session.display_title or "Agent").strip()
        self.name = title
        self.summary_label.text = self.session.status_line
        model_label = _format_model_pill_label(self.session)
        self.model_btn.title = f"{model_label} ▾"

        if is_self_edit_mode():
            ws_label = format_workspace_path()
            short_label = ws_label.replace("Self-Edit (Agent)", "🛠 Self-Edit")
            if len(short_label) > 28:
                short_label = "…" + short_label[-27:]
            self.ws_btn.title = f"{short_label} ▾"
            self.ws_btn.font = ("<system-bold>", 12)
            self.ws_btn.tint_color = self.colors["accent"]
            self.ws_btn.border_color = self.colors["accent"]
            self.ws_btn.border_width = 1
        else:
            ws_label = format_workspace_path()
            if len(ws_label) > 28:
                ws_label = "…" + ws_label[-27:]
            self.ws_btn.title = f"{ws_label} ▾"
            self.ws_btn.font = ("<system>", 12)
            self.ws_btn.tint_color = self.colors["text"]
            self.ws_btn.border_color = self.colors["border"]
            self.ws_btn.border_width = 1

        if self.width > 0:
            self.layout()

    def _on_composer_changed(self):
        txt = self.input_tv.text or ""
        self.placeholder_lbl.hidden = bool(txt)
        lines = max(1, txt.count("\n") + 1)
        # Approximate wrap lines for narrow screens
        est_chars = max(20, int((self.input_tv.width or 240) / 8.5))
        wrapped = sum(max(1, (len(line) + est_chars - 1) // est_chars) for line in txt.split("\n"))
        target_lines = min(5, max(lines, wrapped))
        target_h = float(max(38, min(116, 18 + target_lines * 20)))
        if abs(target_h - self._composer_height) > 2:
            self._composer_height = target_h
            self.layout()

    def _set_working(self, active: bool, status: str = ""):
        self._working = active
        if active:
            self.spinner.start()
            self.send_btn.title = "Stop"
            self.send_btn.background_color = self.colors["danger"]
            self._eval_js(f"window.setWorking(true, {json.dumps(status or 'Processing...')});")
        else:
            self.spinner.stop()
            self.send_btn.title = "Send"
            self.send_btn.background_color = self.colors["accent"]
            self._eval_js("window.setWorking(false, '');")
        self.layout()

    # --- WebView Bridge ---

    def _on_web_ready(self):
        self._web_ready = True
        pending = self._js_queue[:]
        self._js_queue.clear()
        for js in pending:
            try:
                self.webview.eval_js(js)
            except Exception:
                pass

    def _eval_js(self, js: str):
        if not self._web_ready:
            self._js_queue.append(js)
            return
        try:
            self.webview.eval_js(js)
        except Exception:
            pass

    def _ui(self, fn):
        ui.delay(fn, 0)

    def _handle_web_action(self, url: str):
        parsed = urllib.parse.urlparse(url)
        action = parsed.netloc
        qs = urllib.parse.parse_qs(parsed.query)

        if action == "copy":
            cid = qs.get("cid", [""])[0]
            if cid.isdigit():
                code = self.webview.eval_js(f"window.__codeBlocks[{int(cid)}] || ''")
                clipboard.set(code)
                console.hud_alert("Copied code", "success", 0.9)
        elif action == "open":
            rel_path = qs.get("path", [""])[0]
            if rel_path:
                try:
                    abs_path = safe_path(rel_path)
                    if os.path.isfile(abs_path):
                        editor.open_file(abs_path)
                        console.hud_alert(f"Opened {os.path.basename(abs_path)}", "success", 0.9)
                    else:
                        console.hud_alert("File not found", "error", 1.0)
                except Exception as e:
                    console.hud_alert(str(e)[:40], "error", 1.2)

    # --- Rendering History ---

    def _render_session_history(self, initial_notice: str = None):
        empty_html = (
            "<div id='empty-state' class='empty-state'>"
            "<h3>Pythonista Coding Agent</h3>"
            f"<div>Workspace: <code>{html.escape(format_workspace_path())}</code></div>"
            "<div style='margin-top:6px'>Ask a question, edit files, or type <code>/help</code>.</div>"
            "</div>"
        )
        self._eval_js(f"window.clearChat({json.dumps(empty_html)});")
        if initial_notice:
            self._eval_js(f"window.appendNotice({json.dumps(html.escape(initial_notice))}, 'ok');")
        for item in self.session.history:
            role = item.get("role")
            text = (item.get("text") or "").strip()
            imgs = item.get("images") or []
            if not text and not imgs:
                continue
            if role == "user":
                user_html = _render_user_message_html(text, imgs)
                self._eval_js(f"window.appendUser({json.dumps(user_html)});")
            else:
                asst_html = render_markdown_html(text)
                self._eval_js(f"window.appendAssistant({json.dumps(asst_html)});")

    # --- Image Attachments ---

    def _refresh_attach_strip(self):
        for sub in list(self.attach_strip.subviews):
            self.attach_strip.remove_subview(sub)

        x = 0
        size = 46
        gap = 8
        for idx, img_dict in enumerate(self._pending_images):
            card = ui.View(frame=(x, 2, size, size), corner_radius=8)
            iv = ui.ImageView(
                frame=(0, 0, size, size),
                content_mode=ui.CONTENT_SCALE_ASPECT_FILL,
                corner_radius=8,
                border_color=self.colors["border"],
                border_width=1,
            )
            iv.clips_to_bounds = True
            try:
                raw_bytes = base64.b64decode(img_dict.get("thumb_b64") or img_dict["data"])
                iv.image = ui.Image.from_data(raw_bytes)
            except Exception:
                iv.background_color = self.colors["pill_bg"]
            card.add_subview(iv)

            rm_btn = ui.Button(
                title="✕",
                frame=(size - 18, 0, 18, 18),
                font=("<system-bold>", 10),
                tint_color="white",
                background_color=(0, 0, 0, 0.72),
                corner_radius=9,
            )
            rm_btn.action = lambda s, i=idx: self._remove_pending_image(i)
            card.add_subview(rm_btn)
            self.attach_strip.add_subview(card)
            x += size + gap

        self.attach_strip.content_size = (max(x, 1), 50)
        self.layout()

    def _remove_pending_image(self, index: int):
        if 0 <= index < len(self._pending_images):
            del self._pending_images[index]
            self._refresh_attach_strip()

    def _clear_pending_images(self):
        if self._pending_images:
            self._pending_images.clear()
            self._refresh_attach_strip()

    def _tapped_attach(self, sender):
        if not sender.enabled:
            return
        if self._working:
            ui.in_background(console.hud_alert)("Stop current turn first", "error", 1.0)
            return

        # Keep the source menu in this view. A second modal can fail to
        # present while iOS is still dismissing a modal source chooser.
        self.input_tv.end_editing()
        options = [('Photo Library', 'images'), ('Take Photo', 'camera')] if _HAS_PHOTOS else []
        options += [('Paste from Clipboard', 'clipboard'), ('Pick Image File', 'folder')]
        menu = _AttachmentMenu(self.colors, options, self._chose_attach_source, frame=self.bounds, flex='WH')
        sender.enabled = False
        self.add_subview(menu)

    def _chose_attach_source(self, choice):
        if choice == "Cancel":
            self.attach_btn.enabled = True
        elif choice == 'Photo Library':
            browser = _PhotoBrowser(self.colors, self._photos_chosen, frame=self.bounds, flex='WH')
            self.add_subview(browser)
            browser.load()
        else:
            self._pick_attachment(choice)

    def _photos_chosen(self, assets):
        if assets:
            self._pick_attachment('Photo Library', assets)
        else:
            self.attach_btn.enabled = True

    @ui.in_background
    def _pick_attachment(self, choice, assets=()):
        new_images = []
        def finish():
            if self._closed:
                return
            try:
                if new_images:
                    if choice == 'Photo Library':
                        _photo_stage('Displaying attachment preview')
                    self._pending_images.extend(new_images)
                    self._refresh_attach_strip()
                    if choice == 'Photo Library':
                        _photo_stage('Attachment preview displayed')
            finally:
                self.attach_btn.enabled = True

        try:
            if choice == "Photo Library":
                console.show_activity()
                for idx, asset in enumerate(assets):
                    new_images.append(prepare_photo_asset(asset, label=f"photo_{idx + 1}.jpg", stage=_photo_stage))

            elif choice == "Take Photo":
                pil_img = photos.capture_image()
                if pil_img is None:
                    return
                console.show_activity()
                new_images.append(prepare_pil_image(pil_img, label="camera.jpg"))

            elif choice == "Paste from Clipboard":
                pil_img = clipboard.get_image()
                if pil_img is None:
                    console.hud_alert("No image in clipboard", "error", 1.2)
                    return
                console.show_activity()
                new_images.append(prepare_pil_image(pil_img, label="clipboard.jpg"))

            elif choice == "Pick Image File":
                path = dialogs.pick_document(types=["public.image"])
                if not path:
                    return
                console.show_activity()
                new_images.append(load_image_from_path(path))
        except Exception as e:
            new_images.clear()
            console.hud_alert(f"Image error: {str(e)[:36]}", "error", 1.5)
        finally:
            try:
                console.hide_activity()
            finally:
                if choice == 'Photo Library' and new_images:
                    _photo_stage('Waiting to display attachments')
                _attachment_ui(finish)

    # --- Sending / Running Turns ---

    def _tapped_send_or_stop(self, sender):
        if self._working:
            if self._cancel_event:
                self._cancel_event.set()
                self._eval_js("window.setWorking(true, 'Cancelling...');")
            return

        raw = (self.input_tv.text or "").strip()
        queued_images = list(self._pending_images)
        if not raw and not queued_images:
            return

        self.input_tv.text = ""
        self._composer_height = 42.0
        self._pending_images.clear()
        self._refresh_attach_strip()
        self._on_composer_changed()
        self.input_tv.end_editing()

        if raw.startswith("/") and not queued_images:
            self._handle_slash_command_bg(raw)
            return

        self._start_turn_bg(raw, images=queued_images)

    @ui.in_background
    def _ensure_api_key_bg(self, provider: str) -> bool:
        if get_api_key(provider, required=False):
            return True
        try:
            key = console.password_alert(
                f"{provider.capitalize()} API Key",
                f"Enter your {provider} API key:",
            )
        except Exception:
            key = ""
        if key and key.strip():
            set_api_key(provider, key.strip())
            self._ui(lambda: self._eval_js(
                f"window.appendNotice({json.dumps(f'Saved API key for {provider} in keychain.')}, 'ok');"
            ))
            return True
        self._ui(lambda: self._eval_js(
            f"window.appendNotice({json.dumps(f'No API key set for {provider}. Use Menu → API Keys or /key {provider}.')}, 'warn');"
        ))
        return False

    def _start_turn_bg(self, user_input: str, images: list = None):
        imgs = images or []
        user_html = _render_user_message_html(user_input, imgs)
        self._eval_js(f"window.appendUser({json.dumps(user_html)});")

        cancel_ev = threading.Event()
        self._cancel_event = cancel_ev
        self._set_working(True, f"Calling model ({self.session.active_model_label})...")

        view = self

        class _UICallbacks(TurnCallbacks):
            def on_status(self, message: str):
                view._ui(lambda m=message: view._eval_js(f"window.setWorking(true, {json.dumps(m)});"))

            def on_assistant_text(self, text: str):
                asst_html = render_markdown_html(text)
                view._ui(lambda h=asst_html: view._eval_js(f"window.appendAssistant({json.dumps(h)});"))

            def on_tool_start(self, call_id: str, name: str, args: dict):
                title_html, open_fp = _tool_summary_label(name, args)
                args_html = _format_tool_args_html(name, args)
                view._ui(
                    lambda cid=call_id, t=title_html, ah=args_html, op=open_fp: view._eval_js(
                        f"window.appendToolStart({json.dumps(cid)}, {json.dumps(t)}, {json.dumps(ah)}, {json.dumps(op)});"
                    )
                )

            def on_tool_end(self, call_id: str, name: str, args: dict, result, is_error: bool, duration: float):
                dur_text = f"{duration:.2f}s"
                res_html = _format_tool_result_html(name, result, is_error)
                view._ui(
                    lambda cid=call_id, ok=not is_error, dt=dur_text, rh=res_html: view._eval_js(
                        f"window.updateToolEnd({json.dumps(cid)}, {'true' if ok else 'false'}, {json.dumps(dt)}, {json.dumps(rh)});"
                    )
                )

            def on_pause(self, reason: str, detail: str, step_count: int, next_chunk: int) -> str:
                title = "Possible Loop Detected" if reason.startswith("loop_") else "Agent Checkpoint"
                cont_label = f"Continue (+{next_chunk})" if view._checkpoint_steps else "Continue"
                try:
                    choice = console.alert(
                        title,
                        detail,
                        cont_label,
                        "Wrap Up",
                        "Stop",
                        hide_cancel_button=True,
                    )
                except KeyboardInterrupt:
                    return "stop"
                except Exception:
                    return "wrap_up"
                if choice == 1:
                    msg = (
                        f"Continuing (+{next_chunk} steps)..."
                        if view._checkpoint_steps
                        else "Continuing..."
                    )
                    view._ui(lambda m=msg: view._eval_js(
                        f"window.appendNotice({json.dumps(html.escape(m))}, '');"
                    ))
                    return "continue"
                if choice == 2:
                    return "wrap_up"
                return "stop"

            def on_warning(self, message: str):
                view._ui(lambda m=message: view._eval_js(
                    f"window.appendNotice({json.dumps(html.escape(m))}, 'warn');"
                ))

            def on_error(self, message: str):
                view._ui(lambda m=message: view._eval_js(
                    f"window.appendNotice({json.dumps(html.escape(m))}, 'err');"
                ))

            def on_cancelled(self):
                view._ui(lambda: view._eval_js(
                    "window.appendNotice('Stopped — turn cancelled.', 'warn');"
                ))

            def on_done(self, ok: bool):
                def _finish():
                    view._cancel_event = None
                    view._set_working(False)
                    view._refresh_header()
                view._ui(_finish)

        def _worker():
            if not get_api_key(self.session.provider, required=False):
                # Prompt on background thread via console.password_alert
                try:
                    key = console.password_alert(
                        f"{self.session.provider.capitalize()} API Key",
                        f"Enter your {self.session.provider} API key:",
                    )
                except Exception:
                    key = ""
                if key and key.strip():
                    set_api_key(self.session.provider, key.strip())
                else:
                    self._ui(lambda: (
                        self._eval_js(
                            f"window.appendNotice({json.dumps(f'API key required for {self.session.provider}.')}, 'warn');"
                        ),
                        self._set_working(False),
                    ))
                    return
            run_turn(
                self.session,
                user_input,
                callbacks=_UICallbacks(),
                cancel_event=cancel_ev,
                checkpoint_steps=self._checkpoint_steps,
                images=imgs,
            )

        threading.Thread(target=_worker, daemon=True).start()

    # --- Slash Commands inside UI ---

    @ui.in_background
    def _handle_slash_command_bg(self, cmd: str):
        parts = cmd.strip().split()
        verb = parts[0].lower()

        def notice(msg, kind=""):
            self._ui(lambda: self._eval_js(
                f"window.appendNotice({json.dumps(html.escape(msg))}, {json.dumps(kind)});"
            ))

        if verb == "/help":
            provs = "|".join(PROVIDER_MODELS)
            help_md = (
                "**Commands** (or use the top buttons):\n"
                "- `/self [back]` — switch to Self-Edit mode (agent repo) or return\n"
                "- `/dir [path]` — change workspace directory (supports `@self`)\n"
                "- `/save [name]` — save or rename current session\n"
                "- `/resume [last|#|name]` — resume a saved session\n"
                "- `/model [provider:model|model]` — open model picker or switch directly\n"
                f"- `/provider <{provs}> [model]` — switch provider (`zen` aliases `opencode`, `or` aliases `openrouter`)\n"
                "- `/steps [N|off]` — set checkpoint interval (default 25, or `off`)\n"
                "- `/key <provider|tavily> [key]` — save API key to keychain\n"
                "- `/clear` — start a fresh conversation"
            )
            self._ui(lambda: self._eval_js(
                f"window.appendAssistant({json.dumps(render_markdown_html(help_md))});"
            ))
            return

        if verb in ("/steps", "/checkpoint"):
            if len(parts) < 2:
                cur = (
                    f"every {self._checkpoint_steps} steps"
                    if self._checkpoint_steps
                    else "off (loop detection & Stop button only)"
                )
                notice(f"Tool checkpoint: {cur}. Use `/steps <N>` or `/steps off`.")
                return
            arg = parts[1].strip().lower()
            if arg in ("off", "none", "0", "unlimited", "inf"):
                self._checkpoint_steps = None
                notice("Tool checkpoint disabled (loop detection & Stop button remain active).", "ok")
                return
            if arg in ("default", "reset"):
                self._checkpoint_steps = DEFAULT_CHECKPOINT_STEPS
                notice(f"Tool checkpoint reset to every {self._checkpoint_steps} steps.", "ok")
                return
            try:
                val = int(arg)
                if val < 1:
                    raise ValueError
            except ValueError:
                notice("Usage: /steps <positive_number|off|default>", "warn")
                return
            self._checkpoint_steps = val
            notice(f"Tool checkpoint set to every {val} steps.", "ok")
            return

        if verb in ("/self", "/agent", "/self-edit"):
            arg = parts[1].lower() if len(parts) >= 2 else ""
            if arg in ("back", "exit", "off", "return"):
                self._ui(self._exit_self_edit)
            else:
                self._ui(self._enter_self_edit)
            return

        if verb in ("/dir", "/cd", "/pwd", "/workspace"):
            _, _, arg = cmd.strip().partition(" ")
            arg = arg.strip().strip("\"'")
            if not arg:
                notice(f"Workspace: {format_workspace_path()}")
                return
            try:
                new_ws = set_workspace_root(arg)
                if self.session.turn_count > 0:
                    persist_session(self.session)
                self._ui(self._refresh_header)
                notice(f"Workspace set to: {format_workspace_path(new_ws)}", "ok")
            except Exception as e:
                notice(f"Directory error: {e}", "err")
            return

        if verb == "/save":
            _, _, name = cmd.strip().partition(" ")
            name = name.strip().strip("\"'") or None
            ok, err = persist_session(self.session, name=name)
            if ok:
                self._ui(self._refresh_header)
                notice(f"Saved session '{self.session.display_title}'", "ok")
            else:
                notice(f"Save failed: {err}", "err")
            return

        if verb in ("/resume", "/load"):
            _, _, q = cmd.strip().partition(" ")
            q = q.strip().strip("\"'") or "last"
            data = find_session(q)
            if not data:
                notice(f"No saved session matching '{q}'.", "warn")
                return
            self._ui(lambda: self._apply_session_data(data))
            return

        if verb == "/clear":
            self._ui(lambda: self._new_chat(None))
            return

        if verb == "/provider":
            prov = normalize_provider(parts[1]) if len(parts) >= 2 else ""
            if not prov or prov not in PROVIDER_MODELS:
                notice(f"Usage: /provider <{'|'.join(PROVIDER_MODELS)}> [model]", "warn")
                return
            mod = parts[2] if len(parts) >= 3 else default_model_for_provider(prov)
            self._ui(lambda p=prov, m=mod: self._apply_model_selection(p, m))
            return

        if verb == "/model":
            if len(parts) < 2:
                self._ui(lambda: self._open_model_picker(None))
                return
            arg = parts[1].strip()
            if ":" in arg and normalize_provider(arg.split(":", 1)[0]) in PROVIDER_MODELS:
                prov_raw, mod = arg.split(":", 1)
                prov = normalize_provider(prov_raw)
                target_mod = mod.strip() or default_model_for_provider(prov)
                self._ui(lambda p=prov, m=target_mod: self._apply_model_selection(p, m))
                return
            self._ui(lambda p=self.session.provider, m=arg: self._apply_model_selection(p, m))
            return

        if verb == "/key":
            prov = normalize_provider(parts[1]) if len(parts) >= 2 else ""
            if not prov or prov not in KEY_SERVICES:
                notice(f"Usage: /key <{'|'.join(KEY_SERVICES)}> [api_key]", "warn")
                return
            raw_key = parts[2].strip() if len(parts) >= 3 else ""
            if not raw_key:
                try:
                    raw_key = console.password_alert(f"{prov.capitalize()} API Key", f"Enter your {prov} API key:")
                except Exception:
                    raw_key = ""
            if raw_key:
                set_api_key(prov, raw_key)
                notice(f"Saved API key for '{prov}' in keychain.", "ok")
            else:
                notice("Cancelled — API key unchanged.", "warn")
            return

        notice(f"Unknown command '{verb}'. Type /help for commands.", "warn")

    # --- Navigation & Picker Actions ---

    def _open_sessions(self, sender):
        if self._working:
            console.hud_alert("Stop current turn first", "error", 1.0)
            return
        if self.session.turn_count > 0:
            persist_session(self.session)
        sv = SessionsListView(
            current_session_id=self.session.session_id,
            on_select=self._resume_from_meta,
            on_new=lambda: self._new_chat(None),
        )
        if self.navigation_view:
            self.navigation_view.push_view(sv)
        else:
            sv.present("sheet")

    def _resume_from_meta(self, meta: dict):
        try:
            data = load_session_file(meta["_filepath"])
            self._apply_session_data(data)
        except Exception as e:
            console.hud_alert(f"Load failed: {e}", "error", 1.4)

    def _apply_session_data(self, data: dict):
        incoming_id = data.get("id")
        if self.session.turn_count > 0 and incoming_id != self.session.session_id:
            persist_session(self.session)
        self._clear_pending_images()
        self.session.load_from_dict(data)
        _, _, ws_warn = restore_session_workspace(data)
        self._refresh_header()
        turns = self.session.turn_count
        turn_lbl = "1 turn" if turns == 1 else f"{turns} turns"
        ws_part = f" · {format_workspace_path()}"
        warn_part = f" ({ws_warn})" if ws_warn else ""
        self._render_session_history(
            initial_notice=f"Resumed '{self.session.display_title}' ({turn_lbl}{ws_part}){warn_part}"
        )

    def _new_chat(self, sender):
        if self._working:
            console.hud_alert("Stop current turn first", "error", 1.0)
            return
        if self.session.turn_count > 0:
            persist_session(self.session)
        self._clear_pending_images()
        self.session.reset()
        self._refresh_header()
        self._render_session_history(initial_notice="Started a new conversation.")

    def _enter_self_edit(self):
        if self._working:
            console.hud_alert("Stop current turn first", "error", 1.0)
            return
        already = is_self_edit_mode() and os.path.realpath(get_workspace_root()) == AGENT_DIR
        enter_self_edit_mode()
        if self.session.turn_count > 0:
            persist_session(self.session)
        self._refresh_header()
        prev = get_previous_workspace()
        if already:
            msg = "Already in Self-Edit mode (Agent Repo)."
        elif prev:
            msg = f"Entered Self-Edit mode (Agent Repo). Use '/self back' to return to {format_workspace_path(prev)}."
        else:
            msg = "Entered Self-Edit mode (Agent Repo)."
        self._eval_js(f"window.appendNotice({json.dumps(html.escape(msg))}, 'ok');")

    def _exit_self_edit(self):
        if self._working:
            console.hud_alert("Stop current turn first", "error", 1.0)
            return
        try:
            new_ws = exit_self_edit_mode()
            if self.session.turn_count > 0:
                persist_session(self.session)
            self._refresh_header()
            msg = f"Returned to workspace: {format_workspace_path(new_ws)}"
            self._eval_js(f"window.appendNotice({json.dumps(html.escape(msg))}, 'ok');")
        except ValueError:
            self._eval_js(
                "window.appendNotice('No previous workspace to return to. Tap the workspace bar to pick one.', 'warn');"
            )

    @ui.in_background
    def _pick_workspace(self, sender):
        if self._working:
            console.hud_alert("Stop current turn first", "error", 1.0)
            return
        current_ws = get_workspace_root()
        in_self = is_self_edit_mode(current_ws)
        prev_ws = get_previous_workspace()

        items = []
        if in_self:
            items.append("✓ Self-Edit Agent (current)")
            if prev_ws:
                items.append(f"↩ Return to {format_workspace_path(prev_ws)}")
        else:
            items.append("🛠 Self-Edit Agent (Agent Repo)")

        items.append("📁 Standalone Projects...")
        items.append("+ Create New Folder...")
        if current_ws != DOCUMENTS_ROOT:
            items.append(".. (Parent directory)")

        rel_dirs = _list_available_dirs(DOCUMENTS_ROOT, max_depth=3)
        for d in rel_dirs:
            full = DOCUMENTS_ROOT if d == "." else os.path.join(DOCUMENTS_ROOT, d)
            if os.path.realpath(full) == AGENT_DIR:
                continue
            items.append("~/Documents" if d == "." else f"~/Documents/{d}")

        choice = dialogs.list_dialog("Select Workspace", items)
        if not choice:
            return
        try:
            if choice.startswith("✓ Self-Edit Agent"):
                if os.path.realpath(current_ws) != AGENT_DIR:
                    self._ui(self._enter_self_edit)
                return
            if choice.startswith("🛠 Self-Edit Agent"):
                self._ui(self._enter_self_edit)
                return
            if choice.startswith("↩ Return to "):
                self._ui(self._exit_self_edit)
                return
            if choice == "📁 Standalone Projects...":
                os.makedirs(PROJECTS_ROOT, exist_ok=True)
                existing = sorted(
                    d for d in os.listdir(PROJECTS_ROOT)
                    if os.path.isdir(os.path.join(PROJECTS_ROOT, d)) and not d.startswith(".")
                )
                proj = dialogs.list_dialog("Standalone Projects", ["+ New Project..."] + existing)
                if not proj:
                    return
                if proj == "+ New Project...":
                    name = console.input_alert("New Project", "Enter project folder name:", "", "Create").strip()
                    if not name:
                        return
                    target = os.path.join(PROJECTS_ROOT, name)
                    os.makedirs(target, exist_ok=True)
                else:
                    target = os.path.join(PROJECTS_ROOT, proj)
                new_ws = set_workspace_root(target)
            elif choice == "+ Create New Folder...":
                folder = console.input_alert("New Workspace Folder", "Relative to current workspace:", "", "Create").strip()
                if not folder:
                    return
                target = os.path.join(current_ws, folder)
                os.makedirs(target, exist_ok=True)
                new_ws = set_workspace_root(target)
            elif choice.startswith(".."):
                new_ws = set_workspace_root("..")
            else:
                new_ws = set_workspace_root(choice)
            if self.session.turn_count > 0:
                persist_session(self.session)
            self._ui(lambda: (
                self._refresh_header(),
                self._eval_js(
                    f"window.appendNotice({json.dumps('Workspace: ' + html.escape(format_workspace_path(new_ws)))}, 'ok');"
                ),
            ))
        except Exception as e:
            console.hud_alert(str(e)[:45], "error", 1.4)

    def _open_model_picker(self, sender):
        if self._working:
            console.hud_alert("Stop current turn first", "error", 1.0)
            return
        pv = ModelPickerView(
            current_provider=self.session.provider,
            current_model=self.session.model,
            on_select=self._apply_model_selection,
        )
        if self.navigation_view:
            self.navigation_view.push_view(pv)
        else:
            pv.present("sheet")

    def _apply_model_selection(self, provider: str, model: str):
        norm_prov = normalize_provider(provider)
        target_model = (model or "").strip() or default_model_for_provider(norm_prov)
        if norm_prov == self.session.provider and target_model == self.session.model:
            return

        if norm_prov != self.session.provider:
            if self.session.turn_count > 0:
                persist_session(self.session)
            self.session.set_provider(norm_prov, target_model)
            self._refresh_header()
            self._render_session_history(
                initial_notice=f"Switched to {self.session.active_model_label} (fresh chat)"
            )
            self._ensure_api_key_bg(norm_prov)
        else:
            self.session.set_model(target_model)
            self._refresh_header()
            self._eval_js(
                f"window.appendNotice({json.dumps('Model: ' + html.escape(self.session.active_model_label))}, 'ok');"
            )
            self._ensure_api_key_bg(norm_prov)

    @ui.in_background
    def _open_menu(self, sender):
        in_self = is_self_edit_mode()
        prev_ws = get_previous_workspace()
        if in_self and prev_ws:
            self_item = f"↩ Exit Self-Edit ({format_workspace_path(prev_ws)})"
        elif in_self:
            self_item = "✓ Self-Edit Mode (Active)"
        else:
            self_item = "🛠 Self-Edit Agent"

        choice = dialogs.list_dialog(
            "Agent Menu",
            [
                self_item,
                "Switch Workspace",
                "Select Model",
                "Rename Session",
                "Manage API Keys",
                "Copy Conversation Markdown",
                "New Chat",
            ],
        )
        if not choice:
            return
        if choice == "🛠 Self-Edit Agent":
            self._ui(self._enter_self_edit)
        elif choice.startswith("↩ Exit Self-Edit"):
            self._ui(self._exit_self_edit)
        elif choice == "✓ Self-Edit Mode (Active)":
            if os.path.realpath(get_workspace_root()) != AGENT_DIR:
                self._ui(self._enter_self_edit)
            else:
                console.hud_alert("Already in Self-Edit mode", "success", 0.9)
        elif choice == "Rename Session":
            try:
                new_name = console.input_alert(
                    "Rename Session",
                    "Enter a title for this session:",
                    self.session.name or self.session.display_title,
                    "Save",
                ).strip()
            except Exception:
                return
            if new_name:
                persist_session(self.session, name=new_name)
                self._ui(self._refresh_header)
                console.hud_alert("Renamed", "success", 0.9)
        elif choice == "Manage API Keys":
            prov = dialogs.list_dialog("Select API Key", list(KEY_SERVICES))
            if not prov:
                return
            try:
                key = console.password_alert(f"{prov.capitalize()} API Key", f"Enter API key for {prov}:")
            except Exception:
                return
            if key and key.strip():
                set_api_key(prov, key.strip())
                console.hud_alert(f"Saved {prov} key", "success", 0.9)
        elif choice == "Copy Conversation Markdown":
            lines = [f"# {self.session.display_title}\n"]
            for item in self.session.history:
                role = "You" if item.get("role") == "user" else "Agent"
                lines.append(f"## {role}\n\n{item.get('text', '')}\n")
            clipboard.set("\n".join(lines))
            console.hud_alert("Copied transcript", "success", 0.9)
        elif choice == "Select Model":
            self._ui(lambda: self._open_model_picker(None))
        elif choice == "Switch Workspace":
            self._pick_workspace(None)
        elif choice == "New Chat":
            self._ui(lambda: self._new_chat(None))


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------

class _AgentContainerView(ui.View):
    """Wraps ui.NavigationView (not subclassable in Pythonista) to forward lifecycle events."""

    def __init__(self, chat_view):
        super().__init__()
        self._chat_view = chat_view
        self.name = "Pythonista Agent"
        self.background_color = chat_view.background_color
        self.nav = ui.NavigationView(chat_view)
        self.nav.bar_tint_color = chat_view.colors["bar_bg"]
        self.nav.title_color = chat_view.colors["text"]
        self.nav.tint_color = chat_view.colors["accent"]
        self.nav.frame = self.bounds
        self.nav.flex = "WH"
        self.add_subview(self.nav)
        chat_view._container_view = self

    def keyboard_frame_did_change(self, frame):
        if self._chat_view is not None:
            self._chat_view.keyboard_frame_did_change(frame)

    def get_key_commands(self):
        if self._chat_view is not None:
            return self._chat_view.get_key_commands()
        return []

    def key_command(self, sender):
        if self._chat_view is not None:
            self._chat_view.key_command(sender)

    def will_close(self):
        if self._chat_view is not None:
            self._chat_view.will_close()


def launch_ui(
    default_provider: str = "gemini",
    default_model: str = None,
    initial_dir: str = None,
    resume: str = None,
    style: str = None,
):
    """Launches the hybrid native + WebView Pythonista Agent UI."""
    session = AgentSession(provider=default_provider, model=default_model)

    if initial_dir:
        try:
            set_workspace_root(initial_dir)
        except Exception:
            pass
    else:
        try:
            os.chdir(get_workspace_root())
        except OSError:
            pass

    data, recovery_notice = startup_recovery(resume, initial_dir)
    resume_notice = None
    if resume and data is None:
        if resume in ("--pick", "-p", "pick"):
            saved = list_sessions()
            if saved:
                labels = []
                for i, m in enumerate(saved[:30]):
                    ws_lbl = m.get("workspace_label") or ""
                    ws_part = f" · {ws_lbl}" if ws_lbl else ""
                    labels.append(
                        f"{i + 1}. {m.get('title', m.get('id'))} ({format_relative_time(m.get('updated_at'))}{ws_part})"
                    )
                pick = dialogs.list_dialog("Resume Session", labels)
                if pick:
                    idx = labels.index(pick)
                    data = load_session_file(saved[idx]["_filepath"])
        else:
            data = find_session(resume)

    if data:
        session.load_from_dict(data)
        _, _, ws_warn = restore_session_workspace(data)
        ws_part = f" · {format_workspace_path()}"
        warn_part = f" ({ws_warn})" if ws_warn else ""
        resume_notice = f"Resumed '{session.display_title}'{ws_part}{warn_part}"

    if recovery_notice:
        resume_notice = recovery_notice + (' ' + resume_notice if resume_notice else '')

    chat_view = AgentChatView(session, initial_resume_notice=resume_notice)
    container = _AgentContainerView(chat_view)

    if style is None:
        # Use 'panel' on iPad-sized screens (sits alongside editor), 'full_screen' on iPhone
        sw = ui.get_screen_size()[0]
        style = "panel" if sw >= 700 else "full_screen"

    container.present(style=style, hide_title_bar=True)
    return container


if __name__ == "__main__":
    launch_ui()
