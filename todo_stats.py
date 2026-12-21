# Note: written by LLM

#!/usr/bin/env python3
"""Count '- TODO' / '- DONE' / '- DOING' ... lines per YYYY_MM_DD.md file.

Usage:
    python todo_stats.py notes/
    python todo_stats.py notes/ -r --csv stats.csv
    python todo_stats.py notes/ -s TODO,DONE,DOING,BLOCKED,WAITING
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter
from pathlib import Path

DEFAULT_STATUSES = "TODO,DONE,DOING,WAITING,PAUSED,DECIDE"
FILENAME_RE = re.compile(r"\d{4}_\d{2}_\d{2}\.md")


def build_regex(statuses: tuple[str, ...]) -> re.Pattern[str]:
    # Longest first, so e.g. "DOING" can never be shadowed by a shorter prefix.
    names = "|".join(re.escape(s) for s in sorted(statuses, key=len, reverse=True))
    # leading spaces/tabs allowed; "-" then optional whitespace; status must not
    # run into more word characters (so "TODOs" or "DONE-ish" don't count)
    return re.compile(rf"^[ \t]*-\s*(?P<status>{names})(?!\w)", re.IGNORECASE)


def find_files(root: Path, recursive: bool) -> list[Path]:
    globber = root.rglob if recursive else root.glob
    files = [p for p in globber("*.md") if p.is_file() and FILENAME_RE.fullmatch(p.name)]
    return sorted(files, key=lambda p: (p.name, str(p.parent)))


def count_statuses(path: Path, rx: re.Pattern[str], statuses: tuple[str, ...]) -> Counter[str]:
    counts: Counter[str] = Counter({s: 0 for s in statuses})
    with path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            m = rx.match(line)
            if m:
                counts[m.group("status").upper()] += 1
    return counts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Count status-tagged bullet lines per YYYY_MM_DD.md file.")
    ap.add_argument("dir", nargs="?", default=".", type=Path, help="directory to scan (default: .)")
    ap.add_argument("-r", "--recursive", action="store_true", help="descend into subdirectories")
    ap.add_argument("-s", "--statuses", default=DEFAULT_STATUSES,
                    help="comma-separated statuses to count (default: %(default)s)")
    ap.add_argument("--csv", type=Path, metavar="FILE", help="also write the table to a CSV file")
    args = ap.parse_args(argv)

    statuses = tuple(dict.fromkeys(s.strip().upper() for s in args.statuses.split(",") if s.strip()))
    if not statuses:
        ap.error("no statuses given")
    rx = build_regex(statuses)

    files = find_files(args.dir, args.recursive)
    if not files:
        print(f"No YYYY_MM_DD.md files found under {args.dir.resolve()}", file=sys.stderr)
        return 1

    header = ["file", *statuses, "total"]
    rows: list[list[str]] = [header]
    totals: Counter[str] = Counter({s: 0 for s in statuses})

    for path in files:
        counts = count_statuses(path, rx, statuses)
        totals.update(counts)
        name = path.name if path.parent == args.dir else str(path.relative_to(args.dir))
        rows.append([name, *(str(counts[s]) for s in statuses), str(sum(counts.values()))])

    rows.append(["TOTAL", *(str(totals[s]) for s in statuses), str(sum(totals.values()))])

    widths = [max(len(r[i]) for r in rows) for i in range(len(header))]
    for n, row in enumerate(rows):
        if n == len(rows) - 1:
            print("-" * (sum(widths) + 2 * (len(widths) - 1)))
        print("  ".join(cell.ljust(w) if i == 0 else cell.rjust(w)
                        for i, (cell, w) in enumerate(zip(row, widths))))

    if args.csv:
        with args.csv.open("w", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerows(rows)
        print(f"\nWrote {args.csv}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
