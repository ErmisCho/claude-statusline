# claude-statusline

[![test](https://github.com/ErmisCho/claude-statusline/actions/workflows/test.yml/badge.svg)](https://github.com/ErmisCho/claude-statusline/actions/workflows/test.yml)

A drop-in [Claude Code](https://claude.com/claude-code) status line: model name,
context-window usage, and 5-hour/7-day rate-limit usage, each as a compact
`[███·······]` bar, color-coded green/yellow/red by threshold. Optional
Windows toast notification the moment a rate-limit window resets.

![screenshot](assets/screenshot.svg)

No dependencies beyond the Python standard library. Works on Windows, macOS,
and Linux — the toast notification is Windows-only and silently no-ops
elsewhere.

## Install

1. Copy `statusline-command.py` and `notify-toast.ps1` into `~/.claude/`.
2. Add this to `~/.claude/settings.json`:

   ```json
   "statusLine": {
     "type": "command",
     "command": "python ~/.claude/statusline-command.py"
   }
   ```
3. Restart Claude Code (or start a new session) to pick up the status line.

## Customizing

- `BAR_WIDTH` — bar width in characters (default 10).
- `color_for()` — the 70%/90% yellow/red thresholds.
- `bar()` — the fill/empty characters (`█`/`·`) and bracket style.

## How it works

Claude Code invokes the configured `statusLine` command on every render,
piping a JSON payload (model, context window, rate limits, workspace) to its
stdin. This script reads that JSON, formats three usage bars, and prints two
lines to stdout.

The payload also carries each window's `resets_at`, so the first time a new
one is seen the script hands it to a detached `notify-toast.ps1` that sleeps
until then and toasts. The toast therefore arrives at the reset itself,
whether or not a Claude window is focused. Every open session arms a waiter,
but they share a mutex keyed on the reset time, so only one toast reaches
you. Which reset times are already armed is remembered in
`~/.claude/statusline-state.json` (auto-created).

The waiter is an ordinary process, so a logoff or reboot before the reset
drops that one notification.

## License

MIT
