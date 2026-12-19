"""Reading crontab files: environment lines, comments and job lines."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional, Union

from cronsplain.schedule import CronSchedule, ScheduleError

ENV_RE = re.compile(r"^\s*(?P<key>[A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?P<value>.*)$")
SYSTEM_FIELD_RE = re.compile(r"^\s*(?P<field>\S+)\s+")


@dataclass(frozen=True)
class EnvSetting:
    line_no: int
    key: str
    value: str


@dataclass
class CrontabEntry:
    line_no: int
    raw: str
    schedule_text: str
    command: str
    user: Optional[str] = None
    schedule: Optional[CronSchedule] = None
    error: Optional[str] = None
    problems: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.schedule is not None and not self.error


def _split_job(text: str) -> Optional[List[str]]:
    parts = text.split()
    if len(parts) < 6:
        return None
    return parts


def parse_crontab(text: str, system: bool = False) -> List[Union[CrontabEntry, EnvSetting]]:
    """Parse crontab text into entries and environment settings.

    ``system=True`` parses ``/etc/crontab`` and ``/etc/cron.d/*`` files, which
    carry a user column between the schedule and the command.
    """

    result: List[Union[CrontabEntry, EnvSetting]] = []

    for line_no, raw in enumerate(text.splitlines(), start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if not system:
            env = ENV_RE.match(raw)
            if env:
                result.append(
                    EnvSetting(line_no=line_no, key=env.group("key"), value=env.group("value"))
                )
                continue

        entry = _parse_job_line(line_no, raw, system)
        if entry is not None:
            result.append(entry)

    return result


def _parse_job_line(line_no: int, raw: str, system: bool) -> Optional[CrontabEntry]:
    stripped = raw.strip()

    if stripped.startswith("@"):
        parts = stripped.split(None, 1)
        if len(parts) < 2:
            return CrontabEntry(
                line_no=line_no, raw=raw, schedule_text=parts[0], command="", error="macro without a command"
            )
        schedule_text, rest = parts[0], parts[1]
    else:
        parts = stripped.split(None, 5)
        if len(parts) < 6:
            return CrontabEntry(
                line_no=line_no,
                raw=raw,
                schedule_text=" ".join(parts[:5]),
                command="",
                error="line has fewer than 6 fields, so cron ignores it",
            )
        schedule_text = " ".join(parts[:5])
        rest = parts[5]

    user = None
    command = rest
    if system:
        split = rest.split(None, 1)
        if len(split) < 2:
            return CrontabEntry(
                line_no=line_no,
                raw=raw,
                schedule_text=schedule_text,
                command="",
                error="system crontab line has no command after the user column",
            )
        user, command = split[0], split[1]

    entry = CrontabEntry(
        line_no=line_no, raw=raw, schedule_text=schedule_text, command=command, user=user
    )

    try:
        entry.schedule = CronSchedule.parse(schedule_text)
    except ScheduleError as exc:
        entry.error = exc.reason

    return entry
