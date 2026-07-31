#!/usr/bin/env python3
# Status line: custom prompt style (user@host - path) plus color-coded
# usage bars for context window, 5-hour rate limit, and 7-day rate limit.
# Each rate-limit bar also shows its local reset time, and arms a detached
# background waiter that fires a Windows toast at the moment that window
# rolls over -- no focus or keystroke needed, and deduped across every open
# session. On non-Windows the spawn fails silently -- bars still work.
#
# Note: Claude Code's statusline JSON does not expose a per-model (e.g.
# Fable-only) limit -- there is no such thing. Per Anthropic's docs there is
# one unified usage pool shared by all models; pricier models just drain it
# faster per token. The five_hour/seven_day windows below are the complete
# limit structure. See:
# https://github.com/anthropics/claude-code/issues/27915
# https://github.com/anthropics/claude-code/issues/34074

import getpass
import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime

# Windows Python defaults stdio to the console codepage (e.g. cp1252),
# which can't encode the box-drawing/block characters used below.
for stream in (sys.stdin, sys.stdout):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8")

try:
    data = json.load(sys.stdin)
except Exception:
    data = {}

# getpass/socket (not `whoami`/`hostname` subprocesses) so the name comes
# back as plain "Administrator", not System32 whoami's "DOMAIN\Administrator".
user = getpass.getuser() or "user"
host = socket.gethostname() or "host"
path = (data.get("workspace") or {}).get("current_dir", "")

ESC = "\033"
C_USER = f"{ESC}[1;97m"
C_PATH = f"{ESC}[1;95m"
C_ARROW = f"{ESC}[1;96m"
C_GREEN = f"{ESC}[1;92m"
C_YELLOW = f"{ESC}[1;93m"
C_RED = f"{ESC}[1;91m"
C_DIM = f"{ESC}[2;37m"
RESET = f"{ESC}[0m"

BAR_WIDTH = 10

STATE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "statusline-state.json")
NOTIFY_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "notify-toast.ps1")


def color_for(pct):
    if pct >= 90:
        return C_RED
    if pct >= 70:
        return C_YELLOW
    return C_GREEN


def bar(pct):
    filled = max(0, min(BAR_WIDTH, int(pct * BAR_WIDTH / 100)))
    return "[" + "█" * filled + "·" * (BAR_WIDTH - filled) + "]"


def format_reset(epoch):
    if not epoch:
        return None
    dt = datetime.fromtimestamp(epoch)
    now_dt = datetime.now()
    clock = dt.strftime("%H:%M")
    if dt.date() == now_dt.date():
        return clock
    return f"{dt.strftime('%a')} {clock}"


def segment(label, pct, reset_epoch):
    if pct is None:
        return f"{C_DIM}{label} --{RESET}"
    c = color_for(pct)
    reset_str = format_reset(reset_epoch)
    reset_part = f" {C_DIM}↻  {reset_str}{RESET}" if reset_str else ""
    return f"{c}{label}{bar(pct)}{int(pct)}%{RESET}{reset_part}"


def load_state():
    try:
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(state):
    try:
        with open(STATE_PATH, "w", encoding="utf-8") as f:
            json.dump(state, f)
    except Exception:
        pass


def schedule_reset_toast(state, key, label, resets_at):
    """Arm a detached waiter that toasts the moment the window rolls over.

    The status line only runs when Claude Code renders, so checking the clock
    here would delay the toast until you next touched a window. Instead we
    hand the future reset time to a background process and let it sleep.

    Every open session arms one, but they all share a mutex key derived from
    the reset time, so the user sees exactly one toast (see notify-toast.ps1).

    ponytail: the waiter dies with a logoff/reboot and that reset goes
    unannounced. Register a scheduled task instead if that ever matters.
    """
    if not resets_at or state.get(key) == resets_at or time.time() >= resets_at:
        return
    state[key] = resets_at
    if os.environ.get("CLAUDE_STATUSLINE_NO_NOTIFY"):
        return
    try:
        # Detached so closing the terminal that spawned it doesn't take the
        # pending notification down with it.
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        subprocess.Popen(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy", "Bypass",
                "-WindowStyle", "Hidden",
                "-File", NOTIFY_SCRIPT,
                "-Title", "Claude Code usage reset",
                "-Message", f"Your {label} usage limit has reset -- fresh quota is available.",
                "-AtEpoch", str(resets_at),
                "-Once", f"ClaudeReset-{key}-{resets_at}",
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=flags,
        )
    except Exception:
        pass


ctx_pct = (data.get("context_window") or {}).get("used_percentage")
rate = data.get("rate_limits") or {}
five_h = rate.get("five_hour") or {}
seven_d = rate.get("seven_day") or {}
five_h_pct = five_h.get("used_percentage")
seven_d_pct = seven_d.get("used_percentage")
five_h_reset = five_h.get("resets_at")
seven_d_reset = seven_d.get("resets_at")

state = load_state()
schedule_reset_toast(state, "five_hour", "5-hour", five_h_reset)
schedule_reset_toast(state, "seven_day", "7-day", seven_d_reset)
save_state(state)

# Label the context bar with the model actually running this session (e.g.
# "Fable", "Sonnet", "Opus") instead of a generic "ctx" -- this bar is that
# model's context-window fill, not a usage quota (there's no per-model quota;
# see the note at the top of this file).
model_label = (data.get("model") or {}).get("display_name") or "ctx"

line1 = f"{C_USER}┌─[{user}@{host}]─[{C_PATH}{path}{C_USER}]{RESET} {C_ARROW}╼{RESET}"

segments = [
    segment(model_label, ctx_pct, None),
    segment("5h", five_h_pct, five_h_reset),
    segment("7d", seven_d_pct, seven_d_reset),
]

line2 = f"{C_ARROW}└─{RESET} " + f" {C_ARROW}│{RESET} ".join(segments)

print(line1)
print(line2, end="")
