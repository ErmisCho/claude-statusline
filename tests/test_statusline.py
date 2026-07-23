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

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "statusline-command.py")
ANSI = re.compile(r"\033\[[0-9;]*m")


def run(payload):
    result = subprocess.run(
        [sys.executable, SCRIPT],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        encoding="utf-8",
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


if __name__ == "__main__":
    test_bar_fill()
    test_color_thresholds()
    test_missing_data_no_crash()
    test_rate_limit_reset_time_rendered()
    print("ok")
