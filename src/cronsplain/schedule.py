"""Whole-schedule parsing, next-run calculation and plain-English explanation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import List, Optional, Sequence, Tuple

from cronsplain.fields import FIELD_SPECS, CronField, FieldError, format_values, parse_field

MACROS = {
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *",
    "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}

DOW_LABELS = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")
MONTH_LABELS = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)

SEARCH_YEARS = 5


class ScheduleError(ValueError):
    """A cron expression could not be parsed as a whole."""

    def __init__(self, expression: str, reason: str) -> None:
        super().__init__(f"{expression!r}: {reason}")
        self.expression = expression
        self.reason = reason


@dataclass(frozen=True)
class CronSchedule:
    """A parsed five-field cron expression."""

    expression: str
    minute: CronField
    hour: CronField
    day_of_month: CronField
    month: CronField
    day_of_week: CronField

    @classmethod
    def parse(cls, expression: str) -> "CronSchedule":
        text = expression.strip()
        if not text:
            raise ScheduleError(expression, "expression is empty")

        if text.startswith("@"):
            macro = text.split()[0].lower()
            if macro not in MACROS:
                raise ScheduleError(
                    expression, f"unknown or timeless macro {macro!r}"
                )
            text = MACROS[macro]

        parts = text.split()
        if len(parts) != 5:
            raise ScheduleError(
                expression,
                f"expected 5 fields (minute hour day-of-month month day-of-week), got {len(parts)}",
            )

        parsed = []
        for (name, _low, _high, _names), value in zip(FIELD_SPECS, parts):
            try:
                parsed.append(parse_field(name, value))
            except FieldError as exc:
                raise ScheduleError(expression, str(exc)) from None

        return cls(
            expression=expression.strip(),
            minute=parsed[0],
            hour=parsed[1],
            day_of_month=parsed[2],
            month=parsed[3],
            day_of_week=parsed[4],
        )

    # -- matching ---------------------------------------------------------

    def matches_day(self, day: date) -> bool:
        if day.month not in self.month:
            return False

        dom_hit = day.day in self.day_of_month
        dow_hit = (day.weekday() + 1) % 7 in self.day_of_week

        if self.day_of_month.star and self.day_of_week.star:
            return True
        if self.day_of_month.star:
            return dow_hit
        if self.day_of_week.star:
            return dom_hit
        # Both restricted: cron uses OR here, not AND. This surprises people.
        return dom_hit or dow_hit

    def matches(self, moment: datetime) -> bool:
        return (
            moment.minute in self.minute
            and moment.hour in self.hour
            and self.matches_day(moment.date())
        )

    # -- next runs --------------------------------------------------------

    def next_runs(self, start: datetime, count: int = 5) -> List[datetime]:
        """Return the next ``count`` fire times strictly after ``start``."""

        if count <= 0:
            return []

        hours = sorted(self.hour.values)
        minutes = sorted(self.minute.values)
        day = start.date()
        horizon = day.replace(year=day.year + SEARCH_YEARS) if day.year + SEARCH_YEARS <= 9999 else date.max
        found: List[datetime] = []

        while day <= horizon:
            if self.matches_day(day):
                for hour in hours:
                    for minute in minutes:
                        candidate = datetime(day.year, day.month, day.day, hour, minute)
                        if candidate > start:
                            found.append(candidate)
                            if len(found) == count:
                                return found
            day += timedelta(days=1)

        return found

    # -- description ------------------------------------------------------

    def describe(self) -> str:
        """Return a sentence a human can read without a cron cheat sheet."""

        pieces: List[str] = []

        if self.month.star:
            when_month = ""
        else:
            when_month = " in " + _join([MONTH_LABELS[m - 1] for m in self.month.sorted_values])

        pieces.append(_describe_day(self, when_month))
        pieces.append(_describe_time(self.hour, self.minute))

        text = " ".join(p for p in pieces if p)
        return text[:1].upper() + text[1:] + "."


def _join(items: Sequence[str]) -> str:
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return ", ".join(items[:-1]) + f" and {items[-1]}"


def _describe_day(schedule: CronSchedule, month_suffix: str) -> str:
    dom = schedule.day_of_month
    dow = schedule.day_of_week

    if dom.star and dow.star:
        return "Every day" + month_suffix

    if dom.star:
        days = _join([DOW_LABELS[d] for d in dow.sorted_values])
        if dow.sorted_values == (1, 2, 3, 4, 5):
            days = "weekdays"
        elif dow.sorted_values == (0, 6):
            days = "weekends"
        elif dow.sorted_values == tuple(range(7)):
            days = "every day"
        return f"On {days}" + month_suffix

    dom_text = f"day {format_values(dom.values)} of the month"
    if dom.text.startswith("*/"):
        dom_text = f"every {dom.text[2:]} days of the month"

    if dow.star:
        return f"On {dom_text}" + month_suffix

    dow_text = _join([DOW_LABELS[d] for d in dow.sorted_values])
    return (
        f"On {dom_text} or on {dow_text} (cron runs it when either matches)"
        + month_suffix
    )


def _describe_time(hour: CronField, minute: CronField) -> str:
    if hour.star and minute.star:
        return "every minute"

    if minute.text == "*":
        if hour.text.startswith("*/"):
            return f"every minute of every {hour.text[2:]} hour(s)"
        return f"every minute during hour {format_values(hour.values)}"

    if hour.text.startswith("*/") and minute.sorted_values:
        every = hour.text[2:]
        mins = format_values(minute.values)
        return f"at minute {mins} of every {every} hour(s)"

    if minute.text.startswith("*/"):
        step = minute.text[2:]
        if hour.star:
            return f"every {step} minutes of every hour"
        hours = hour.sorted_values
        first = f"{hours[0]:02d}:{minute.sorted_values[0]:02d}"
        last = f"{hours[-1]:02d}:{minute.sorted_values[-1]:02d}"
        if hours == tuple(range(hours[0], hours[-1] + 1)):
            return f"every {step} minutes from {first} to {last}"
        return f"every {step} minutes during hours {format_values(hour.values)}"

    times = []
    for h in hour.sorted_values:
        for m in minute.sorted_values:
            times.append(f"{h:02d}:{m:02d}")
    if len(times) <= 6:
        return "at " + _join(times)
    return f"at {len(times)} fixed times a day starting {times[0]}"


def describe_expression(expression: str) -> str:
    return CronSchedule.parse(expression).describe()


def next_runs(expression: str, start: Optional[datetime] = None, count: int = 5) -> List[datetime]:
    return CronSchedule.parse(expression).next_runs(start or datetime.now(), count)
