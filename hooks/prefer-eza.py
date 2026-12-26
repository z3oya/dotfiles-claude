#!/usr/bin/env python3
"""PostToolUse hook (Bash + PowerShell): hint ls → eza. prefer-* series;
fires on every matching command (message is two short lines, no quota).
Idles when USER_HOOKS_CLI_TOOL_USE_EZA is explicitly off ({0,false,off,no})."""

import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "lib" / "py"))
import hooklib

# switch: USER_HOOKS_CLI_TOOL_USE_EZA, off = {0,false,off,no}.
if os.environ.get("USER_HOOKS_CLI_TOOL_USE_EZA", "").strip().lower() in {"0", "false", "off", "no"}:
    sys.exit(0)

ANCHORS = "(" + hooklib.CMD_ANCHOR_SUDO + "|" + hooklib.CMD_WRAPPER + ")"
PATTERN = ANCHORS + "ls" + hooklib.CMD_TRAIL
MESSAGE = ("Prefer eza instead of ls.\n"
           "  ls -la  →  eza -la")

hook_input, command = hooklib.read_hook_command()

if shutil.which("eza") \
        and hooklib.compile_pattern(PATTERN, ignorecase=True).search(command):
    hooklib.emit_post_tool_context(MESSAGE)
