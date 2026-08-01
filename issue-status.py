#!/usr/bin/env python3
"""Open-issue count for a GitHub repo, plus which issues are in progress.

An open issue counts as in progress when any of three signals GitHub already
tracks holds: it has an assignee, it carries the `in-progress` label, or an
open PR's branch/title/body mentions its number.

    issue-status.py [DIR]              human-readable report for the repo at DIR
    issue-status.py --refresh DIR      write DIR's counts into the statusline cache

The repo is whatever `gh` resolves from DIR, unless a `.claude/issue-repo`
file (containing `owner/name`) is found at DIR or above -- needed for repos
whose working copy has no remote of its own.
"""

import json
import os
import re
import subprocess
import sys
import time

CACHE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "issue-status-cache.json")


def repo_override(start):
    """Nearest `.claude/issue-repo` at start or any ancestor, else None."""
    d = os.path.abspath(start)
    while True:
        f = os.path.join(d, ".claude", "issue-repo")
        if os.path.isfile(f):
            with open(f, encoding="utf-8") as fh:
                return fh.read().strip() or None
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


def gh_json(args, cwd, repo):
    cmd = ["gh", *args] + (["-R", repo] if repo else [])
    out = subprocess.run(
        cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
        stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if out.returncode != 0:
        raise RuntimeError((out.stderr or "gh failed").strip().splitlines()[0])
    return json.loads(out.stdout)


def collect(cwd):
    """-> (issues, {issue_number: reason}). Raises RuntimeError if gh can't run."""
    repo = repo_override(cwd)
    issues = gh_json(
        ["issue", "list", "-s", "open", "-L", "500",
         "--json", "number,title,labels,assignees"], cwd, repo)
    prs = gh_json(
        ["pr", "list", "-s", "open", "-L", "100",
         "--json", "number,title,body,headRefName"], cwd, repo)

    wip = {}
    for i in issues:
        n = i["number"]
        if i["assignees"]:
            wip[n] = "assigned:" + i["assignees"][0]["login"]
        elif any(lbl["name"] == "in-progress" for lbl in i["labels"]):
            wip[n] = "labelled"
        else:
            # In a branch name the number is bare (`feature/69-tracking`), but
            # prose is full of bare numbers that aren't issues -- a body citing
            # `quotations.ts:51-54` must not claim issue #54. So text needs "#".
            # Trailing (?!\d) either way, or #12 would match inside #123.
            branch_pat = re.compile(r"(?<![0-9])%d(?![0-9])" % n)
            text_pat = re.compile(r"#%d(?![0-9])" % n)
            hit = next((p for p in prs
                        if branch_pat.search(p["headRefName"])
                        or text_pat.search("%s %s" % (p["title"], p["body"] or ""))), None)
            if hit:
                wip[n] = "PR #%d" % hit["number"]
    return issues, wip


def load_cache():
    try:
        with open(CACHE_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_cache(cache):
    try:
        with open(CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(cache, f)
    except Exception:
        pass


def refresh(cwd):
    entry = {"ts": time.time()}
    try:
        issues, wip = collect(cwd)
        entry.update(open=len(issues), wip=len(wip))
    except Exception as e:
        entry["err"] = str(e)[:200]
    cache = load_cache()
    cache[os.path.abspath(cwd)] = entry
    save_cache(cache)


def report(cwd):
    issues, wip = collect(cwd)
    print("open: %d   in progress: %d" % (len(issues), len(wip)))
    for i in issues:
        if i["number"] in wip:
            print("  #%d %s  [%s]" % (i["number"], i["title"][:60], wip[i["number"]]))


def demo():
    """Self-check: each signal fires, and neither near-miss counts as one."""
    fake_prs = [{"number": 227, "body": "Closes #5. See quotations.ts:51-54",
                 "title": "x", "headRefName": "feature/69-tracking"}]
    globals()["gh_json"] = lambda args, cwd, repo: (
        fake_prs if args[0] == "pr" else
        [{"number": 69, "title": "branch mentions it", "labels": [], "assignees": []},
         {"number": 9, "title": "labelled", "labels": [{"name": "in-progress"}], "assignees": []},
         {"number": 5, "title": "body closes it", "labels": [], "assignees": []},
         {"number": 54, "title": "only a line range, not a ref", "labels": [], "assignees": []},
         {"number": 7, "title": "digits of 227 are not a ref", "labels": [], "assignees": []},
         {"number": 3, "title": "assigned", "labels": [], "assignees": [{"login": "me"}]}])
    _, wip = collect(".")
    assert wip == {69: "PR #227", 9: "labelled", 5: "PR #227", 3: "assigned:me"}, wip
    print("ok")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "--demo":
        demo()
    elif args and args[0] == "--refresh":
        refresh(args[1] if len(args) > 1 else os.getcwd())
    else:
        try:
            report(args[0] if args else os.getcwd())
        except RuntimeError as e:
            sys.exit("issue-status: %s" % e)
