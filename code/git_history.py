#!/usr/bin/env python3
"""Replay the repo history and record TODO/DONE/... totals at each commit.

    python git_history.py data/notebook --notes-root journals \
        --since 2026-01-01 --until 2026-12-31 --csv todo_history.csv
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import fnmatch
import subprocess
import sys
from collections import Counter
from pathlib import Path

import todo_stats as ts


def git(repo: Path, *args: str) -> str:
    proc = subprocess.run(["git", "-C", str(repo), *args],
                          capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if proc.returncode:
        raise RuntimeError(f"git {' '.join(args)} failed:\n{proc.stderr}")
    return proc.stdout


def in_scope(path: str, scopes: list[str]) -> bool:
    """path is repo-relative, posix-style."""
    if not scopes:
        return True
    for s in scopes:
        if any(ch in s for ch in "*?["):
            if fnmatch.fnmatch(path, s) or fnmatch.fnmatch(path, s + "/*"):
                return True
        elif path == s or path.startswith(s + "/"):
            return True
    return False


def list_commits(repo: Path, rev: str, since, until,
                 date_field: str) -> list[tuple[str, dt.datetime]]:
    fmt = "%H%x1f%aI%x1f%cI"
    args = ["log", f"--format={fmt}", "--reverse", rev]
    if since:
        args.append(f"--since={since.isoformat()} 00:00:00")
    if until:
        args.append(f"--until={until.isoformat()} 23:59:59")
    out = git(repo, *args)
    commits = []
    for line in out.splitlines():
        if not line.strip():
            continue
        sha, author, committer = line.split("\x1f")
        stamp = author if date_field == "author" else committer
        commits.append((sha, dt.datetime.fromisoformat(stamp)))
    return commits


def files_at(repo: Path, sha: str) -> dict[str, str]:
    out = git(repo, "ls-tree", "-r", "-z", sha)
    files: dict[str, str] = {}
    for rec in out.split("\0"):
        if not rec:
            continue
        meta, path = rec.split("\t", 1)
        parts = meta.split()
        if len(parts) == 3 and parts[1] == "blob":
            files[path] = parts[2]
    return files


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="TODO totals across git history.")
    ap.add_argument("repo", nargs="?", default=".", type=Path,
                    help="path to the git repo (any subdir of it works)")
    ap.add_argument("--rev", default="HEAD")
    ap.add_argument("--notes-root", action="append", default=[],
                    metavar="PATH",
                    help="repo-relative dir/file/glob to count; repeatable "
                         "(default: whole tree)")
    ap.add_argument("--start", type=dt.date.fromisoformat, help="note-file date lower bound")
    ap.add_argument("--end", type=dt.date.fromisoformat, help="note-file date upper bound")
    ap.add_argument("--since", type=dt.date.fromisoformat, help="commit-date lower bound")
    ap.add_argument("--until", type=dt.date.fromisoformat, help="commit-date upper bound")
    ap.add_argument("--date-field", choices=("author", "committer"), default="author")
    ap.add_argument("--statuses", default=ts.DEFAULT_STATUSES)
    ap.add_argument("--csv", type=Path, default=Path("todo_history.csv"))
    args = ap.parse_args(argv)

    scopes = [s.replace("\\", "/").strip("/") for s in args.notes_root]

    statuses = tuple(dict.fromkeys(s.strip() for s in args.statuses.split(",") if s.strip()))
    rx = ts.build_regex(statuses)

    commits = list_commits(args.repo, args.rev, args.since, args.until, args.date_field)
    print(f"{len(commits)} commits to replay; "
          f"scope={scopes or ['<whole tree>']}", file=sys.stderr)

    blob_cache: dict[str, Counter] = {}
    rows = [["timestamp", "commit", "files", *statuses, "total"]]

    for i, (sha, stamp) in enumerate(commits, 1):
        counts: Counter[str] = Counter({s: 0 for s in statuses})
        n_files = 0
        for path, blob in files_at(args.repo, sha).items():
            if not in_scope(path, scopes):
                continue
            if not ts.date_in_range(ts.file_date(Path(path)), args.start, args.end):
                continue
            n_files += 1
            if blob not in blob_cache:
                text = git(args.repo, "cat-file", "blob", blob)
                blob_cache[blob] = ts.count_statuses_text(text, rx, statuses)
            counts.update(blob_cache[blob])
        rows.append([stamp.isoformat(timespec="seconds"), sha[:10], str(n_files),
                     *(str(counts[s]) for s in statuses), str(sum(counts.values()))])
        print(f"[{i}/{len(commits)}] {sha[:10]} {stamp:%Y-%m-%d} "
              f"TODO={counts['TODO']} files={n_files}", file=sys.stderr)

    with args.csv.open("w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(rows)
    print(f"Wrote {args.csv} ({len(rows) - 1} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
