"""Command line entry point: cronsplain [expression] | --file PATH [--system]."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from typing import List, Optional, Sequence

from cronsplain.crontab import CrontabEntry, EnvSetting, parse_crontab
from cronsplain.linter import lint_entry, summarize
from cronsplain.schedule import CronSchedule, ScheduleError, describe_expression


def _print_expression(expression: str, count: int) -> int:
    try:
        schedule = CronSchedule.parse(expression)
    except ScheduleError as exc:
        print(f"invalid: {exc.reason}", file=sys.stderr)
        return 2

    print(f"{schedule.expression}")
    print(f"  {schedule.describe()}")
    runs = schedule.next_runs(datetime.now(), count)
    if runs:
        print("  next runs:")
        for moment in runs:
            print(f"    {moment:%Y-%m-%d %a %H:%M}")
    else:
        print("  next runs: none found within five years")
    return 0


def _print_crontab(path: str, system: bool, count: int) -> int:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
    except OSError as exc:
        print(f"cannot read {path}: {exc.strerror}", file=sys.stderr)
        return 2

    total = 0
    for item in parse_crontab(text, system=system):
        if isinstance(item, EnvSetting):
            continue
        total += 1
        _print_entry(item, count)

    print(f"\n{total} job line(s) checked")
    return 0


def _print_entry(entry: CrontabEntry, count: int) -> None:
    print(f"line {entry.line_no}: {entry.schedule_text}  ->  {entry.command}")
    if entry.schedule is not None:
        print(f"  {entry.schedule.describe()}")
        runs = entry.schedule.next_runs(datetime.now(), count)
        if runs:
            print(f"  next: {runs[0]:%Y-%m-%d %H:%M}")
    for finding in lint_entry(entry):
        print(f"  {finding.severity}: {finding.message}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cronsplain",
        description="Explain cron schedules in plain English and flag silent mistakes.",
    )
    parser.add_argument(
        "expression",
        nargs="?",
        help="a five-field cron expression, e.g. '*/15 9-18 * * 1-5'",
    )
    parser.add_argument("-f", "--file", help="crontab file to check")
    parser.add_argument(
        "--system",
        action="store_true",
        help="treat the file as /etc/crontab or /etc/cron.d/* (has a user column)",
    )
    parser.add_argument("-n", "--count", type=int, default=5, help="next runs to show (default 5)")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.file:
        return _print_crontab(args.file, args.system, args.count)

    if args.expression:
        return _print_expression(args.expression, args.count)

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
