#!/usr/bin/env python3
"""SessionStart hook: inject a one-shot environment snapshot — which common
CLI tools are installed and what console/shell layout this machine has — so
commands are written for the right shell and never reach for missing tools.
Re-injecting on resume/clear/compact is deliberate: after a context loss the
snapshot is gone with it. Any failure exits 0 silently; a session must never
start with a hook error."""

import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "lib" / "py"))
import hooklib

TOOLS = [
    "git", "gh", "jq", "yq", "rg", "fd", "fzf", "bat", "eza", "delta",
    "just", "uv", "uvx", "make", "cmake", "curl", "wget", "sqlite3",
    "ffmpeg", "python", "node", "npm", "npx", "pnpm", "yarn", "bun",
    "deno", "cargo", "go", "docker", "kubectl", "terraform",
]

GIT_BASH_PATHS = (
    r"C:\Program Files\Git\bin\bash.exe",
    r"C:\Program Files (x86)\Git\bin\bash.exe",
)


def find_git_bash() -> str | None:
    """Git-bash location: standard installs live in Program Files, scoop
    installs under <scoop>\\apps\\git\\current\\bin — <scoop> is two levels
    above the shims dir that `which git` hits (case/EXT differences make a
    string replace unreliable, so rebuild from the directory)."""
    hit = next((p for p in GIT_BASH_PATHS if os.path.exists(p)), None)
    if hit:
        return hit
    git = shutil.which("git")
    if git and "scoop" in git.lower():
        scoop_root = os.path.dirname(os.path.dirname(os.path.abspath(git)))
        candidate = os.path.join(
            scoop_root, "apps", "git", "current", "bin", "bash.exe")
        if os.path.exists(candidate):
            return candidate
    return None


def which_outside_venv(name: str) -> str | None:
    """`uv run` puts the project .venv first on PATH, so which() would report
    the venv's interpreter instead of what tool shells resolve. Rescan PATH
    skipping .venv dirs."""
    hit = shutil.which(name)
    if hit is None or ".venv" not in hit.lower():
        return hit
    for d in os.environ.get("PATH", "").split(os.pathsep):
        if ".venv" in d.lower() or not d.strip():
            continue
        for ext in (".exe", ".cmd", ".bat", ""):
            cand = os.path.join(d, name + ext)
            if os.path.isfile(cand):
                return cand
    return None


def detect_windows() -> list[str]:
    lines = []
    ver = platform.win32_ver()
    lines.append(f"OS: Windows {ver[0]} ({ver[1]}), {platform.machine()}")

    # Enumerate every console that exists, with the exact path — the model
    # picks the right syntax from facts instead of guessing the default.
    shells = []
    comspec = os.environ.get("COMSPEC")
    if comspec:
        shells.append(f"cmd={comspec}")
    ps51 = shutil.which("powershell")
    if ps51:
        shells.append(f"powershell5.1={ps51}")
    pwsh7 = shutil.which("pwsh")
    if pwsh7:
        shells.append(f"pwsh7={pwsh7}")
    git_bash = find_git_bash()
    if git_bash:
        shells.append(f"git-bash={git_bash}")
    distros = wsl_distros()
    if distros:
        shells.append("wsl=available (distros: " + ", ".join(distros) + ")")
    elif shutil.which("wsl"):
        shells.append("wsl=available (distros unknown)")
    lines.append("Shells: " + " | ".join(shells))

    # What a bare `bash` / `python` actually resolves to — the two traps that
    # produce wrong-shell commands and Store-stub failures on Windows.
    gotchas = []
    bash = shutil.which("bash")
    if bash:
        system_root = os.environ.get("SystemRoot", r"C:\Windows").lower()
        if bash.lower().startswith(system_root):
            gotchas.append(f"`bash` resolves to {bash} = WSL launcher, NOT git-bash")
        elif git_bash and os.path.normpath(bash) == os.path.normpath(git_bash):
            gotchas.append(f"`bash` resolves to git-bash ({bash})")
        else:
            gotchas.append(f"`bash` resolves to {bash}")
    py = which_outside_venv("python")
    stub = os.path.exists(os.path.join(
        os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WindowsApps", "python.exe"))
    if py and "windowsapps" in py.lower():
        gotchas.append("`python` is the Microsoft Store stub — use `uv run python`")
    elif py and stub:
        gotchas.append(
            f"`python` resolves to {py} in the hook process, but a WindowsApps "
            "stub also sits in PATH (tool shells may hit the stub first) — prefer `uv run python`")
    if gotchas:
        lines.append("Gotchas: " + "; ".join(gotchas))

    # How the host app was launched (weak signal, labeled as a hint), plus
    # Claude Code's explicit defaultShell when its settings are readable.
    hints = []
    if os.environ.get("MSYSTEM"):
        hints.append(f"host chain via git-bash ({os.environ['MSYSTEM']})")
    if os.environ.get("WSL_DISTRO_NAME"):
        hints.append(f"host chain via WSL ({os.environ['WSL_DISTRO_NAME']})")
    if r"PowerShell\7" in os.environ.get("PSModulePath", ""):
        hints.append("pwsh 7 in host chain")
    try:
        cc = json.loads((Path.home() / ".claude" / "settings.json")
                        .read_text(encoding="utf-8"))
        ds = cc.get("defaultShell")
        if ds:
            hints.append(f"Claude Code defaultShell={ds}")
    except (OSError, ValueError):
        pass
    if hints:
        lines.append("Host hints: " + "; ".join(hints))
    return lines


def wsl_distros() -> list[str]:
    """Registered WSL distro names. wsl.exe emits UTF-16LE on redirect (some
    builds UTF-8) — sniff the high zero bytes before decoding. timeout=3
    keeps a cold wsl service within the 5s hook budget."""
    try:
        r = subprocess.run(["wsl.exe", "--list", "--quiet"],
                           capture_output=True, timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        return []
    data = r.stdout
    if data.startswith(b"\xff\xfe") or (len(data) > 1 and data[1] == 0):
        text = data.decode("utf-16-le", errors="replace")
    else:
        text = data.decode("utf-8", errors="replace")
    return [x.strip() for x in text.splitlines() if x.strip()]


def linux_kind() -> str:
    """Native Linux vs WSL, with generation. /proc/version is the ground
    truth: WSL2 kernels carry 'WSL2' in the version string, WSL1 ships a
    4.4-microsoft kernel; WSL_DISTRO_NAME alone can be missing when the
    process was spawned without the WSL default env."""
    distro = os.environ.get("WSL_DISTRO_NAME", "")
    try:
        with open("/proc/version", encoding="utf-8", errors="replace") as f:
            proc_version = f.read().lower()
    except OSError:
        proc_version = ""
    if "wsl2" in proc_version:
        gen = "WSL2"
    elif "microsoft" in proc_version:
        gen = "WSL1"
    else:
        gen = ""
    if gen and distro:
        return f"{gen} (distro: {distro})"
    if gen:
        return gen
    if distro:
        return f"WSL (distro: {distro})"
    if os.path.exists("/proc/sys/fs/binfmt_misc/WSLInterop"):
        return "WSL (interop present)"
    return "native"


def detect_unix() -> list[str]:
    system = platform.system()
    if system == "Darwin":
        return [f"OS: macOS {platform.mac_ver()[0]}"]
    lines = [f"OS: Linux — {linux_kind()}"]
    shell = os.environ.get("SHELL")
    if shell:
        lines.append(f"Shell: {shell}")
    return lines


def main() -> None:
    hooklib.read_hook_input()

    lines = ["[session env]"]
    if platform.system() == "Windows":
        lines += detect_windows()
    else:
        lines += detect_unix()

    found = [t for t in TOOLS if shutil.which(t)]
    missing = [t for t in TOOLS if t not in found]
    lines.append("Tools available: " + (", ".join(found) if found else "(none)"))
    lines.append("Tools missing: " + (", ".join(missing) if missing else "(none)"))

    hooklib.emit_session_start_context("\n".join(lines))


if __name__ == "__main__":
    main()
