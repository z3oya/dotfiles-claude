#!/usr/bin/env python3
"""PostToolUse hook (Bash + PowerShell): hint grep → rg. prefer-* series;
fires on every matching command (message is two short lines, no quota).
Idles when USER_HOOKS_CLI_TOOL_USE_RG is explicitly off ({0,false,off,no})."""

import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "lib" / "py"))
import hooklib

# switch: USER_HOOKS_CLI_TOOL_USE_RG, off = {0,false,off,no}.
if os.environ.get("USER_HOOKS_CLI_TOOL_USE_RG", "").strip().lower() in {"0", "false", "off", "no"}:
    sys.exit(0)

ANCHORS = "(" + hooklib.CMD_ANCHOR_SUDO + "|" + hooklib.CMD_WRAPPER + ")"
PATTERN = ANCHORS + "grep" + hooklib.CMD_TRAIL
MESSAGE = ("Prefer rg instead of grep.\n"
           '  grep -rn "foo" .  →  rg -n "foo"')

hook_input, command = hooklib.read_hook_command()

if shutil.which("rg") \
        and hooklib.compile_pattern(PATTERN, ignorecase=True).search(command):
    hooklib.emit_post_tool_context(MESSAGE)
