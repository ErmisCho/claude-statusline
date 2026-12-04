#!/usr/bin/env python3
# Status line: custom prompt style (user@host - path) plus color-coded
# remaining-availability bars for context window, 5-hour rate limit, and 7-day rate limit.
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

import json
import os
import re
import sys
import time

# Deliberately thin imports: with refreshInterval this runs every second, and
# socket/shutil/getpass/subprocess together cost ~30ms of interpreter startup
# per run. Each is replaced by an environment lookup, or imported lazily on
# the rare path that needs it.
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

# The environment (not `whoami`/`hostname` subprocesses) so the name comes
# back as plain "Administrator", not System32 whoami's "DOMAIN\Administrator".


def whoami():
    name = os.environ.get("USERNAME") or os.environ.get("USER")
    if not name:
        import getpass
        name = getpass.getuser()
    return name or "user"


def hostname():
    name = os.environ.get("COMPUTERNAME") or os.environ.get("HOSTNAME")
    if not name:
        import socket
        name = socket.gethostname()
    return name or "host"


user = whoami()
host = hostname()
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

BAR_WIDTH = 10  # widest; the fit ladder below narrows it before anything else gives

STATE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "statusline-state.json")
NOTIFY_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "notify-toast.ps1")
ISSUE_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "issue-status.py")
ISSUE_CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "issue-status-cache.json")
ISSUE_TTL = 120


def color_for(pct):
    if pct >= 90:
        return C_RED
    if pct >= 70:
        return C_YELLOW
    return C_GREEN


def bar(pct, width=BAR_WIDTH):
    filled = max(0, min(width, int(pct * width / 100)))
    return "[" + "█" * filled + "·" * (width - filled) + "]"


def format_reset(epoch):
    if not epoch:
        return None
    dt = datetime.fromtimestamp(epoch)
    now_dt = datetime.now()
    clock = dt.strftime("%H:%M")
    if dt.date() == now_dt.date():
        return clock
    return f"{dt.strftime('%a')} {clock}"


def segment(label, pct, reset_epoch, bar_width=BAR_WIDTH, resets=True):
    """bar_width 0 drops the bar entirely -- the percentage still says it."""
    if pct is None:
        return f"{C_DIM}{label} --{RESET}"
    c = color_for(pct)  # color still tracks usage: red when little is left
    avail = max(0, 100 - pct)  # show what's left, not what's spent
    reset_str = format_reset(reset_epoch) if resets else None
    reset_part = f" {C_DIM}↻  {reset_str}{RESET}" if reset_str else ""
    return f"{c}{label}{bar(avail, bar_width) if bar_width else ' '}{int(avail)}%{RESET}{reset_part}"


def term_width():
    """Columns available to the status line.

    Claude Code exports COLUMNS, and it is the only trustworthy source here:
    the status-line JSON carries no width, stdout is a pipe, and opening
    CONOUT$ allocates a fresh 120x30 console instead of reporting the real
    window. Falls back narrow, since overshooting gets the line cut off while
    undershooting only leaves space unused.
    """
    for name in ("CLAUDE_STATUSLINE_WIDTH", "COLUMNS"):
        try:
            return int(os.environ[name])
        except (KeyError, ValueError):
            pass
    return 80


def visible_len(s):
    return len(re.sub(r"\033\[[0-9;]*m", "", s))


def load_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_json(obj, path):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(obj, f)
    except Exception:
        pass


def spawn_detached(argv):
    """Fire and forget -- survives this render, never blocks it."""
    try:
        import subprocess  # lazy: only the rare tick that arms a refresh pays for it
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.Popen(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=flags,
        )
    except Exception:
        pass


def issue_counts(cwd):
    """Cached {open, wip} for the repo at cwd, or None if not known yet.

    The status line re-renders constantly, so two `gh` round-trips inline
    would stall every keystroke. This only reads a cache file and hands the
    refresh to a detached process, so the numbers lag by up to ISSUE_TTL.
    """
    if not cwd:
        return None
    key = os.path.abspath(cwd)
    cache = load_json(ISSUE_CACHE)
    entry = cache.get(key) or {}
    if time.time() - entry.get("ts", 0) > ISSUE_TTL:
        # Stamp before spawning, so the next render doesn't queue a second one.
        cache[key] = dict(entry, ts=time.time())
        save_json(cache, ISSUE_CACHE)
        spawn_detached([sys.executable, ISSUE_SCRIPT, "--refresh", cwd])
    # Absent until the first refresh lands, and on anything `gh` can't read
    # (no remote, not GitHub) -- in both cases the segment just doesn't appear.
    return entry if "open" in entry else None


def issue_text(counts, style):
    n, wip = counts["open"], counts.get("wip", 0)
    c = C_YELLOW if wip else C_DIM
    if style == "long":
        return f"{C_DIM}GitHub Issues{RESET} ({n} open : {c}{wip} in progress{RESET})"
    if style == "mid":
        return f"{C_DIM}Issues{RESET} ({n} : {c}{wip} active{RESET})"
    return f"{C_DIM}iss{RESET} {n}:{c}{wip}{RESET}"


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
    # Detached so closing the terminal that spawned it doesn't take the
    # pending notification down with it.
    spawn_detached([
        "powershell",
        "-NoProfile",
        "-ExecutionPolicy", "Bypass",
        "-WindowStyle", "Hidden",
        "-File", NOTIFY_SCRIPT,
        "-Title", "Claude Code usage reset",
        "-Message", f"Your {label} usage limit has reset -- fresh quota is available.",
        "-AtEpoch", str(resets_at),
        "-Once", f"ClaudeReset-{key}-{resets_at}",
    ])


ctx_pct = (data.get("context_window") or {}).get("used_percentage")
rate = data.get("rate_limits") or {}
five_h = rate.get("five_hour") or {}
seven_d = rate.get("seven_day") or {}
five_h_pct = five_h.get("used_percentage")
seven_d_pct = seven_d.get("used_percentage")
five_h_reset = five_h.get("resets_at")
seven_d_reset = seven_d.get("resets_at")

state = load_json(STATE_PATH)
state_before = json.dumps(state, sort_keys=True)
schedule_reset_toast(state, "five_hour", "5-hour", five_h_reset)
schedule_reset_toast(state, "seven_day", "7-day", seven_d_reset)

# Label the context bar with the model actually running this session (e.g.
# "Fable", "Sonnet", "Opus") instead of a generic "ctx" -- this bar is that
# model's context-window fill, not a usage quota (there's no per-model quota;
# see the note at the top of this file).
model_label = (data.get("model") or {}).get("display_name") or "ctx"

line1 = f"{C_USER}┌─[{user}@{host}]─[{C_PATH}{path}{C_USER}]{RESET} {C_ARROW}╼{RESET}"

counts = issue_counts(path)


def build_line2(bar_width, resets, issue_style):
    segments = [
        segment(model_label, ctx_pct, None, bar_width, resets),
        segment("5h", five_h_pct, five_h_reset, bar_width, resets),
        segment("7d", seven_d_pct, seven_d_reset, bar_width, resets),
    ]
    if counts:
        segments.append(issue_text(counts, issue_style))
    return f"{C_ARROW}└─{RESET} " + f" {C_ARROW}│{RESET} ".join(segments)


BAR_STEPS = tuple(range(BAR_WIDTH, 2, -1)) + (0,)  # 1-2 cells of bar say nothing


def fit(budget):
    """Widest rendering that fits, as (line, choice).

    The bars give way first -- the percentage beside them already says it --
    then the wording abbreviates, and the reset times go last since nothing
    else on the line repeats them. Bar width is tried one column at a time so
    the bars taper as the window narrows instead of jumping between tiers.
    """
    for resets in (True, False):
        for style in ("long", "mid", "short"):
            # Bars are a luxury of the roomiest rendering only. Offering them
            # again once the wording has been cut would make the line get
            # *richer* as the window narrows -- a jump, not a taper.
            for w in BAR_STEPS if (resets and style == "long") else (0,):
                line = build_line2(w, resets, style)
                if visible_len(line) <= budget:
                    return line, (w, resets, style)
    return build_line2(0, False, "short"), (0, False, "short")


cols = term_width()
line2, variant = fit(cols - 2)  # margin, so the line never wraps on the last column

# What this render measured and picked -- so "why didn't it shrink?" is
# answerable from the file instead of by reproducing the terminal.
state["render"] = {"cols": cols, "used": visible_len(line2), "variant": variant}
if json.dumps(state, sort_keys=True) != state_before:
    save_json(state, STATE_PATH)  # refreshInterval ticks every 2s; most say nothing new

print(line1)
print(line2, end="")
