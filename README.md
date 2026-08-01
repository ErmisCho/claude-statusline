# claude-statusline

[![test](https://github.com/ErmisCho/claude-statusline/actions/workflows/test.yml/badge.svg)](https://github.com/ErmisCho/claude-statusline/actions/workflows/test.yml)

A drop-in [Claude Code](https://claude.com/claude-code) status line: your prompt,
the active model's context-window fill, the 5-hour and 7-day rate-limit windows
with their local reset times, and this repo's open/in-progress GitHub issue
count — each as a compact `[███·······]` bar, color-coded green/yellow/red.
It resizes itself to the terminal, and on Windows it toasts you the moment a
rate-limit window resets.

![screenshot](assets/screenshot.svg)

No dependencies beyond the Python standard library. Works on Windows, macOS,
and Linux — the toast notification is Windows-only and silently no-ops
elsewhere.

## What it shows

| Segment | What it is |
|---|---|
| `Opus 5[████······]42%` | Context-window fill for the model actually running this session. Labelled with the model name, because this is that model's context, not a quota. |
| `5h[███████···]78% ↻ 20:57` | 5-hour usage window, and the local time it rolls over. |
| `7d[█████████·]93% ↻ Sun 20:57` | 7-day usage window. Resets more than a day out show the weekday. |
| `GitHub Issues (12 open : 3 in progress)` | Open issues for the repo you're in. An issue counts as in progress when it has an assignee, an `in-progress` label, or an open PR whose branch/title/body references it. Absent entirely when `gh` can't read the repo. |

There is no per-model quota to show. Anthropic runs one unified usage pool
shared by every model; pricier models just drain it faster per token, so the
5-hour and 7-day windows above are the whole limit structure
([1](https://github.com/anthropics/claude-code/issues/27915),
[2](https://github.com/anthropics/claude-code/issues/34074)).

## Capabilities

- **Fits the terminal instead of wrapping.** One rendering ladder, tried
  widest-first: bar width tapers a column at a time, then the issue wording
  abbreviates (`GitHub Issues (12 open : 3 in progress)` → `Issues (12 : 3
  active)` → `iss 12:3`), and the reset times go last because nothing else on
  the line repeats them. The percentages never disappear.
- **Notifies at the reset, not at your next keystroke.** The payload carries
  each window's `resets_at`, so a detached waiter is armed once per reset time
  and sleeps until it. The toast lands whether or not a Claude window is focused.
- **One toast, not one per session.** Every open session arms a waiter; they
  share a named mutex keyed on the reset timestamp, so exactly one survives.
  An abandoned mutex is caught, so a killed waiter hands off rather than
  dropping the notification.
- **Never blocks a render.** The issue counts come from a cache file refreshed
  by a detached process (120s TTL), so the two `gh` round-trips never stall a
  keystroke. `refreshInterval: 1` means this script runs about once a second,
  so its imports are deliberately thin and `subprocess` is imported lazily on
  the rare tick that arms something.
- **Degrades instead of crashing.** Missing, null, or malformed payload fields
  render as `--`; anything `gh` can't resolve just drops the issue segment.
- **Explains its own layout.** Each render records the measured columns, the
  used columns, and the variant it picked into `statusline-state.json`, so
  "why didn't it shrink?" is answerable from a file.
- **Standard library only**, no polling loop, no resident daemon, and a
  subprocess-level smoke test running on Windows and Linux in CI.

## Install

1. Copy `statusline-command.py`, `notify-toast.ps1`, and `issue-status.py`
   into `~/.claude/`. (Skip `issue-status.py` if you don't want the issue
   segment — it simply won't appear.)
2. Add this to `~/.claude/settings.json`:

   ```json
   "statusLine": {
     "type": "command",
     "command": "python -S ~/.claude/statusline-command.py",
     "refreshInterval": 1
   }
   ```

   `-S` skips `site` processing, which is measurable when the script runs
   every second. Drop it if your Python needs `site` to find the stdlib.
3. Restart Claude Code (or start a new session) to pick up the status line.

The issue segment additionally needs [`gh`](https://cli.github.com/)
installed and authenticated.

## Configuring

| Knob | Effect |
|---|---|
| `BAR_WIDTH` | Widest bar, in characters (default 10). The fit ladder narrows from here. |
| `color_for()` | The 70% / 90% yellow / red thresholds. |
| `bar()` | Fill and empty characters (`█` / `·`) and bracket style. |
| `ISSUE_TTL` | Seconds before the issue counts are refreshed (default 120). |
| `CLAUDE_STATUSLINE_WIDTH` | Overrides the detected column count. Useful for testing the narrow renderings. |
| `CLAUDE_STATUSLINE_NO_NOTIFY` | Set to anything to suppress reset toasts. |
| `.claude/issue-repo` | A file containing `owner/name`, looked up from the working directory upward. Needed for repos whose working copy has no remote of its own. |

## How it works

Claude Code invokes the configured `statusLine` command on every render,
piping a JSON payload (model, context window, rate limits, workspace) to its
stdin. This script reads that JSON and prints two lines to stdout.

Column count comes from the `COLUMNS` environment variable, which Claude Code
exports and which is the only trustworthy source here — the payload carries no
width, stdout is a pipe, and opening `CONOUT$` on Windows allocates a fresh
120×30 console rather than reporting the real window. It falls back to 80,
since overshooting gets the line cut off while undershooting only leaves space
unused.

Which reset times are already armed, and what the last render measured, live in
`~/.claude/statusline-state.json` (auto-created). Issue counts are cached per
directory in `~/.claude/issue-status-cache.json`.

## `issue-status.py` on its own

It's also a standalone CLI:

```
python issue-status.py [DIR]     # open/in-progress report for the repo at DIR
python issue-status.py --demo    # self-check for the in-progress heuristics
```

## Limits

- A reset can only be announced if it was seen ahead of time — a window that
  rolls over while Claude Code has never been opened goes unannounced.
- The waiter is an ordinary user process, so a logoff or reboot before the
  reset drops that one notification. A scheduled task is the upgrade path.
- Issue counts lag by up to `ISSUE_TTL` seconds, and the segment stays hidden
  until the first background refresh lands.
- Notifications are Windows-only; the spawn fails silently elsewhere and the
  bars still render.

## License

MIT
