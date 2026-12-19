import unittest
from datetime import datetime

from cronsplain.fields import FieldError, parse_field
from cronsplain.schedule import CronSchedule, ScheduleError


class FieldTests(unittest.TestCase):
    def test_star_covers_full_range(self):
        field = parse_field("minute", "*")
        self.assertTrue(field.star)
        self.assertEqual(field.sorted_values, tuple(range(60)))

    def test_step_values(self):
        field = parse_field("minute", "*/15")
        self.assertEqual(field.sorted_values, (0, 15, 30, 45))

    def test_range_and_list(self):
        field = parse_field("hour", "1-3,22")
        self.assertEqual(field.sorted_values, (1, 2, 3, 22))

    def test_named_month(self):
        field = parse_field("month", "jan,Jul")
        self.assertEqual(field.sorted_values, (1, 7))

    def test_sunday_as_seven_normalises_to_zero(self):
        field = parse_field("day of week", "7")
        self.assertEqual(field.sorted_values, (0,))

    def test_bare_value_with_step(self):
        field = parse_field("hour", "5/6")
        self.assertEqual(field.sorted_values, (5, 11, 17, 23))

    def test_out_of_range_rejected(self):
        with self.assertRaises(FieldError):
            parse_field("minute", "60")

    def test_backwards_range_rejected(self):
        with self.assertRaises(FieldError):
            parse_field("hour", "20-4")

    def test_zero_step_rejected(self):
        with self.assertRaises(FieldError):
            parse_field("minute", "*/0")


class ScheduleTests(unittest.TestCase):
    def test_wrong_field_count(self):
        with self.assertRaises(ScheduleError):
            CronSchedule.parse("* * *")

    def test_macro_expands(self):
        schedule = CronSchedule.parse("@weekly")
        self.assertEqual(schedule.expression, "@weekly")
        self.assertEqual(schedule.day_of_week.sorted_values, (0,))

    def test_describe_business_hours(self):
        schedule = CronSchedule.parse("*/15 9-18 * * 1-5")
        text = schedule.describe()
        self.assertIn("weekdays", text)
        self.assertIn("every 15 minutes", text)

    def test_describe_daily_time(self):
        schedule = CronSchedule.parse("30 3 * * *")
        self.assertEqual(schedule.describe(), "Every day at 03:30.")

    def test_dom_and_dow_use_or(self):
        schedule = CronSchedule.parse("0 0 13 * 5")
        friday = datetime(2026, 3, 6, 0, 0)
        thirteenth = datetime(2026, 4, 13, 0, 0)
        neither = datetime(2026, 3, 7, 0, 0)
        self.assertTrue(schedule.matches(friday))
        self.assertTrue(schedule.matches(thirteenth))
        self.assertFalse(schedule.matches(neither))

    def test_next_runs_respects_time_of_day(self):
        schedule = CronSchedule.parse("0 9 * * *")
        start = datetime(2026, 12, 19, 10, 0)
        runs = schedule.next_runs(start, 2)
        self.assertEqual(runs[0], datetime(2026, 12, 20, 9, 0))
        self.assertEqual(runs[1], datetime(2026, 12, 21, 9, 0))

    def test_next_runs_leap_day(self):
        schedule = CronSchedule.parse("0 0 29 2 *")
        runs = schedule.next_runs(datetime(2026, 1, 1), 1)
        self.assertEqual(runs[0], datetime(2028, 2, 29, 0, 0))

    def test_month_restriction(self):
        schedule = CronSchedule.parse("0 0 1 6 *")
        runs = schedule.next_runs(datetime(2026, 12, 19), 1)
        self.assertEqual(runs[0], datetime(2027, 6, 1, 0, 0))


if __name__ == "__main__":
    unittest.main()
