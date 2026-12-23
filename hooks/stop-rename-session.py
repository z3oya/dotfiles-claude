#!/usr/bin/env python3
"""Stop hook: every N completed turns, ask Claude to re-evaluate the session
title in a fixed format and rename itself via
`claude -p --resume <sid> "/rename <title>"` (local command, zero API cost).

State lives under <state_root>/rename-session/<sid>.json. A custom title that
changes outside a pending hook-issued rename is treated as a manual rename:
manual=true stops further auto-renames for that session.

Env:
  USER_HOOKS_RENAME_SESSION              off = {0,false,off,no} (unset = on)
  USER_HOOKS_RENAME_SESSION_INTERVAL     every N completed turns (default 5)
  USER_HOOKS_RENAME_SESSION_FORMAT       required title format
  USER_HOOKS_RENAME_SESSION_MAXLEN       max title length (default 60)
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "lib" / "py"))
import hooklib

MARKER = "RENAME_REVIEW_HINT"
DEFAULT_FORMAT = "[<模块>] <主题> · <状态>"

if os.environ.get("USER_HOOKS_RENAME_SESSION", "").strip().lower() in {"0", "false", "off", "no"}:
    sys.exit(0)

hook_input = hooklib.read_hook_input()
sid = hooklib.get_session_id()
if not sid or sid == "unknown":
    sys.exit(0)


def env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, "").strip() or default)
    except ValueError:
        return default


interval = max(1, env_int("USER_HOOKS_RENAME_SESSION_INTERVAL", 5))
fmt = os.environ.get("USER_HOOKS_RENAME_SESSION_FORMAT", "").strip() or DEFAULT_FORMAT
maxlen = max(8, env_int("USER_HOOKS_RENAME_SESSION_MAXLEN", 60))

state_dir = hooklib.get_state_root() / "rename-session"
state_dir.mkdir(parents=True, exist_ok=True)
state_file = state_dir / f"{sid}.json"
try:
    loaded = json.loads(state_file.read_text(encoding="utf-8"))
    st = loaded if isinstance(loaded, dict) else {}
except (OSError, json.JSONDecodeError):
    st = {}

count = st["count"] if isinstance(st.get("count"), int) else 0
prev_title = st["prevTitle"] if isinstance(st.get("prevTitle"), str) else ""
expected = st.get("expectedRename") is True
manual = st.get("manual") is True
initialized = st.get("initialized") is True


def latest_custom_title(transcript_path: str) -> str:
    if not transcript_path:
        return ""
    try:
        with open(transcript_path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            fh.seek(max(0, size - 512 * 1024))
            data = fh.read().decode("utf-8", errors="replace")
    except OSError:
        return ""
    title = ""
    for line in data.splitlines():
        if '"custom-title"' not in line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if rec.get("type") == "custom-title" and isinstance(rec.get("customTitle"), str) and rec["customTitle"]:
            title = rec["customTitle"]
    return title


def save() -> None:
    payload = json.dumps(
        {
            "count": count,
            "prevTitle": prev_title,
            "expectedRename": expected,
            "manual": manual,
            "initialized": initialized,
        },
        ensure_ascii=False,
    )
    tmp = state_file.with_name(f"{state_file.name}.tmp.{os.getpid()}")
    try:
        tmp.write_text(payload, encoding="utf-8")
        os.replace(tmp, state_file)
    except OSError:
        pass


current = latest_custom_title(str(hook_input.get("transcript_path") or ""))
if not initialized:
    prev_title = current
    initialized = True
elif current != prev_title:
    if expected:
        expected = False
    else:
        manual = True
    prev_title = current

# Continuation triggered by this hook: do not count or re-trigger.
if hook_input.get("stop_hook_active"):
    save()
    sys.exit(0)
# Normal new turn ended: a pending rename that did not happen is dropped.
if expected:
    expected = False

count += 1
if manual or count % interval != 0:
    save()
    sys.exit(0)

hint = (
    f"{MARKER}: 请根据当前对话重新评估本会话标题，严格按照格式 {fmt} 生成"
    f"（单行，不超过 {maxlen} 个字符，不含引号、换行或额外说明）。只描述会话主题与当前进展。"
    "然后用 Bash 执行重命名（把 <标题> 替换为你的标题，保持双引号）：\n"
    f'claude -p --resume {sid} "/rename <标题>"'
)
expected = True
save()
print(
    json.dumps(
        {"hookSpecificOutput": {"hookEventName": "Stop", "additionalContext": hint}},
        ensure_ascii=False,
        separators=(",", ":"),
    )
)
