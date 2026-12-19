"""Rules for the mistakes cron accepts without complaint."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Sequence, Union

from cronsplain.crontab import CrontabEntry, EnvSetting, parse_crontab
from cronsplain.schedule import CronSchedule

SEVERITY_ORDER = {"error": 0, "warning": 1, "note": 2}


@dataclass(frozen=True)
class Finding:
    line_no: int
    code: str
    severity: str
    message: str

    def __str__(self) -> str:
        return f"line {self.line_no}: [{self.severity}] {self.code}: {self.message}"


def _fires_per_day(schedule: CronSchedule) -> float:
    """Rough estimate of daily runs, used for overlap and frequency checks."""

    days_in_cycle = len(schedule.month.values) / 12
    day_count = _day_slots(schedule) * days_in_cycle
    if day_count <= 0:
        return 0.0
    per_day = len(schedule.hour.values) * len(schedule.minute.values)
    return per_day * day_count


def _day_slots(schedule: CronSchedule) -> float:
    if schedule.day_of_month.star and schedule.day_of_week.star:
        return 1.0
    if schedule.day_of_month.star:
        return len(schedule.day_of_week.values) / 7
    if schedule.day_of_week.star:
        return len(schedule.day_of_month.values) / 30.4
    # Both restricted: union of the two sets, approximated.
    return 1 - (1 - len(schedule.day_of_week.values) / 7) * (
        1 - len(schedule.day_of_month.values) / 30.4
    )


def lint_entry(entry: CrontabEntry) -> List[Finding]:
    findings: List[Finding] = []

    if entry.error:
        findings.append(
            Finding(entry.line_no, "E001", "error", f"cron will not run this line: {entry.error}")
        )
        return findings

    schedule = entry.schedule
    assert schedule is not None

    if schedule.day_of_month.is_restricted and schedule.day_of_week.is_restricted:
        findings.append(
            Finding(
                entry.line_no,
                "W001",
                "warning",
                "both day-of-month and day-of-week are set; cron runs the job when "
                "either one matches, which is usually not what was meant",
            )
        )

    if schedule.month.is_restricted and schedule.day_of_month.text == "31":
        months_without_31 = 12 - len(schedule.month.values)
        if months_without_31:
            findings.append(
                Finding(
                    entry.line_no,
                    "W002",
                    "warning",
                    "day 31 does not exist in every month, so this job silently skips "
                    "those months",
                )
            )

    if schedule.month.text == "2" and schedule.day_of_month.text in {"29", "30", "31"}:
        findings.append(
            Finding(
                entry.line_no,
                "W003",
                "warning",
                f"February has no day {schedule.day_of_month.text} in common years",
            )
        )

    per_day = _fires_per_day(schedule)
    if per_day >= 60:
        findings.append(
            Finding(
                entry.line_no,
                "W004",
                "warning",
                f"this schedule fires about {int(per_day)} times a day; a long running "
                "command will overlap with itself",
            )
        )

    if schedule.minute.text == "*" and schedule.hour.text == "*":
        findings.append(
            Finding(
                entry.line_no,
                "N001",
                "note",
                "runs every minute; on a busy host that is a lot of processes",
            )
        )

    if entry.command.strip().startswith("cd "):
        findings.append(
            Finding(
                entry.line_no,
                "W005",
                "warning",
                "command starts with cd; cron uses sh, so use 'cd /path && cmd' or the "
                "command's own working-directory option",
            )
        )

    if "%" in entry.command and not _looks_escaped(entry.command):
        findings.append(
            Finding(
                entry.line_no,
                "W006",
                "warning",
                "unescaped % in the command is turned into a newline by cron and the rest "
                "becomes stdin; escape it as \\%",
            )
        )

    if not _has_output_control(entry.command):
        findings.append(
            Finding(
                entry.line_no,
                "N002",
                "note",
                "no output redirection; cron mails stdout and stderr, which fails quietly "
                "when mail is not configured",
            )
        )

    if entry.user in {"root", "0"} and "/tmp/" in entry.command:
        findings.append(
            Finding(
                entry.line_no,
                "W007",
                "warning",
                "root job writes under /tmp, a world-writable directory",
            )
        )

    return findings


def _looks_escaped(command: str) -> bool:
    return "\\%" in command


def _has_output_control(command: str) -> bool:
    return any(token in command for token in (">/dev/null", "2>&1", ">>", ">/var/log", "| logger"))


def lint_crontab(text: str, system: bool = False) -> List[Finding]:
    findings: List[Finding] = []
    for item in parse_crontab(text, system=system):
        if isinstance(item, CrontabEntry):
            findings.extend(lint_entry(item))
    return sorted(findings, key=lambda f: (SEVERITY_ORDER[f.severity], f.line_no))


def summarize(findings: Iterable[Finding]) -> str:
    counts = {"error": 0, "warning": 0, "note": 0}
    for finding in findings:
        counts[finding.severity] += 1
    return f"{counts['error']} error(s), {counts['warning']} warning(s), {counts['note']} note(s)"
