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
lines to stdout — no polling, no background process.

Rate-limit reset detection is stored in `~/.claude/statusline-state.json`
(auto-created) so a toast fires exactly once per window rollover, only while
the status line is actively being invoked (i.e. while Claude Code is in use).

## License

MIT
