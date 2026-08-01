# Portfolio Profile — Claude Statusline

- **GitHub:** https://github.com/ErmisCho/claude-statusline
- **Visibility:** Public
- **Portfolio recommendation:** Small polished utility; useful supporting evidence rather than a primary CV project
- **Last reviewed:** 2026-08-01

## Positioning

A drop-in, dependency-free Python status line for Claude Code that turns its stdin JSON payload into readable context, rate-limit, and issue-tracker signal — and fits itself to whatever width the terminal actually has.

## Evidence-backed highlights

- Displays the active model, context-window usage, five-hour usage, and seven-day usage with threshold-based terminal colors, plus the current repo's open and in-progress GitHub issue counts.
- Renders responsively from a single ladder rather than fixed breakpoints: bar width tapers one column at a time, then the issue wording abbreviates, then the reset times drop — so the line degrades in priority order instead of wrapping, and the percentages survive every step.
- Derives terminal width from the one trustworthy signal in this context, the exported `COLUMNS`, after establishing that the payload carries no width, stdout is a pipe, and opening `CONOUT$` on Windows reports a freshly allocated console rather than the real window.
- Formats local reset times and schedules a Windows toast for the moment a quota window rolls over, by handing the future reset timestamp to a detached one-shot waiter instead of re-checking the clock on each render.
- Deduplicates that notification across an unbounded number of concurrent Claude Code sessions using a named mutex keyed on the reset timestamp, so each rollover surfaces exactly one toast; an abandoned mutex is caught so a killed waiter hands off rather than silently dropping the notification.
- Keeps two `gh` round-trips off the render path entirely — issue counts are read from a TTL'd cache and refreshed by a detached process — because the status line re-renders about once a second under `refreshInterval: 1`.
- Classifies an issue as in progress from signals GitHub already tracks (assignee, `in-progress` label, or an open PR whose branch, title, or body references the number), matching references asymmetrically on purpose: a bare number counts in a branch name, but prose requires a `#`, so a body citing `quotations.ts:51-54` cannot be misread as issue #54.
- Treats per-render cost as a real budget: imports trimmed to what every tick needs, `subprocess` imported lazily on the rare tick that arms a background job, and `-S` in the documented invocation.
- Records what each render measured and which variant it chose into the state file, so a layout question is answerable from a file instead of by reproducing the terminal.
- Uses only the Python standard library, with no polling loop and no resident daemon.
- Handles malformed or missing payload fields without crashing, and hides the issue segment entirely on anything `gh` cannot resolve.
- Runs a subprocess-level smoke check in GitHub Actions on both Windows and Linux, including a fit-ladder test asserting monotonic shrink with no overflow, and a concurrency test asserting that three simultaneously armed waiters leave exactly one survivor.

## CV-ready bullet

> Built a dependency-free Python status line for Claude Code that parses live context/rate-limit payloads into color-coded usage bars and GitHub issue counts, degrades responsively in priority order to any terminal width, keeps every network call off the once-per-second render path, and fires a Windows notification at the instant a quota window resets — mutex-deduplicated so concurrent sessions raise exactly one alert — with cross-platform CI smoke checks.

## Website copy

Claude Statusline makes model context, usage windows, and open issues visible without another service or dependency. Claude Code invokes one small standard-library script, which renders compact terminal bars, narrows itself gracefully rather than wrapping when the window shrinks, and — on Windows — tells you the moment a quota window resets, without waiting for you to look at a terminal, and without repeating itself once per open session.

## Stack

Python standard library, ANSI terminal output, PowerShell toast notifications, named-mutex cross-process coordination, GitHub CLI, GitHub Actions.

## Evidence and boundaries

- Runtime: `statusline-command.py`
- Issue counts: `issue-status.py` (also a standalone CLI, with its own `--demo` self-check)
- Notifier: `notify-toast.ps1`
- Smoke check: `tests/test_statusline.py`
- CI: `.github/workflows/test.yml`
- A reset can only be announced if it was seen ahead of time; a window that rolls over while Claude Code has never been opened is not announced.
- The waiter is an ordinary user process, so a logoff or reboot before the reset drops that one notification. A scheduled task is the noted upgrade path.
- Notifications are Windows-only; the spawn fails silently elsewhere and the bars still render.
- Issue counts lag by up to the cache TTL, and the segment stays hidden until the first background refresh lands.
