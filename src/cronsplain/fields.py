"""Single-field parsing for the five cron time fields."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, FrozenSet, Iterable, Tuple

MONTH_NAMES: Dict[str, int] = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}

DOW_NAMES: Dict[str, int] = {
    "sun": 0, "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6,
}

# Field order, inclusive bounds, and the names cron accepts in that field.
FIELD_SPECS: Tuple[Tuple[str, int, int, Dict[str, int]], ...] = (
    ("minute", 0, 59, {}),
    ("hour", 0, 23, {}),
    ("day of month", 1, 31, {}),
    ("month", 1, 12, MONTH_NAMES),
    ("day of week", 0, 7, DOW_NAMES),
)


class FieldError(ValueError):
    """A single cron field could not be parsed."""

    def __init__(self, field: str, text: str, reason: str) -> None:
        super().__init__(f"{field} field {text!r}: {reason}")
        self.field = field
        self.text = text
        self.reason = reason


def _to_int(field: str, text: str, token: str, names: Dict[str, int]) -> int:
    lowered = token.lower()
    if lowered in names:
        return names[lowered]
    try:
        return int(token)
    except ValueError:
        raise FieldError(field, text, f"{token!r} is not a number or a known name") from None


@dataclass(frozen=True)
class CronField:
    """One parsed cron field: its name, its allowed range and its values."""

    name: str
    text: str
    values: FrozenSet[int]
    star: bool

    def __contains__(self, value: int) -> bool:
        return value in self.values

    @property
    def sorted_values(self) -> Tuple[int, ...]:
        return tuple(sorted(self.values))

    @property
    def is_restricted(self) -> bool:
        return not self.star

    def __str__(self) -> str:
        return self.text


def parse_field(name: str, text: str) -> CronField:
    """Parse one field of a cron expression.

    Supports ``*``, single values, ranges (``1-5``), steps (``*/15``,
    ``0-30/10``), comma lists, and the three-letter month/weekday names.
    """

    spec = next((s for s in FIELD_SPECS if s[0] == name), None)
    if spec is None:
        raise FieldError(name, text, "unknown field name")
    _, low, high, names = spec

    if text == "":
        raise FieldError(name, text, "field is empty")

    values = set()
    star = False

    for part in text.split(","):
        if part == "":
            raise FieldError(name, text, "empty list element")
        base, _, step_text = part.partition("/")
        step = 1
        if step_text:
            try:
                step = int(step_text)
            except ValueError:
                raise FieldError(name, text, f"step {step_text!r} is not a number") from None
            if step <= 0:
                raise FieldError(name, text, "step must be positive")

        if base == "*":
            star = True
            start, end = low, high
        elif "-" in base:
            start_text, _, end_text = base.partition("-")
            start = _to_int(name, text, start_text, names)
            end = _to_int(name, text, end_text, names)
            if start > end:
                raise FieldError(name, text, f"range {base!r} runs backwards")
        else:
            start = _to_int(name, text, base, names)
            # A bare value with a step means "from value to the field maximum".
            end = high if step_text else start

        for bound in (start, end):
            if not low <= bound <= high:
                raise FieldError(name, text, f"{bound} is outside {low}-{high}")

        values.update(range(start, end + 1, step))

    if name == "day of week" and 7 in values:
        values.discard(7)
        values.add(0)

    return CronField(name=name, text=text, values=frozenset(values), star=star)


def format_values(values: Iterable[int]) -> str:
    """Compact a value set back into a short readable list."""

    ordered = sorted(values)
    if not ordered:
        return "never"
    if len(ordered) > 1 and ordered == list(range(ordered[0], ordered[-1] + 1)):
        return f"{ordered[0]}-{ordered[-1]}"
    return ",".join(str(v) for v in ordered)
