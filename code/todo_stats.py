# Note: written by LLM

#!/usr/bin/env python3
"""Count '- TODO' / '- DONE' / ... lines per YYYY_MM_DD.md file.

    python todo_stats.py notes/
    python todo_stats.py notes/ --start 2026-01-01 --end 2026-06-30
    python todo_stats.py notes/ --statuses TODO,DONE,DOING --csv stats.csv
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Iterator

DEFAULT_STATUSES = "TODO,DOING,DONE,WAITING,DECIDE,DECIDED,LATER,CANCELLED"
FILENAME_RE = re.compile(r"(\d{4})_(\d{2})_(\d{2})\.md")


def build_regex(statuses: tuple[str, ...]) -> re.Pattern[str]:
    names = "|".join(re.escape(s) for s in sorted(statuses, key=len, reverse=True))
    return re.compile(rf"^[ \t]*-\s*(?P<status>{names})(?!\w)")  # case-SENSITIVE


def file_date(path: Path) -> dt.date | None:
    m = FILENAME_RE.fullmatch(path.name)
    if not m:
        return None
    try:
        return dt.date(int(m[1]), int(m[2]), int(m[3]))
    except ValueError:                       # e.g. 2026_13_40.md
        return None


def date_in_range(d: dt.date | None, start, end) -> bool:
    if d is None:
        return False
    if start is not None and d < start:
        return False
    if end is not None and d > end:
        return False
    return True


def iter_note_files(root: Path, start=None, end=None) -> Iterator[Path]:
    """Every YYYY_MM_DD.md anywhere below root whose date is in [start, end]."""
    for path in sorted(root.rglob("*.md")):
        if path.is_file() and date_in_range(file_date(path), start, end):
            yield path


def count_statuses_text(text: str, rx: re.Pattern[str], statuses: tuple[str, ...]) -> Counter[str]:
    counts: Counter[str] = Counter({s: 0 for s in statuses})
    for line in text.splitlines():
        m = rx.match(line)
        if m:
            counts[m["status"]] += 1
    return counts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Count status-tagged bullets per YYYY_MM_DD.md file.")
    ap.add_argument("dir", nargs="?", default=".", type=Path)
    ap.add_argument("--start", type=dt.date.fromisoformat, metavar="YYYY-MM-DD",
                    help="only note files dated on/after this day")
    ap.add_argument("--end", type=dt.date.fromisoformat, metavar="YYYY-MM-DD",
                    help="only note files dated on/before this day")
    ap.add_argument("-s", "--statuses", default=DEFAULT_STATUSES,
                    help="comma-separated statuses (default: %(default)s)")
    ap.add_argument("--csv", type=Path, metavar="FILE")
    args = ap.parse_args(argv)

    statuses = tuple(dict.fromkeys(s.strip() for s in args.statuses.split(",") if s.strip()))
    if not statuses:
        ap.error("no statuses given")
    rx = build_regex(statuses)

    files = list(iter_note_files(args.dir, args.start, args.end))
    if not files:
        print(f"No matching YYYY_MM_DD.md files under {args.dir.resolve()}", file=sys.stderr)
        return 1

    header = ["file", *statuses, "total"]
    rows: list[list[str]] = [header]
    totals: Counter[str] = Counter({s: 0 for s in statuses})

    for path in files:
        counts = count_statuses_text(
            path.read_text(encoding="utf-8", errors="replace"), rx, statuses)
        totals.update(counts)
        rel = path.relative_to(args.dir)
        label = path.name if rel.parent == Path(".") else str(rel)
        rows.append([label, *(str(counts[s]) for s in statuses), str(sum(counts.values()))])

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
