#!/usr/bin/env python3
"""Smoke test for statusline-command.py.

Runs the script as a real subprocess with sample stdin (matching Claude
Code's actual JSON schema) and asserts the bar rendering, color thresholds,
and missing-data fallback are correct. No framework, no fixtures -- run
directly with `python tests/test_statusline.py`.
"""
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "statusline-command.py")
NOTIFY = os.path.join(ROOT, "notify-toast.ps1")
STATE = os.path.join(ROOT, "statusline-state.json")
ANSI = re.compile(r"\033\[[0-9;]*m")


def run(payload, env=None):
    result = subprocess.run(
        [sys.executable, SCRIPT],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        encoding="utf-8",
        # Don't leave real toast waiters sleeping until the reset time.
        env={**os.environ, "CLAUDE_STATUSLINE_NO_NOTIFY": "1", **(env or {})},
    )
    assert result.returncode == 0, f"exit {result.returncode}: {result.stderr}"
    return result.stdout


def ctx(pct):
    return {"model": {"display_name": "Test"}, "context_window": {"used_percentage": pct}}


def test_bar_fill():
    assert "[··········]" in ANSI.sub("", run(ctx(0)))
    assert "[█████·····]" in ANSI.sub("", run(ctx(50)))
    assert "[██████████]" in ANSI.sub("", run(ctx(100)))


def test_color_thresholds():
    assert "\033[1;92m" in run(ctx(42))   # < 70 -> green
    assert "\033[1;93m" in run(ctx(78))   # >= 70 -> yellow
    assert "\033[1;91m" in run(ctx(93))   # >= 90 -> red


def test_missing_data_no_crash():
    assert "ctx --" in run({})


def test_rate_limit_reset_time_rendered():
    future = int(time.time()) + 3600
    payload = ctx(10)
    payload["rate_limits"] = {"five_hour": {"used_percentage": 61, "resets_at": future}}
    out = ANSI.sub("", run(payload))
    assert "5h[" in out and "61%" in out


def with_reset(epoch):
    payload = ctx(10)
    payload["rate_limits"] = {"five_hour": {"used_percentage": 61, "resets_at": epoch}}
    return payload


def test_only_future_resets_are_armed():
    """A waiter is armed once per reset time; an already-elapsed one is not."""
    backup = open(STATE, encoding="utf-8").read() if os.path.exists(STATE) else None
    try:
        for epoch, expected in ((int(time.time()) + 3600, "armed"), (int(time.time()) - 60, None)):
            if os.path.exists(STATE):
                os.remove(STATE)
            run(with_reset(epoch))
            armed = json.load(open(STATE, encoding="utf-8")).get("five_hour")
            assert armed == (epoch if expected else None), f"{epoch}: armed={armed}"
    finally:
        if backup is None:
            os.path.exists(STATE) and os.remove(STATE)
        else:
            open(STATE, "w", encoding="utf-8").write(backup)


def test_concurrent_waiters_toast_once():
    """Every open session arms a waiter -- the mutex leaves exactly one alive."""
    if os.name != "nt":
        return
    key = f"ClaudeResetTest-{os.getpid()}"
    args = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", NOTIFY,
            "-AtEpoch", str(int(time.time()) + 30), "-Once", key]
    procs = [subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for _ in range(3)]
    time.sleep(6)  # let the losers start up and bail
    alive = [p for p in procs if p.poll() is None]
    for p in procs:
        p.kill()
    assert len(alive) == 1, f"{len(alive)} waiters survived, expected exactly 1"


if __name__ == "__main__":
    test_bar_fill()
    test_color_thresholds()
    test_missing_data_no_crash()
    test_rate_limit_reset_time_rendered()
    test_only_future_resets_are_armed()
    test_concurrent_waiters_toast_once()
    print("ok")
