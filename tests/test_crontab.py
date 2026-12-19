import unittest

from cronsplain.crontab import CrontabEntry, EnvSetting, parse_crontab
from cronsplain.linter import lint_crontab, lint_entry, summarize

SAMPLE = """\
# nightly backup
SHELL=/bin/bash
MAILTO=""

0 3 * * * /usr/local/bin/backup.sh >> /var/log/backup.log 2>&1
*/5 * * * * /usr/bin/healthcheck
0 0 13 * 5 /usr/bin/report.sh
"""


class ParseTests(unittest.TestCase):
    def test_environment_lines_are_separated(self):
        items = parse_crontab(SAMPLE)
        envs = [i for i in items if isinstance(i, EnvSetting)]
        jobs = [i for i in items if isinstance(i, CrontabEntry)]
        self.assertEqual([e.key for e in envs], ["SHELL", "MAILTO"])
        self.assertEqual(len(jobs), 3)

    def test_short_line_is_flagged(self):
        items = parse_crontab("0 3 * * /bin/thing\n")
        entry = items[0]
        self.assertIsInstance(entry, CrontabEntry)
        self.assertIsNotNone(entry.error)

    def test_system_crontab_keeps_user_column(self):
        items = parse_crontab("0 2 * * * root /usr/bin/apt-get update\n", system=True)
        entry = items[0]
        self.assertEqual(entry.user, "root")
        self.assertEqual(entry.command, "/usr/bin/apt-get update")
        self.assertTrue(entry.ok)


class LintTests(unittest.TestCase):
    def _codes(self, text, system=False):
        return [f.code for f in lint_crontab(text, system=system)]

    def test_clean_line_has_no_errors(self):
        entry = parse_crontab("0 3 * * * /usr/local/bin/backup.sh >> /var/log/b.log 2>&1\n")[0]
        findings = lint_entry(entry)
        self.assertEqual([f for f in findings if f.severity == "error"], [])

    def test_dom_and_dow_warning(self):
        self.assertIn("W001", self._codes("0 0 13 * 5 /usr/bin/report.sh\n"))

    def test_unescaped_percent(self):
        self.assertIn("W006", self._codes("0 4 * * * date +%F > /tmp/x\n"))

    def test_missing_output_control(self):
        self.assertIn("N002", self._codes("*/5 * * * * /usr/bin/healthcheck\n"))

    def test_broken_line_reports_error_only(self):
        findings = lint_crontab("0 3 * * /bin/thing\n")
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0].severity, "error")

    def test_root_tmp_warning(self):
        text = "0 1 * * * root /bin/echo hi > /tmp/out 2>&1\n"
        self.assertIn("W007", self._codes(text, system=True))

    def test_summary_counts(self):
        findings = lint_crontab(SAMPLE)
        text = summarize(findings)
        self.assertIn("0 error(s)", text)


if __name__ == "__main__":
    unittest.main()
