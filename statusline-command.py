#!/usr/bin/env python3
# Status line: custom prompt style (user@host - path) plus color-coded
# usage bars for context window, 5-hour rate limit, and 7-day rate limit.
# Each rate-limit bar also shows its local reset time, and fires a Windows
# toast notification the first time we observe that a window has rolled
# over (resets_at moved to a new value after the old one passed). On
# non-Windows the notification call fails silently -- bars still work.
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


def notify_windows(title, message):
    try:
        creationflags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        subprocess.Popen(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy", "Bypass",
                "-WindowStyle", "Hidden",
                "-File", NOTIFY_SCRIPT,
                "-Title", title,
                "-Message", message,
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
        )
    except Exception:
        pass


def check_reset_and_notify(state, key, label, resets_at):
    """Detect a rollover to a new reset window and fire a toast once per rollover.

    This only runs when the statusline itself is invoked (i.e. while Claude
    Code is actively in use) -- there's no background watcher, so a reset
    that happens while you're away won't notify until the next turn.
    """
    if resets_at is None:
        return
    entry = state.get(key) or {}
    if entry.get("resets_at") != resets_at:
        entry = {"resets_at": resets_at, "notified": False}
    if not entry.get("notified") and time.time() >= resets_at:
        notify_windows(
            "Claude Code usage reset",
            f"Your {label} usage limit has reset -- fresh quota is available.",
        )
        entry["notified"] = True
    state[key] = entry


ctx_pct = (data.get("context_window") or {}).get("used_percentage")
rate = data.get("rate_limits") or {}
five_h = rate.get("five_hour") or {}
seven_d = rate.get("seven_day") or {}
five_h_pct = five_h.get("used_percentage")
seven_d_pct = seven_d.get("used_percentage")
five_h_reset = five_h.get("resets_at")
seven_d_reset = seven_d.get("resets_at")

state = load_state()
check_reset_and_notify(state, "five_hour", "5-hour", five_h_reset)
check_reset_and_notify(state, "seven_day", "7-day", seven_d_reset)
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
