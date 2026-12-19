# cronsplain

cron expressions are terse and forgiving: a line that looks fine can run four times
more often than intended, skip months, or never fire at all. `cronsplain` reads a
crontab and answers two questions for every line — what does this actually mean, and
when will it next run.

## Why

- The five fields are readable only after a lookup. `*/15 9-18 * * 1-5` is obvious to
  someone who writes cron daily and opaque to everyone else.
- cron accepts lines that do the wrong thing without a word of complaint. When both
  day-of-month and day-of-week are set, cron uses OR, not AND.
- Broken lines are skipped silently by some cron implementations, so a typo in a
  schedule just means the job quietly stops existing.

## Install

```bash
pip install .
```

Python 3.9 or newer, no dependencies.

## Use

Explain one expression, with the next five runs:

```console
$ cronsplain "*/15 9-18 * * 1-5"
*/15 9-18 * * 1-5
  On weekdays every 15 minutes from 09:00 to 18:45.
  next runs:
    2026-12-21 Mon 09:00
    2026-12-21 Mon 09:15
    ...
```

Check a whole crontab file:

```console
$ cronsplain -f ./crontab.txt
line 4: 0 3 * * *  ->  /usr/local/bin/backup.sh >> /var/log/backup.log 2>&1
  Every day at 03:30.
  next: 2026-12-20 03:30
line 6: 0 0 13 * 5  ->  /usr/bin/report.sh
  On day 13 of the month or on Friday (cron runs it when either matches) at 00:00.
  next: 2026-12-25 00:00
  warning: both day-of-month and day-of-week are set; cron runs the job when either one matches, which is usually not what was meant
  note: no output redirection; cron mails stdout and stderr, which fails quietly when mail is not configured
```

System crontabs (`/etc/crontab`, `/etc/cron.d/*`) have a user column; parse them with
`--system`:

```bash
cronsplain -f /etc/crontab --system
```

## Checks

| Code | Severity | What it catches |
| --- | --- | --- |
| E001 | error | cron will not run this line at all |
| W001 | warning | day-of-month and day-of-week both set (cron ORs them) |
| W002 | warning | day 31 in months that do not have one |
| W003 | warning | February 29/30/31 |
| W004 | warning | schedule fires often enough to overlap with itself |
| W005 | warning | command starts with `cd` (cron runs it under `sh -c`) |
| W006 | warning | unescaped `%` in the command, which cron turns into a newline |
| W007 | warning | root job writing under `/tmp` |
| N001 | note | every minute |
| N002 | note | no output redirection |

## Library

```python
from cronsplain import CronSchedule, lint_crontab
from datetime import datetime

schedule = CronSchedule.parse("0 3 * * *")
schedule.describe()                      # 'Every day at 03:30.'
schedule.next_runs(datetime.now(), 3)    # [datetime, datetime, datetime]

for finding in lint_crontab(open("crontab.txt").read()):
    print(finding)
```

## Scope

`cronsplain` handles the classic five-field syntax plus `@hourly`, `@daily`,
`@weekly`, `@monthly` and `@yearly`. It does not evaluate Quartz-style expressions
with seconds and years, and it does not know about timezone or `CRON_TZ` behaviour of
a particular cron implementation. Next-run times are naive local times.

## Tests

```bash
python -m unittest discover -s tests
```

## License

MIT
